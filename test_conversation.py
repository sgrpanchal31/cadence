from conversation import compute, merge, to_text


def turn(speaker, start, end, text="hi"):
    return {"speaker": speaker, "start": start, "end": end, "text": text}


def word(text, start, end):
    return {"word": text, "start": start, "end": end}


def test_talk_share():
    """You talk 60s and they talk 20s, so your share is 60/80 = 0.75."""
    turns = [turn("Them", 0, 20), turn("You", 21, 81)]
    assert compute(turns)["talk_share"] == 0.75


def test_interruption_counted_for_right_speaker():
    """You start at 8s while they talk until 10s and keep going: one interruption by you."""
    numbers = compute([turn("Them", 0, 10), turn("You", 8, 15)])
    assert numbers["interruptions_by_you"] == 1
    assert numbers["interruptions_of_you"] == 0


def test_tiny_overlap_is_not_interruption():
    """A 0.1s overlap is echo or a simultaneous start, so it doesn't count."""
    numbers = compute([turn("Them", 0, 10), turn("You", 9.9, 15)])
    assert numbers["interruptions_by_you"] == 0


def test_backchannel_is_not_interruption():
    """A quick "yeah" in the middle of their turn is listening, not interrupting."""
    numbers = compute([turn("Them", 0, 10), turn("You", 5, 5.3, "yeah")])
    assert numbers["interruptions_by_you"] == 0


def test_answers_and_delay():
    """Answer length counts only replies to a question; delay is the silence before you reply."""
    turns = [turn("Them", 0, 2, "How are you?"), turn("You", 3, 7),
             turn("Them", 8, 9, "Okay."), turn("You", 11, 21)]
    numbers = compute(turns)
    assert numbers["avg_answer_sec"] == 4      # only the 3-7s reply followed a "?"
    assert numbers["avg_response_delay_sec"] == 1.5  # (1s + 2s) / 2
    assert numbers["longest_monologue_sec"] == 10


def test_wpm_uses_your_talking_time():
    """150 words in your 60s turn is 150 wpm, even though they also talked for 60s."""
    turns = [turn("Them", 0, 60), turn("You", 60, 120, " ".join(["word"] * 150))]
    assert compute(turns)["wpm"] == 150


def test_merge_builds_turns():
    """Words become turns: speaker changes and long silences start a new line."""
    me = [word(" Hello", 0, 0.5), word(" there.", 0.6, 1.0), word(" Anyway,", 5.0, 5.5)]
    them = [word(" Hi!", 1.5, 2.0)]
    turns = merge(me, them)
    assert [(t["speaker"], t["text"]) for t in turns] == [
        ("You", "Hello there."), ("Them", "Hi!"), ("You", "Anyway,")]


def test_to_text_format():
    """65 seconds in is shown as [00:01:05], followed by speaker and text."""
    assert to_text([turn("You", 65.4, 66, "hello")]) == "[00:01:05] You: hello"


def test_empty_inputs():
    """No speech at all gives zeros and an empty transcript instead of crashing."""
    assert merge([], []) == []
    assert to_text([]) == ""
    assert all(v == 0 for v in compute([]).values())
