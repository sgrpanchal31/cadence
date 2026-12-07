# Speech Coach

Speaking coach for your real calls and for practice: record a call or interview (your mic + the other people's audio), get a You/Them transcript, numbers and coaching. Or practise a PM-style prompt in 2 minutes.

Where this is heading (call recording, coaching on real meetings) and what's built now vs parked: see [ROADMAP.md](ROADMAP.md).

## Start it
```bash
uv run server.py
```
Then open http://localhost:5050 in Chrome or Safari and allow microphone access.

## Open it as a Mac app (needed for recording calls)
```bash
cd desktop && npm install && npm run build
```
This builds `desktop/dist/mac-arm64/Speech Coach.app` (Electron). Open it and it starts the Python server itself; quitting stops it. The first time, allow **Microphone** and **Screen & System Audio Recording** (that's how it hears the other people on a call). Re-run the build if you move this folder or change anything in `desktop/`. For quick development without building: `cd desktop && npm start`.

## What happens when you record a call
1. Two tracks are saved in `calls/<date-time>/`: `me.webm` (your mic) and `them.webm` (the Mac's sound), plus `call.webm` (both mixed).
2. Only the stretches with sound go to Whisper (silence makes it invent text). Your mic is ignored while the other side talks, because without headphones that's their voice from your speakers. Language is detected automatically, so Hindi stays Hindi.
3. **conversation.py** merges both into a You/Them timeline and computes talk share, longest stretch, answer length and interruptions (exact math). Claude coaches you using `call_coach_prompt.md`.
4. The Calls page shows it all; **Copy transcript** gives `[00:12:04] You: …` lines to paste into Claude.

## What happens when you click Stop (Practice)
1. **Whisper** (open-source speech-to-text model, runs on your Mac) writes out what you said, with timings for each word.
2. **metrics.py** counts filler words, words per minute and long pauses. This is exact math, no AI.
3. **`claude -p`** (Claude Code, using your Claude subscription) coaches you on structure and writes an "eloquent version" of your answer.
4. Everything is saved in `sessions/` (audio + JSON), and shown in History (open a session there to delete it).

## Files
- `server.py`: the web server that runs the steps above
- `metrics.py` + `test_metrics.py`: number crunching and its tests (`uv run pytest`)
- `conversation.py` + `test_conversation.py`: You/Them timeline and call numbers
- `call_coach_prompt.md`: the instructions given to Claude for calls
- `desktop/`: the Electron Mac app (`main.js` = server, permissions, notch pill; `notch.html` = the pill)
- `coach_prompt.md`: the instructions given to Claude. Edit it on the **Settings → Coach prompt** page (or directly)
- `prompts.json`: practice prompts. Edit them on the **Settings → Question bank** page (or directly)
- `static/index.html`: the page layout (sidebar + Practice, Progress, History, Settings)
- `static/app.css`: the look. Colours live in variables at the top
- `static/app.js`: page switching, recording, Progress page (heatmap, top fillers, trend chart), settings

## Daily habit
1. Record one answer.
2. Read the eloquent version aloud twice.
3. Re-record the same prompt and compare your numbers.
