"""Plain math on a two-person call: no AI here, so these numbers are exact and repeatable.

Input is two lists of Whisper words, one per audio track, each word like
{"word": " Umm,", "start": 1.2, "end": 1.5}. `me_words` comes from the mic (You), `them_words`
from system audio (Them). Both tracks share one clock: seconds from the start of the recording.
"""

# Same speaker, silent for longer than this: a new turn. 2s is longer than a breath or a
# "let me think" pause mid-answer, but short enough that a fresh thought gets its own line.
TURN_GAP_SECONDS = 2.0

# A shorter pause also ends your turn if the other person spoke during it (a quick back-and-forth).
# Below 0.5s it's just the gap between words, so talking over someone doesn't split their turn.
HANDOFF_PAUSE_SECONDS = 0.5

# Overlaps up to this long are echo between the tracks or both people starting at once, not interrupting.
OVERLAP_SECONDS = 0.3


def other(speaker):
    return "Them" if speaker == "You" else "You"


def merge(me_words, them_words):
    """Two word lists -> [{"speaker", "start", "end", "text"}, ...] sorted by start time."""
    tagged = [(w, "You") for w in me_words] + [(w, "Them") for w in them_words]
    tagged.sort(key=lambda pair: pair[0]["start"])
    turns = []
    current = {}  # each speaker's turn that is still open, so overlapping speech stays in one piece
    for w, speaker in tagged:
        turn, theirs = current.get(speaker), current.get(other(speaker))
        gap = w["start"] - turn["end"] if turn else 0
        # True if the other person was still talking after this speaker's last word ended.
        handed_off = theirs is not None and turn is not None and theirs["end"] > turn["end"]
        if turn is None or gap > TURN_GAP_SECONDS or (handed_off and gap > HANDOFF_PAUSE_SECONDS):
            turn = {"speaker": speaker, "start": w["start"], "end": w["end"], "text": ""}
            turns.append(turn)
            current[speaker] = turn
        turn["text"] += w["word"]  # Whisper words carry their own leading space
        turn["end"] = w["end"]
    for t in turns:
        t["text"] = t["text"].strip()
    return sorted(turns, key=lambda t: t["start"])


def compute(turns):
    """All the conversation numbers the page shows, in one dictionary."""
    length = lambda t: t["end"] - t["start"]
    mine = [length(t) for t in turns if t["speaker"] == "You"]
    total = sum(length(t) for t in turns)  # overlapping speech counts for both people

    # Pairs where you spoke right after them: answers, and how fast you replied.
    after_them = [(a, b) for a, b in zip(turns, turns[1:])
                  if a["speaker"] == "Them" and b["speaker"] == "You"]
    # An "answer" follows a turn ending in "?". If Whisper left out punctuation entirely
    # (no . ? ! anywhere in their speech), we can't spot questions, so count every reply.
    punctuated = any(c in t["text"] for t in turns if t["speaker"] == "Them" for c in ".?!")
    answers = [length(b) for a, b in after_them if a["text"].endswith("?") or not punctuated]
    # Negative gaps mean you started before they finished; those are interruptions, not delays.
    delays = [b["start"] - a["end"] for a, b in after_them if b["start"] > a["end"]]
    interruptions = count_interruptions(turns)
    # Pace over your own talking time only; first-to-last word would count their talking as yours.
    my_words = sum(len(t["text"].split()) for t in turns if t["speaker"] == "You")

    average = lambda xs: round(sum(xs) / len(xs), 1) if xs else 0
    return {
        "talk_share": round(sum(mine) / total, 2) if total > 0 else 0,
        "wpm": round(my_words / (sum(mine) / 60)) if sum(mine) > 0 else 0,
        "longest_monologue_sec": round(max(mine, default=0), 1),
        "avg_answer_sec": average(answers),
        "avg_response_delay_sec": average(delays),
        "interruptions_by_you": interruptions["You"],
        "interruptions_of_you": interruptions["Them"],
    }


def count_interruptions(turns):
    """{"You": n, "Them": n}: how often each speaker cut in. Needs only "speaker", "start", "end".

    The server also calls this on raw sound stretches, because the transcript drops your words
    while they talk (the echo filter), so overlaps never show up in the transcript turns.
    """
    interruptions = {"You": 0, "Them": 0}
    last = {}  # the most recent turn by each speaker
    for t in sorted(turns, key=lambda t: t["start"]):
        prev = last.get(other(t["speaker"]))
        # Started before they finished, by a real margin, and kept going after they stopped.
        # A short "yeah" fully inside their turn is listening, not interrupting.
        if prev and prev["end"] - t["start"] > OVERLAP_SECONDS and t["end"] > prev["end"]:
            interruptions[t["speaker"]] += 1
        last[t["speaker"]] = t
    return interruptions


def to_text(turns):
    """Plain transcript, one line per turn: '[00:01:05] You: hello'. Pastes cleanly into Claude."""
    lines = []
    for t in turns:
        s = int(t["start"])  # drop fractions of a second
        lines.append(f"[{s // 3600:02}:{s % 3600 // 60:02}:{s % 60:02}] {t['speaker']}: {t['text']}")
    return "\n".join(lines)
