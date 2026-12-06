"""Checks the math in metrics.py using small hand-made examples.

Run with:  uv run pytest
"""
import numpy as np

from metrics import clean, compute, count_fillers, heard_speech, mark_fillers, seconds_of_sound


def words_from(text, gap=0.1, length=0.3):
    """Build fake Whisper words: each word lasts 0.3s with a 0.1s gap before the next."""
    out, t = [], 0.0
    for w in text.split():
        out.append({"word": " " + w, "start": t, "end": t + length})
        t += length + gap
    return out


def test_clean_strips_case_and_punctuation():
    # Whisper gives words like " Umm," so we must normalise before comparing.
    assert clean(" Umm,") == "umm"
    assert clean("Basically.") == "basically"


def test_counts_sound_fillers_in_all_spellings():
    # um, umm, uh, uhh, hmm should all be grouped as one kind of filler.
    counts = count_fillers(words_from("um I think umm uh we should hmm ship uhh"))
    assert counts == {"um/uh": 5}


def test_counts_filler_words_and_phrases():
    counts = count_fillers(words_from("basically you know I mean it is basically fine"))
    assert counts == {"basically": 2, "you know": 1, "i mean": 1}


def test_no_fillers_in_clean_speech():
    assert count_fillers(words_from("We should ship the feature next week")) == {}


def test_words_per_minute():
    # 10 words, each 0.3s + 0.1s gap -> spans 3.9s -> 10 / (3.9/60) = 154 words per minute.
    result = compute(words_from("one two three four five six seven eight nine ten"))
    assert result["word_count"] == 10
    assert result["wpm"] == 154


def test_long_pauses_detected():
    words = words_from("first point")
    # Add a word that starts 2 seconds after the last one ended -> one long pause.
    words.append({"word": " second", "start": words[-1]["end"] + 2.0, "end": words[-1]["end"] + 2.3})
    result = compute(words)
    assert result["long_pauses"] == 1
    assert result["longest_pause_sec"] == 2.0


def test_empty_recording_does_not_crash():
    assert compute([])["wpm"] == 0


def test_heard_speech_accepts_a_normal_answer():
    # 10 words at 154 wpm: a real answer.
    assert heard_speech(compute(words_from("one two three four five six seven eight nine ten")))


def test_heard_speech_rejects_too_few_words():
    # "Thank you." is a classic thing Whisper invents from silence.
    assert not heard_speech(compute(words_from("Thank you.")))


def test_heard_speech_rejects_impossible_pace():
    # The real silent recording from 2 Dec: 21 "words" squeezed into 1.2s = 1033 wpm.
    assert not heard_speech({"word_count": 21, "wpm": 1033})


def test_seconds_of_sound_is_zero_for_silence():
    # 10 seconds of pure silence (16,000 samples per second, all zero).
    assert seconds_of_sound(np.zeros(16000 * 10)) == 0


def test_seconds_of_sound_counts_only_the_loud_part():
    # 3s of a voice-loud tone, then 7s of near-silent room hiss (like the silent 2 Dec recording).
    t = np.arange(16000 * 3) / 16000
    voice = 0.1 * np.sin(2 * np.pi * 200 * t)
    hiss = np.random.default_rng(0).normal(0, 0.0003, 16000 * 7)
    assert seconds_of_sound(np.concatenate([voice, hiss])) == 3.0


def flags(text):
    """Helper: which words of `text` mark_fillers flagged, as a list of True/False."""
    return [m["filler"] for m in mark_fillers(words_from(text))]


def test_mark_fillers_flags_sounds_and_keeps_text():
    marked = mark_fillers(words_from("umm we ship"))
    assert marked[0] == {"text": " umm", "filler": True}  # original text kept for display
    assert flags("umm we ship") == [True, False, False]


def test_mark_fillers_flags_both_words_of_a_phrase():
    assert flags("you know it works") == [True, True, False, False]


def test_mark_fillers_leaves_clean_speech_alone():
    assert flags("We ship next week") == [False, False, False, False]


def test_mark_fillers_empty():
    assert mark_fillers([]) == []
