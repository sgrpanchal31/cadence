# Roadmap

Speech Coach is becoming a leadership communication coach that listens to your **real calls** (interviews, meetings) and coaches you on them, with practice for when you want it.

**Rule:** build the *Now* phases one at a time. A *Parked* phase starts only once the phases before it work really well in daily use.

| Phase | What | Status |
|---|---|---|
| A | Call recorder + conversation coach (Electron app, notch pill, You/Them transcript, copy transcript) | **Now** |
| B | Language & fluency layer (hedges, repeats, grammar, stronger words, leadership scores) | **Now** (after A) |
| C | Fumble → practice loop + coach memory | **Now** (after B) |
| D | Voice (prosody) analysis | Parked |
| E | Live nudges during calls | Parked |
| F | Pressure sparring (AI role-play) | Parked |
| G | Presence (webcam) and modelling great speakers | Parked |
| H | Productise | Parked |

---

## Why: the critique
The app coached the *answer*, not the *speaker*, and only in practice, never in real calls.

| Area | Gap | Why it matters |
|---|---|---|
| Real-world transfer | Never hears real meetings | Real habits show up under real stakes |
| Message | Only PREP; no BLUF, Pyramid, SCR, headline test | Different moments need different shapes |
| Language | No hedging, ownership, grammar, word upgrades, rhetoric | Hedging and passive voice signal low conviction |
| Fluency | Fillers only; "so"/"like" over-counted | Fluency is restarts more than "um" |
| Voice | Nothing | A flat or rising voice makes strong words sound unsure |
| Pauses | Long pauses counted as bad | Leaders pause on purpose |
| Conversation | Monologue only | Interviews and meetings are dialogues |
| Practice loop | Manual re-record, no memory | Deliberate practice = one skill, fast feedback, repeated |
| Eloquent version | One big rewrite | You should sound like a better *you*, not like Claude |

**Keep:** exact metrics kept apart from AI judgement; local and private; think time; warm-up; phrase to steal.

## The curriculum elite coaches teach
Message (BLUF, Rule of three, Pyramid, SCR, headline) · Language (concrete, numbers, active voice, ownership, no hedges, strong verbs) · Rhetoric (contrast, tricolon, anaphora, metaphor, closing line) · Story (anecdote bank, specificity, stakes) · Voice (pace variation, pitch range, downward inflection, strategic pauses) · Presence (eye contact, posture, warmth) · Audience (their concern first, call to action) · Pressure (Acknowledge → Bridge → Communicate, bad news, "I don't know") · Range (interview, board, all-hands, crisis, hard 1:1, keynote, negotiation) · Practice science (one skill, fast feedback, spaced repetition, shadowing).

---

## Phases

### A. Call recorder + conversation coach — Now
- **Electron app** (replaces pywebview): starts the Python server, answers the page's mic permission itself (so it stops asking every launch), tray menu.
- **Notch pill:** a small always-on-top window showing ● REC + timer, hidden from screen sharing (`setContentProtection`).
- **Two tracks:** mic = You, system audio = Them. Separate tracks tell us who spoke without speaker-separation AI.
- **After the call:** Whisper on both tracks → merged You/Them timeline → exact metrics (talk share, longest monologue, answer length, response delay, interruptions) → Claude coaching (answered what was asked, 3 best moments, 3 fumbles with timestamps).
- **Calls page** with **Copy transcript** (`[00:12:04] You: …`) for pasting into Claude or comparing with Granola.
- Keep all audio for now.

### B. Language & fluency — Now (after A)
Exact counts of hedges and repeats in `metrics.py`; Claude adds grammar fixes (max 3, accent never a defect), 3–5 *said → better → why* upgrades, leadership scores (clarity, conviction, warmth, inspiration), one rhetoric move. Rewrites keep your words.

### C. Fumble → practice + coach memory — Now (after B)
Each call fumble becomes a one-click practice prompt. `profile.json` remembers recurring patterns. Trends across calls, before/after compare, phrase bank with spaced repetition.

### D. Voice analysis — Parked
Parselmouth (Praat) on your mic track: pitch range / monotone, upspeak, volume, power pause vs lost pause, energy chart.

### E. Live nudges — Parked
The notch pill shows pace, filler count and a "you've talked for 2 minutes" nudge during calls.

### F. Pressure sparring — Parked
Voice role-play (skeptical CFO, tough interviewer) built from questions you struggled with in real calls.

### G. Presence and modelling — Parked
MediaPipe webcam cues (eye contact, warmth, fidgeting); shadowing in a natural voice (optionally your own cloned voice); compare yourself against great speakers.

### H. Productise — Parked
Needs: Claude API with its own key (not `claude -p`), Whisper inside the app (whisper.cpp), signed and notarised app, consent UX, accounts, Windows build. Starting niche: "the coach that listens to your real interviews".

---

## Guardrails
- **Consent:** recording others has legal and etiquette rules that vary by country. Decide what to keep and how to inform people before productising.
- LLM scores drift ±1–2 points from run to run → show trends, not single scores.
- Use headphones, or the mic picks up the other side.
- Whisper runs only *after* a call, so nothing heavy runs during the meeting.
