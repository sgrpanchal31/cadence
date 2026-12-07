"""Checks the math in metrics.py using small hand-made examples.

Run with:  uv run pytest
"""
import numpy as np

from metrics import (clean, compute, count_fillers, drop_repeats, heard_speech, mark_fillers, seconds_of_sound,
                     sound_regions, subtract_regions)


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


def tone(seconds, loud=True, rate=16000):
    """Fake audio: a loud tone, or silence, lasting `seconds`."""
    n = int(seconds * rate)
    return 0.3 * np.sin(np.arange(n) / 5) if loud else np.zeros(n)


def test_sound_regions_finds_speech_between_silences():
    # 5s silence, 3s sound, 5s silence, 2s sound -> two stretches at about 5-8s and 13-15s.
    audio = np.concatenate([tone(5, False), tone(3), tone(5, False), tone(2)])
    (s1, e1), (s2, e2) = sound_regions(audio)
    assert abs(s1 - 4.7) < 0.1 and abs(e1 - 8.3) < 0.1  # padded by 0.3s on each side
    assert abs(s2 - 12.7) < 0.1 and abs(e2 - 15.0) < 0.1  # end can't go past the recording


def test_sound_regions_joins_short_pauses():
    # A 1s pause inside speech is a breath, not the end of a stretch.
    audio = np.concatenate([tone(2), tone(1, False), tone(2)])
    assert len(sound_regions(audio)) == 1


def test_sound_regions_empty_for_silence():
    assert sound_regions(tone(10, False)) == []


def test_subtract_regions_cuts_out_overlap():
    # Your mic heard 0-10s; they spoke 3-5s (speaker bleed) -> keep 0-3 and 5-10.
    assert subtract_regions([(0, 10)], [(3, 5)]) == [(0, 3), (5, 10)]


def test_subtract_regions_drops_tiny_leftovers():
    # Only 0.2s left after cutting -> too short to be speech, dropped.
    assert subtract_regions([(0, 4)], [(0.2, 4)]) == []


def text_of(words):
    return " ".join(w["word"].strip() for w in words)


def test_drop_repeats_cuts_a_one_word_loop():
    # Real case: Whisper wrote "exit" ~200 times at 01:17 of an interview.
    assert text_of(drop_repeats(words_from("open drop 17 " + "exit " * 200))) == "open drop 17 exit"


def test_drop_repeats_cuts_a_phrase_loop():
    words = words_from("charge is being recognized " + "as possible " * 50 + "okay")
    assert text_of(drop_repeats(words)) == "charge is being recognized as possible okay"


def test_drop_repeats_keeps_normal_repetition():
    # People really do say things 2-3 times; that must survive (and gets coached on).
    text = "No, no, no. True, true, true. Got it, got it, got it."
    assert text_of(drop_repeats(words_from(text))) == text


def test_drop_repeats_ignores_case_and_punctuation():
    assert text_of(drop_repeats(words_from("Exit, exit exit. EXIT exit"))) == "Exit,"
