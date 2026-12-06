"""Speech Coach: the local web server.

Start it with:  uv run server.py   then open http://localhost:5050

Flow for one practice session (POST /api/analyze):
  audio from browser -> Whisper (speech to text, on your Mac)
  -> metrics.py (exact numbers) -> `claude -p` (coaching feedback) -> saved in sessions/
"""
import json
import random
import re
import subprocess
from datetime import datetime
from pathlib import Path

import mlx_whisper
from mlx_whisper.audio import load_audio  # turns any audio file into numbers Whisper (and we) can read
from flask import Flask, jsonify, request, send_from_directory

import metrics

HERE = Path(__file__).parent
SESSIONS = HERE / "sessions"
SESSIONS.mkdir(exist_ok=True)
# Both files are editable from the Settings page, so we read them fresh each time
# instead of once at startup (otherwise edits would need a server restart).
QUESTIONS_FILE = HERE / "prompts.json"
COACH_PROMPT_FILE = HERE / "coach_prompt.md"

# Open-source Whisper model, converted for Apple Silicon. Downloads once (~1.6 GB) on first use.
WHISPER_MODEL = "mlx-community/whisper-large-v3-turbo"
# Whisper copies the style of this hint. Writing it with fillers nudges Whisper to keep
# your "um"s and "uh"s instead of silently cleaning them out of the transcript.
FILLER_HINT = "Umm, so, uh, I think, like, basically... hmm, you know, the, uh, the main point is."

app = Flask(__name__, static_folder="static")


@app.get("/")
def index():
    return send_from_directory("static", "index.html")


@app.get("/api/prompt")
def random_prompt():
    return jsonify({"prompt": random.choice(json.loads(QUESTIONS_FILE.read_text()))})


@app.get("/api/questions")
def get_questions():
    return jsonify(json.loads(QUESTIONS_FILE.read_text()))


@app.put("/api/questions")
def save_questions():
    questions = request.get_json()
    # An empty or malformed bank would break "New prompt", so refuse it instead of saving.
    if not isinstance(questions, list) or not questions or not all(isinstance(q, str) and q.strip() for q in questions):
        return jsonify({"error": "The question bank needs at least one question, and no blank ones."}), 400
    QUESTIONS_FILE.write_text(json.dumps([q.strip() for q in questions], indent=2) + "\n")
    return jsonify({"ok": True})


@app.get("/api/coach-prompt")
def get_coach_prompt():
    return jsonify({"text": COACH_PROMPT_FILE.read_text()})


@app.put("/api/coach-prompt")
def save_coach_prompt():
    text = request.get_json().get("text", "")
    # Dry run: fill the placeholders with dummy values. If that fails, every future
    # recording would fail too, so explain the problem and don't save.
    try:
        text.format(prompt="", transcript="", wpm=0, fillers="", long_pauses=0)
    except KeyError as e:
        return jsonify({"error": f"Unknown placeholder {{{e.args[0]}}}. Use {{{{ }}}} for literal curly braces."}), 400
    except (ValueError, IndexError):
        return jsonify({"error": "Unbalanced curly braces. Use {{ }} for literal curly braces."}), 400
    # Without these two, Claude wouldn't know the question or what you said.
    missing = [p for p in ("{prompt}", "{transcript}") if p not in text]
    if missing:
        return jsonify({"error": f"The prompt must include {' and '.join(missing)}."}), 400
    COACH_PROMPT_FILE.write_text(text)
    return jsonify({"ok": True})


@app.get("/api/sessions")
def list_sessions():
    """All past sessions, newest first, for the history table."""
    files = sorted(SESSIONS.glob("*.json"), reverse=True)
    return jsonify([json.loads(f.read_text()) for f in files])


@app.delete("/api/sessions/<session_id>")
def delete_session(session_id):
    """Delete one recording: its JSON and its audio. Every page reads sessions/ fresh, so it disappears everywhere."""
    # Only accept ids shaped like "2026-11-17_16-15-26". Otherwise a crafted id such as
    # "../server" could point outside sessions/ and delete the wrong file.
    if not re.fullmatch(r"\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d", session_id):
        return jsonify({"error": "Not a valid session id."}), 400
    files = list(SESSIONS.glob(f"{session_id}.*"))  # the .json plus the .webm or .mp4
    if not files:
        return jsonify({"error": "Session not found."}), 404
    for f in files:
        f.unlink()
    return jsonify({"ok": True})


@app.get("/audio/<name>")
def audio(name):
    return send_from_directory(SESSIONS, name)


@app.post("/api/analyze")
def analyze():
    session_id = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    prompt = request.form.get("prompt", "")
    # Chrome records webm, Safari and the Mac app window record mp4. The file's extension
    # decides how it's labelled when played back, so a wrong one makes playback fail.
    extension = "mp4" if request.files["audio"].mimetype == "audio/mp4" else "webm"
    audio_name = f"{session_id}.{extension}"
    audio_path = SESSIONS / audio_name
    request.files["audio"].save(audio_path)

    # 0. Was anything said? Measure the raw loudness first. On silence Whisper invents text, so its
    #    output can't be trusted for this, and checking first also skips the ~30s Whisper + Claude wait.
    if metrics.seconds_of_sound(load_audio(str(audio_path))) < metrics.MIN_SOUND_SECONDS:
        audio_path.unlink()  # don't keep the silent recording
        return jsonify({"error": "I didn't hear anything. Check your mic and try recording again."}), 422

    # 1. Speech to text, with a start/end time for every word.
    result = mlx_whisper.transcribe(
        str(audio_path),
        path_or_hf_repo=WHISPER_MODEL,
        language="en",
        word_timestamps=True,
        initial_prompt=FILLER_HINT,
    )
    words = [w for seg in result["segments"] for w in seg.get("words", [])]
    transcript = result["text"].strip()

    # 2. Exact numbers.
    numbers = metrics.compute(words)
    # Backup check: some sound, but too few words or an impossible pace (e.g. only a cough, which
    # Whisper turned into made-up text). Don't coach it or save it.
    if not metrics.heard_speech(numbers):
        audio_path.unlink()
        return jsonify({"error": "I didn't hear an answer. Try recording again."}), 422

    # 3. Coaching feedback from Claude, using your subscription via the Claude Code CLI.
    feedback = get_feedback(prompt, transcript, numbers)

    session = {"id": session_id, "prompt": prompt, "audio": audio_name,
               "transcript": transcript, "marked_words": metrics.mark_fillers(words),
               "metrics": numbers, "feedback": feedback}
    (SESSIONS / f"{session_id}.json").write_text(json.dumps(session, indent=2))
    return jsonify(session)


def get_feedback(prompt, transcript, numbers):
    fillers = ", ".join(f"{k} x{v}" for k, v in numbers["fillers"].items()) or "none"
    full_prompt = COACH_PROMPT_FILE.read_text().format(prompt=prompt, transcript=transcript, wpm=numbers["wpm"],
                                      fillers=fillers, long_pauses=numbers["long_pauses"])
    # `claude -p` = Claude Code's one-shot mode: send a prompt on stdin, print the answer, exit.
    out = subprocess.run(["claude", "-p", "--no-session-persistence"], input=full_prompt,
                         capture_output=True, text=True, timeout=180).stdout
    try:
        # Take the text between the first "{" and the last "}" in case Claude adds any extra words.
        return json.loads(out[out.index("{"): out.rindex("}") + 1])
    except ValueError:
        return {"summary": "Couldn't read the coach's reply.", "raw": out}


if __name__ == "__main__":
    app.run(port=5050, debug=True)
