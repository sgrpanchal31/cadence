# Speech Coach

Daily speaking practice: get a PM-style prompt, record a 2-minute answer, get feedback.

## Start it
```bash
uv run server.py
```
Then open http://localhost:5050 in Chrome or Safari and allow microphone access.

## Open it as a Mac app
Run `./make_app.sh` once. It builds `~/Applications/Speech Coach.app`: open it from Spotlight, Finder or the Dock and it runs in its own window (`desktop.py`). Quitting the window stops the server too. Re-run the script if you move this folder or swap `icon.png`.

## What happens when you click Stop
1. **Whisper** (open-source speech-to-text model, runs on your Mac) writes out what you said, with timings for each word.
2. **metrics.py** counts filler words, words per minute and long pauses. This is exact math, no AI.
3. **`claude -p`** (Claude Code, using your Claude subscription) coaches you on structure and writes an "eloquent version" of your answer.
4. Everything is saved in `sessions/` (audio + JSON), and shown in History (open a session there to delete it).

## Files
- `server.py`: the web server that runs the steps above
- `metrics.py` + `test_metrics.py`: number crunching and its tests (`uv run pytest`)
- `coach_prompt.md`: the instructions given to Claude. Edit it on the **Settings → Coach prompt** page (or directly)
- `prompts.json`: practice prompts. Edit them on the **Settings → Question bank** page (or directly)
- `static/index.html`: the page layout (sidebar + Practice, Progress, History, Settings)
- `static/app.css`: the look. Colours live in variables at the top
- `static/app.js`: page switching, recording, Progress page (heatmap, top fillers, trend chart), settings

## Daily habit
1. Record one answer.
2. Read the eloquent version aloud twice.
3. Re-record the same prompt and compare your numbers.
