"""Plain math on the transcript: no AI here, so these numbers are exact and repeatable.

Input is a list of words from Whisper, each like {"word": " Umm,", "start": 1.2, "end": 1.5}
(start/end are seconds from the beginning of the recording).
"""
import re

import numpy as np  # fast maths on long lists of numbers; installed along with Whisper

# Sounds that are always fillers. Regexes so "um", "umm", "uhm", "uhh", "err", "hmm" all match.
FILLER_SOUNDS = re.compile(r"^(u+h*m+|u+h+|e+r+m*|h+m+|a+h+)$")

# Words that are often fillers but sometimes legitimate ("I like it", "so the result was...").
# We count them all, so treat these counts as "watch this", not an exact judgement.
FILLER_WORDS = {"like", "basically", "actually", "literally", "so", "matlab", "yaani", "right"}
FILLER_PHRASES = {("you", "know"), ("i", "mean"), ("kind", "of"), ("sort", "of")}

LONG_PAUSE_SECONDS = 1.5  # a silence longer than this counts as a "long pause"

# On silence, Whisper sometimes invents text (e.g. "1.5 HZA" repeated). Two tell-tale signs:
MIN_WORDS = 5    # a real answer has more than a handful of words
MAX_WPM = 300    # nobody speaks faster than this; very fast rap is about 300

# Loudness check on the raw audio, done before Whisper. It can't be fooled by text Whisper invents.
# Measured on real recordings: real answers had 6.5-16.7s of sound above 0.01, silent ones had 0.0s.
SOUND_LEVEL = 0.01       # loudness above this counts as sound (a quiet room is about 0.0003)
MIN_SOUND_SECONDS = 2.0  # need at least this much sound to count as an answer
FRAME_SAMPLES = 480      # judge loudness in 30 ms slices (audio arrives as 16,000 samples per second)


def seconds_of_sound(samples, rate=16000):
    """How many seconds of the recording are louder than SOUND_LEVEL.

    `samples` is the audio as numbers from -1 to 1 (silence = 0), as Whisper's load_audio returns it.
    """
    usable = len(samples) // FRAME_SAMPLES * FRAME_SAMPLES  # drop the last partial slice
    frames = np.asarray(samples[:usable]).reshape(-1, FRAME_SAMPLES)
    loudness = np.sqrt((frames ** 2).mean(axis=1))  # RMS: the average swing away from silence
    return (loudness > SOUND_LEVEL).sum() * FRAME_SAMPLES / rate


# Finding the stretches of a call track that have sound, so Whisper never sees long silence
# (on silence it invents text like "Thank you." and loses track of the real speech after it).
JOIN_GAP_SECONDS = 1.5   # quieter gaps shorter than this are pauses inside speech: keep them in one stretch
PAD_SECONDS = 0.3        # widen each stretch a little so the first and last words aren't clipped
MIN_REGION_SECONDS = 0.5  # shorter bursts (a click, a cough) aren't speech


def sound_regions(samples, rate=16000):
    """[(start, end), ...] in seconds: the parts of the recording louder than SOUND_LEVEL."""
    usable = len(samples) // FRAME_SAMPLES * FRAME_SAMPLES
    loud = np.sqrt((np.asarray(samples[:usable]).reshape(-1, FRAME_SAMPLES) ** 2).mean(axis=1)) > SOUND_LEVEL
    frame_sec = FRAME_SAMPLES / rate
    regions = []
    for i in np.flatnonzero(loud):  # positions of the loud 30 ms slices
        start, end = i * frame_sec, (i + 1) * frame_sec
        if regions and start - regions[-1][1] <= JOIN_GAP_SECONDS:
            regions[-1][1] = end  # close to the previous stretch: extend it
        else:
            regions.append([start, end])
    total = usable / rate
    return [(max(0, s - PAD_SECONDS), min(total, e + PAD_SECONDS))
            for s, e in regions if e - s >= MIN_REGION_SECONDS]


