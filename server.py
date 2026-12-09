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
import threading
from datetime import datetime
from pathlib import Path

import mlx_whisper
from mlx_whisper.audio import load_audio  # turns any audio file into numbers Whisper (and we) can read
from flask import Flask, jsonify, request, send_from_directory

import conversation
import metrics

HERE = Path(__file__).parent
SESSIONS = HERE / "sessions"
SESSIONS.mkdir(exist_ok=True)
CALLS = HERE / "calls"  # one folder per recorded call: me.webm, them.webm and call.json
CALLS.mkdir(exist_ok=True)
CALL_COACH_PROMPT_FILE = HERE / "call_coach_prompt.md"
# Whisper uses a lot of memory, so only one transcription runs at a time (e.g. a call
# still processing while you record a practice answer).
whisper_lock = threading.Lock()
# Both files are editable from the Settings page, so we read them fresh each time
# instead of once at startup (otherwise edits would need a server restart).
QUESTIONS_FILE = HERE / "prompts.json"
COACH_PROMPT_FILE = HERE / "coach_prompt.md"

# Open-source Whisper model, converted for Apple Silicon. Downloads once (~1.6 GB) on first use.
WHISPER_MODEL = "mlx-community/whisper-large-v3-turbo"
# Whisper copies the style of this hint. Writing it with fillers nudges Whisper to keep
# your "um"s and "uh"s instead of silently cleaning them out of the transcript.
# Languages we expect in calls. Anything else Whisper detects is almost always noise mistaken for speech.
CALL_LANGUAGES = {"en", "hi"}
FILLER_HINT ="Umm, so, uh, I think, like, basically... hmm, you know, the, uh, the main point is."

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
    words, transcript = transcribe(audio_path)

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


@app.post("/api/calls")
def save_call():
    """Save one recorded call: "me" (your mic) and "them" (the Mac's sound) as two files in calls/<id>/."""
    if not all(name in request.files for name in ("me", "them")):
        return jsonify({"error": "A call needs both tracks: me and them."}), 400
    # Name the folder by when the call started (the page sends it), so it matches your calendar.
    # A page opened before this change doesn't send it: fall back to now, i.e. when the call ended.
    started_ms = request.form.get("started_at")
    started = datetime.fromtimestamp(int(started_ms) / 1000) if started_ms else datetime.now()
    call_id = started.strftime("%Y-%m-%d_%H-%M-%S")
    folder = CALLS / call_id
    folder.mkdir(parents=True)
    for name in ("me", "them"):
        request.files[name].save(folder / f"{name}.webm")
    write_call(folder, {"id": call_id, "status": "processing"})
    # Transcribing an hour-long call takes minutes, so do it in the background and answer now.
    # The Calls page checks back every few seconds until status becomes "done".
    threading.Thread(target=process_call, args=(folder,), daemon=True).start()
    return jsonify({"id": call_id})


@app.get("/api/calls")
def list_calls():
    """All calls, newest first, for the Calls table."""
    files = sorted(CALLS.glob("*/call.json"), reverse=True)
    return jsonify([json.loads(f.read_text()) for f in files])


@app.get("/api/calls/<call_id>")
def get_call(call_id):
    file = CALLS / call_id / "call.json"
    # The same id check as delete_session, so a crafted id can't read files outside calls/.
    if not re.fullmatch(r"\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d", call_id) or not file.exists():
        return jsonify({"error": "Call not found."}), 404
    return jsonify(json.loads(file.read_text()))


@app.get("/call-audio/<call_id>/<name>")
def call_audio(call_id, name):
    return send_from_directory(CALLS / call_id, name)  # send_from_directory refuses paths outside the folder


def write_call(folder, data):
    (folder / "call.json").write_text(json.dumps(data, indent=2))