def subtract_regions(regions, remove):
    """`regions` with every part that overlaps `remove` cut out.

    Used as the echo filter: without headphones your mic also hears the other people through
    the speakers, so we ignore your mic while their track has sound. Cost: if you really talk
    over someone, those words are dropped too.
    """
    out = []
    for start, end in regions:
        pieces = [(start, end)]
        for r_start, r_end in remove:
            # Cut [r_start, r_end] out of every piece, keeping what's left on either side.
            pieces = [p for s, e in pieces for p in ((s, min(e, r_start)), (max(s, r_end), e)) if p[1] > p[0]]
        out += [p for p in pieces if p[1] - p[0] >= MIN_REGION_SECONDS]
    return out


MAX_REPEATS = 3   # "true, true, true" is real speech; a 4th copy in a row is Whisper stuck in a loop
MAX_PHRASE_WORDS = 4  # loops can be phrases too: "as possible as possible...", "65 percent power plus..."


def drop_repeats(words):
    """`words` with Whisper's repetition loops cut down to one copy.

    If the same word or short phrase (up to MAX_PHRASE_WORDS long) appears more than
    MAX_REPEATS times in a row, keep only the first copy. Compare with clean() so
    " exit" and " Exit," count as the same word.
    """
    keys = [clean(w["word"]) for w in words]
    out, i = [], 0
    while i < len(words):
        # Try short phrases first (1 word, then 2, ...): "exit exit" is caught as one word, not "exit exit" pairs.
        for n in range(1, MAX_PHRASE_WORDS + 1):
            phrase = keys[i:i + n]
            copies = 1
            while keys[i + copies * n:i + (copies + 1) * n] == phrase:
                copies += 1
            if copies > MAX_REPEATS:
                out += words[i:i + n]  # keep the first copy only
                i += copies * n
                break
        else:  # no loop starts here (the for-loop never hit `break`): keep this word
            out.append(words[i])
            i += 1
    return out


def clean(word):
    """' Umm,' -> 'umm' (lowercase, no spaces or punctuation)."""
    return re.sub(r"[^a-z']", "", word.lower())


def find_fillers(words):
    """The one place the filler rules live. Yields (position, filler name, how many words it covers)."""
    tokens = [clean(w["word"]) for w in words]
    for i, t in enumerate(tokens):
        if FILLER_SOUNDS.match(t):
            yield i, "um/uh", 1  # group all the sound variants together
        elif t in FILLER_WORDS:
            yield i, t, 1
        elif i + 1 < len(tokens) and (t, tokens[i + 1]) in FILLER_PHRASES:
            yield i, f"{t} {tokens[i + 1]}", 2


def count_fillers(words):
    """Return {"um": 3, "basically": 2, ...} for the given Whisper words."""
    counts = {}
    for _, key, _ in find_fillers(words):
        counts[key] = counts.get(key, 0) + 1
    return counts


def mark_fillers(words):
    """Transcript as [{"text": " Umm,", "filler": True}, ...] so the page can highlight fillers."""
    flagged = set()
    for i, _, size in find_fillers(words):
        flagged.update(range(i, i + size))  # a phrase like "you know" flags both words
    return [{"text": w["word"], "filler": i in flagged} for i, w in enumerate(words)]


def heard_speech(numbers):
    """True if the numbers from compute() look like a real spoken answer, not silence or invented text."""
    return numbers["word_count"] >= MIN_WORDS and numbers["wpm"] <= MAX_WPM


def compute(words):
    """All the numbers the page shows, in one dictionary."""
    if not words:
        return {"word_count": 0, "duration_sec": 0, "wpm": 0,
                "fillers": {}, "filler_total": 0, "long_pauses": 0, "longest_pause_sec": 0}

    duration = words[-1]["end"] - words[0]["start"]
    # Gap = silence between one word ending and the next word starting.
    gaps = [b["start"] - a["end"] for a, b in zip(words, words[1:])]
    long_gaps = [g for g in gaps if g > LONG_PAUSE_SECONDS]
    fillers = count_fillers(words)

    return {
        "word_count": len(words),
        "duration_sec": round(duration, 1),
        "wpm": round(len(words) / (duration / 60)) if duration > 0 else 0,
        "fillers": fillers,
        "filler_total": sum(fillers.values()),
        "long_pauses": len(long_gaps),
        "longest_pause_sec": round(max(gaps, default=0), 1),
    }