def process_call(folder):
    """Both tracks -> Whisper -> You/Them timeline -> exact numbers -> Claude coaching -> call.json."""
    call = {"id": folder.name, "status": "processing"}
    try:
        mix_tracks(folder)
        audio = {name: load_audio(str(folder / f"{name}.webm")) for name in ("me", "them")}
        # Only the stretches with sound go to Whisper. On your mic, also skip the moments the other
        # side is talking: without headphones that's just their voice coming out of your speakers.
        them_regions = metrics.sound_regions(audio["them"])
        me_sounds = metrics.sound_regions(audio["me"])
        me_regions = metrics.subtract_regions(me_sounds, them_regions)
        tracks = {"me": transcribe_regions(audio["me"], me_regions),
                  "them": transcribe_regions(audio["them"], them_regions)}
        turns = conversation.merge(tracks["me"], tracks["them"])
        transcript = conversation.to_text(turns)
        numbers = conversation.compute(turns)  # talk share, pace, monologues
        # Interruptions come from when each of you made sound, before the echo filter cut your
        # overlapping words. Remove the 0.3s padding first, or a quick reply looks like an overlap.
        sounds = [{"speaker": who, "start": s + metrics.PAD_SECONDS, "end": e - metrics.PAD_SECONDS}
                  for who, regions in (("You", me_sounds), ("Them", them_regions)) for s, e in regions]
        cut_ins = conversation.count_interruptions(sounds)
        numbers.update(interruptions_by_you=cut_ins["You"], interruptions_of_you=cut_ins["Them"])
        call.update(turns=turns, transcript=transcript,
                    metrics=metrics.compute(tracks["me"]),        # your fillers, from your track only
                    conversation=numbers,
                    marked_words=metrics.mark_fillers(tracks["me"]))
        write_call(folder, call)  # save the transcript now, so it's there even if coaching fails
        # Nothing to coach if you didn't speak (e.g. a test with only a video playing).
        call["feedback"] = ask_claude(CALL_COACH_PROMPT_FILE.read_text().format(transcript=transcript)) if tracks["me"] else {}
        call["status"] = "done"
    except Exception as e:  # keep the page from waiting forever; the error shows on the Calls page
        call.update(status="error", error=str(e))
    write_call(folder, call)


def mix_tracks(folder):
    """Both tracks mixed into call.webm, for one player on the Calls page.

    ffmpeg also writes the length into the file, which browser recordings leave out
    (that's why a 1:22 track showed as 0:05).
    """
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", folder / "me.webm", "-i", folder / "them.webm",
                    "-filter_complex", "amix=inputs=2:normalize=0", "-c:a", "libopus", folder / "call.webm"],
                   check=True)


def transcribe_regions(samples, regions, rate=16000):
    """Transcribe only the given (start, end) stretches of audio, with times relative to the whole track."""
    words = []
    for start, end in regions:
        # language=None: Whisper detects the language of each stretch, so Hindi stays Hindi.
        piece, _ = transcribe(samples[int(start * rate):int(end * rate)], language=None)
        words += [{**w, "start": w["start"] + start, "end": w["end"] + start} for w in piece]
    return words


def transcribe(audio, language="en"):
    """Speech to text with a start/end time for every word. Returns (words, full text).

    `audio` is a file path or audio samples. Practice answers are in English; calls pass
    language=None so Whisper detects it.
    """
    with whisper_lock:
        result = mlx_whisper.transcribe(
            audio if not isinstance(audio, Path) else str(audio),
            path_or_hf_repo=WHISPER_MODEL,
            language=language,
            word_timestamps=True,
            initial_prompt=FILLER_HINT,
            # In a call, each track is silent while the other person talks, and Whisper tends to
            # invent text in long silences ("Thank you.", random characters). This skips any
            # stretch of 2s+ silence where it would do that. Tested: removed made-up text on a call track.
            hallucination_silence_threshold=2.0,
            # By default Whisper feeds its own last sentence back in as a hint for the next 30s.
            # One wrong guess then repeats forever ("exit exit exit..."). Off = each window starts fresh.
            condition_on_previous_text=False,
        )
    if language is None and result["language"] not in CALL_LANGUAGES:
        # On noise, Whisper may decide a stretch is Korean or Finnish and write gibberish. Retry in English.
        return transcribe(audio, language="en")
    # Drop segments Whisper itself scores as unreliable (these are its own default cutoffs):
    # a low average confidence means guessing, and a high compression ratio means the text repeats itself.
    segments = [s for s in result["segments"] if s["avg_logprob"] >= -1.0 and s["compression_ratio"] <= 2.4]
    words = metrics.drop_repeats([w for seg in segments for w in seg.get("words", [])])
    return words, "".join(w["word"] for w in words).strip()


def get_feedback(prompt, transcript, numbers):
    fillers = ", ".join(f"{k} x{v}" for k, v in numbers["fillers"].items()) or "none"
    full_prompt = COACH_PROMPT_FILE.read_text().format(prompt=prompt, transcript=transcript, wpm=numbers["wpm"],
                                      fillers=fillers, long_pauses=numbers["long_pauses"])
    return ask_claude(full_prompt)


def ask_claude(full_prompt):
    """Send a prompt to Claude and return its JSON reply as a dictionary."""
    # `claude -p` = Claude Code's one-shot mode: send a prompt on stdin, print the answer, exit.
    # A long call transcript takes Claude longer, so allow up to 5 minutes.
    out = subprocess.run(["claude", "-p", "--no-session-persistence"], input=full_prompt,
                         capture_output=True, text=True, timeout=300).stdout
    try:
        # Take the text between the first "{" and the last "}" in case Claude adds any extra words.
        return json.loads(out[out.index("{"): out.rindex("}") + 1])
    except ValueError:
        return {"summary": "Couldn't read the coach's reply.", "raw": out}


if __name__ == "__main__":
    app.run(port=5050, debug=True)
