// Speech Coach front end. One HTML page; the part of the URL after "#" picks which <section> is shown:
//   #/practice (the default)   #/progress   #/history   #/history/<session id>   #/settings
const $ = (id) => document.getElementById(id);
const getJSON = async (url) => (await fetch(url)).json();
const MAX_SECONDS = 120;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// ---------------------------------------------------------------- page switching
const VIEWS = { practice: showPractice, calls: showCalls, progress: showDashboard, history: showHistory, settings: showSettings };

async function route() {
  const [view, arg] = location.hash.replace(/^#\/?/, "").split("/");
  const name = VIEWS[view] ? view : "practice"; // unknown or empty URL -> Practice
  document.querySelectorAll("[data-view]").forEach((s) => (s.hidden = s.dataset.view !== name));
  document.querySelectorAll("[data-nav]").forEach((a) => a.classList.toggle("active", a.dataset.nav === name));
  await VIEWS[name](arg);
}
window.addEventListener("hashchange", route);

// ---------------------------------------------------------------- date helpers
// Session ids look like "2026-11-17_16-15-26" (local time), so the first 10 characters are the day.
const dayOf = (s) => s.id.slice(0, 10);
const dayKey = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
function daysAgo(n) { const d = new Date(); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() - n); return d; }
// Sessions whose day is from `fromDaysAgo` up to (not including) `toDaysAgo` days back. 0 = today.
const between = (sessions, fromDaysAgo, toDaysAgo) =>
  sessions.filter((s) => dayOf(s) <= dayKey(daysAgo(fromDaysAgo)) && dayOf(s) > dayKey(daysAgo(toDaysAgo)));
const avg = (nums) => (nums.length ? nums.reduce((a, b) => a + b, 0) / nums.length : null);

// ---------------------------------------------------------------- dashboard
let trendChart; // kept so we can replace the chart instead of drawing a second one on top

async function showDashboard() {
  const sessions = await getJSON("/api/sessions");
  const week = between(sessions, 0, 7), prevWeek = between(sessions, 7, 14);
  renderKpis(sessions, week);
  renderHeatmap(sessions);
  renderTopFillers(sessions, week, prevWeek);
  renderTrend(sessions);
}

function renderKpis(sessions, week) {
  const wpm = avg(week.map((s) => s.metrics.wpm).filter(Boolean));
  const structure = avg(week.map((s) => s.feedback.structure_score).filter((n) => n != null));
  const kpi = (label, value, hint, cls = "") =>
    `<div class="card kpi"><div class="label">${label}</div><div class="value ${cls}">${value}</div><div class="hint">${hint}</div></div>`;
  $("kpis").innerHTML =
    kpi("Total sessions", sessions.length, "all time") +
    kpi("This week", week.length, "last 7 days") +
    kpi("Avg. pace", wpm == null ? "–" : Math.round(wpm), "words/min · aim 130–160",
        wpm == null ? "" : wpm >= 130 && wpm <= 160 ? "good" : "warn") +
    kpi("Avg. structure", structure == null ? "–" : `${structure.toFixed(1)}<span class="muted small">/10</span>`, "last 7 days");
}

// GitHub-style grid: one column per week, rows Monday to Sunday, the last 52 weeks up to today.
function renderHeatmap(sessions) {
  const perDay = {};
  sessions.forEach((s) => (perDay[dayOf(s)] = (perDay[dayOf(s)] || 0) + 1));

  const today = daysAgo(0);
  const weekday = (d) => (d.getDay() + 6) % 7; // JS says Sunday = 0; we want Monday = 0
  const start = daysAgo(weekday(today) + 52 * 7); // a Monday, 52 weeks before this week's Monday

  // Start lastMonth as the first column's month, so that partial month gets no label (it would collide with the next one).
  let html = "", lastMonth = start.getMonth();
  for (const d = new Date(start); d <= today; d.setDate(d.getDate() + 1)) {
    if (weekday(d) === 0) { // first cell of each column is the month label (shown only when the month changes)
      html += `<div class="month">${d.getMonth() !== lastMonth ? MONTHS[d.getMonth()] : ""}</div>`;
      lastMonth = d.getMonth();
    }
    const n = perDay[dayKey(d)] || 0;
    const label = `${n || "No"} session${n === 1 ? "" : "s"} on ${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`;
    html += `<div class="cell l${Math.min(n, 4)}" title="${label}"></div>`;
  }
  $("heatmap").innerHTML = html;
  $("heatScroll").scrollLeft = $("heatScroll").scrollWidth; // start scrolled to today, like GitHub
  const daysPractised = Object.keys(perDay).length;
  $("heatTotal").textContent = `${sessions.length} sessions on ${daysPractised} day${daysPractised === 1 ? "" : "s"}`;
}

// Adds up the filler counts across several sessions: {"um/uh": 9, "like": 3, ...}
function totalFillers(sessions) {
  const totals = {};
  sessions.forEach((s) => Object.entries(s.metrics.fillers).forEach(([k, v]) => (totals[k] = (totals[k] || 0) + v)));
  return totals;
}

// Is this filler word going up or down? Returns "up", "down", "flat", or null (not enough data to say).
// `week` and `prevWeek` are arrays of sessions. Useful fields on each session `s`:
//   s.metrics.fillers[word]  -> how many times you said this filler (undefined if 0)
//   s.metrics.word_count     -> total words in that answer
// totalFillers(sessions)[word] adds the counts up across many sessions for you.
function fillerTrend(word, week, prevWeek) {
  // TODO(human): compare this week with last week and return "up", "down", "flat" or null.
  return null;
}

function renderTopFillers(sessions, week, prevWeek) {
  const top = Object.entries(totalFillers(sessions)).sort((a, b) => b[1] - a[1]).slice(0, 5);
  if (!top.length) return ($("topFillers").innerHTML = `<div class="empty">No fillers yet. Record a session to see yours.</div>`);
  const arrows = { up: "▲ more", down: "▼ fewer", flat: "– same" };
  $("topFillers").innerHTML = top.map(([word, count]) => {
    const t = fillerTrend(word, week, prevWeek);
    return `<div class="filler-row">
      <span class="name">${esc(word)}</span>
      <div class="bar"><span style="width:${(count / top[0][1]) * 100}%"></span></div>
      <span class="count">${count}</span>
      <span class="trend ${t || ""}">${t ? arrows[t] : ""}</span></div>`;
  }).join("");
}

// Fillers per 100 words, per day. Per 100 words so a long answer isn't punished for being long.
function renderTrend(sessions) {
  const days = {};
  sessions.forEach((s) => {
    const d = (days[dayOf(s)] ||= { fillers: 0, words: 0 });
    d.fillers += s.metrics.filler_total;
    d.words += s.metrics.word_count;
  });
  const keys = Object.keys(days).sort();
  const css = getComputedStyle(document.documentElement);
  const color = (name) => css.getPropertyValue(name).trim();
  if (trendChart) trendChart.destroy();
  trendChart = new Chart($("trendChart"), {
    type: "line",
    data: {
      labels: keys.map((k) => { const [, m, d] = k.split("-"); return `${+d} ${MONTHS[m - 1]}`; }),
      datasets: [{
        data: keys.map((k) => (days[k].words ? +((days[k].fillers / days[k].words) * 100).toFixed(1) : 0)),
        borderColor: color("--accent"), backgroundColor: color("--accent-soft"),
        fill: true, tension: 0.3, pointRadius: 4, pointBackgroundColor: color("--accent"),
      }],
    },
    options: {
      maintainAspectRatio: false,
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `${c.parsed.y} fillers per 100 words` } } },
      scales: {
        x: { grid: { display: false }, ticks: { color: color("--muted") } },
        y: { beginAtZero: true, grid: { color: color("--border") }, ticks: { color: color("--muted") } },
      },
    },
  });
}

// ---------------------------------------------------------------- practice
let recorder, chunks, tick;

// The prompt box is editable: keep the random question, or type your own over it.
// Only fill it the first time, so switching pages doesn't wipe what you typed.
async function showPractice() {
  if (!$("prompt").value) await loadPrompt();
}

async function loadPrompt() {
  $("prompt").value = (await getJSON("/api/prompt")).prompt;
}
$("newPrompt").onclick = loadPrompt;

// One practice run goes: "speaking" (the app reads the question aloud) -> "thinking" (short countdown)
// -> "recording" (you answer) -> back to "idle". `phase` stops steps firing twice, e.g. when you click
// "Start now" while the voice is still talking and the voice's "finished" event arrives afterwards.
const THINK_SECONDS = 15;
let phase = "idle", thinkTimer, audioCtx, meterFrame;

// Start / Stop button.
$("recBtn").onclick = () => {
  if (phase === "recording") return recorder.stop();
  // Without a question, Claude has nothing to judge your answer against.
  if (!$("prompt").value.trim()) return ($("status").textContent = "Type a prompt first, or click ↻ New prompt.");
  $("status").textContent = "";
  $("recBtn").disabled = true; // during the question and think time, "Start now" is the only way forward
  $("skipThink").hidden = false;
  $("listener").hidden = false;
  $("listenerLabel").textContent = "Listen to the question…";
  phase = "speaking";
  askAloud($("prompt").value.trim());
};
$("skipThink").onclick = startRecording;

// speechSynthesis is the browser's built-in text-to-speech, using the Mac's own voices.
function askAloud(text) {
  const question = new SpeechSynthesisUtterance(text);
  question.onend = question.onerror = think; // if the voice fails, just carry on to think time
  speechSynthesis.cancel(); // clear anything still queued from an earlier run
  speechSynthesis.speak(question);
}

function think() {
  if (phase !== "speaking") return;
  phase = "thinking";
  let left = THINK_SECONDS;
  const show = () => ($("listenerLabel").textContent = `Take a moment to think… ${left}`);
  show();
  thinkTimer = setInterval(() => (--left <= 0 ? startRecording() : show()), 1000);
}

// MediaRecorder is the browser's built-in audio recorder.
async function startRecording() {
  if (phase === "recording") return;
  phase = "recording";
  clearInterval(thinkTimer);
  speechSynthesis.cancel(); // stop the voice if you skipped ahead mid-question
  $("skipThink").hidden = true;
  $("listenerLabel").textContent = "Listening…";

  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  recorder = new MediaRecorder(stream);
  chunks = [];
  recorder.ondataavailable = (e) => chunks.push(e.data);
  recorder.onstop = () => {
    stream.getTracks().forEach((t) => t.stop()); // turn off the microphone
    clearTimeout(tick);
    stopMeter();
    phase = "idle";
    $("listener").hidden = true;
    setRecording(false);
    // Warm-up: nothing is uploaded or saved, so there's no score to worry about.
    if ($("warmup").checked) return ($("status").textContent = "Warm-up done. Untick Warm-up when you want feedback.");
    showReview(new Blob(chunks, { type: recorder.mimeType }));
  };
  recorder.start();
  startMeter(stream);
  $("recBtn").disabled = false;
  setRecording(true);
  // No visible countdown (watching a clock makes it feel like an exam), but still auto-stop at 2 minutes.
  tick = setTimeout(() => recorder.stop(), MAX_SECONDS * 1000);
}

function setRecording(on) {
  $("recBtn").innerHTML = `<span class="dot"></span> ${on ? "Stop" : "Start"}`;
  $("recBtn").classList.toggle("recording", on);
}

// Measures mic loudness about 60 times a second and passes it to pulseSize() to size the circle.
// AnalyserNode is the browser's built-in audio meter: it hands us the raw sound wave as numbers 0-255,
// with 128 meaning silence.
function startMeter(stream) {
  audioCtx = new AudioContext();
  const analyser = audioCtx.createAnalyser();
  audioCtx.createMediaStreamSource(stream).connect(analyser);
  const wave = new Uint8Array(analyser.fftSize);
  const loop = () => {
    analyser.getByteTimeDomainData(wave);
    // Volume = how far the wave swings from silence on average (the "RMS"), from 0 (silent) to 1 (max).
    const volume = Math.sqrt(wave.reduce((sum, v) => sum + ((v - 128) / 128) ** 2, 0) / wave.length);
    $("orb").style.setProperty("--level", pulseSize(volume));
    meterFrame = requestAnimationFrame(loop);
  };
  loop();
}

function stopMeter() {
  cancelAnimationFrame(meterFrame);
  audioCtx.close();
  $("orb").style.setProperty("--level", 1);
}

// How big the circle gets for a given mic volume. Return 1 for resting size; 1.3 means 30% bigger.
// `volume` is 0 (silence) to 1 (as loud as the mic can register). Normal speech is roughly 0.02-0.2,
// and a quiet room sits around 0.005.
function pulseSize(volume) {
  // TODO(human): turn volume into a size, e.g. between 1 and about 1.4.
  return 1;
}

// After Stop: keep the recording in the browser and let you listen before deciding.
// createObjectURL makes a temporary link to the recording held in memory, so <audio> can play it
// without uploading anything.
let pendingBlob;
function showReview(blob) {
  pendingBlob = blob;
  $("reviewAudio").src = URL.createObjectURL(blob);
  $("review").hidden = false;
  $("recBtn").disabled = true; // decide on this recording before starting another
}

function closeReview() {
  URL.revokeObjectURL($("reviewAudio").src); // free the memory the temporary link was holding
  $("reviewAudio").removeAttribute("src");
  $("review").hidden = true;
  pendingBlob = null;
  $("recBtn").disabled = false;
}

$("discardBtn").onclick = () => {
  closeReview();
  $("status").textContent = "Recording discarded. Press Start when you're ready.";
};
$("analyzeBtn").onclick = () => {
  const blob = pendingBlob;
  closeReview();
  analyze(blob);
};

async function analyze(blob) {
  $("recBtn").disabled = true;
  $("status").textContent = "Transcribing and coaching… (about 30s; the first run also downloads the speech model)";
  const form = new FormData();
  form.append("audio", blob, "answer.webm");
  form.append("prompt", $("prompt").value.trim());
  try {
    const res = await fetch("/api/analyze", { method: "POST", body: form });
    const data = await res.json();
    // The server refuses recordings with no real speech and says why. Show that instead of results.
    if (!res.ok) $("status").textContent = data.error;
    else {
      $("practiceResults").innerHTML = resultsHtml(data);
      $("status").textContent = "";
    }
  } catch (e) {
    $("status").textContent = "Something went wrong. Check the terminal running server.py.";
  }
  $("recBtn").disabled = false;
}

// The full results for one session. Used on Practice (just recorded) and History (past session).
function resultsHtml(s) {
  const m = s.metrics, f = s.feedback;
  // Green when in a healthy range, orange when worth working on.
  const wpmClass = m.wpm >= 120 && m.wpm <= 165 ? "good" : "warn";
  const fillerRate = m.word_count ? (m.filler_total / m.word_count) * 100 : 0;
  const fillerList = Object.entries(m.fillers).map(([k, v]) => `${k} ×${v}`).join(", ") || "none";
  const stat = (value, label, cls = "") =>
    `<div class="card kpi"><div class="value ${cls}">${value}</div><div class="hint">${label}</div></div>`;
  return `<div class="results">
    <div class="section-title">Your numbers</div>
    <div class="kpis">
      ${stat(m.wpm, "words / min (aim 130–160)", wpmClass)}
      ${stat(m.filler_total, `fillers: ${esc(fillerList)}`, fillerRate <= 3 ? "good" : "warn")}
      ${stat(m.long_pauses, "pauses over 1.5s")}
      ${stat(`${f.structure_score ?? "–"}<span class="muted small">/10</span>`, "structure")}
    </div>
    <audio controls src="/audio/${s.audio}"></audio>

    <div class="section-title">Coach feedback</div>
    <div class="card">
      <p class="verdict">${esc(f.summary || "")}</p>
      ${f.answer_first === undefined ? "" : `<div>Answer first: ${f.answer_first ? "✅ yes" : "❌ no, lead with your point"}</div>`}
      ${f.strengths ? `<div class="fb-label">What worked</div><ul>${f.strengths.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      ${f.fix ? `<div class="fb-label">Fix this next time</div><p>${esc(f.fix)}</p>` : ""}
      ${f.rewrite ? `<div class="fb-label">Eloquent version: read it aloud twice</div><p class="rewrite">${esc(f.rewrite)}</p>` : ""}
      ${f.phrase_to_steal ? `<div class="fb-label">Phrase to steal</div><p>“${esc(f.phrase_to_steal)}”</p>` : ""}
      ${f.raw ? `<pre>${esc(f.raw)}</pre>` : ""}
    </div>

    <div class="section-title">What you said <span class="small" style="text-transform:none;letter-spacing:0">· fillers highlighted</span></div>
    <div class="card transcript">${transcriptHtml(s)}</div>
  </div>`;
}

// Wrap each filler word in <mark>. Sessions from before v2 have no marks, so show plain text.
function transcriptHtml(s) {
  if (!s.marked_words?.length) return esc(s.transcript || "(nothing heard)");
  return s.marked_words.map(({ text, filler }) => {
    const t = esc(text);
    return filler ? t.replace(/^(\s*)(.+)$/, "$1<mark>$2</mark>") : t; // keep the leading space outside the highlight
  }).join("");
}

// ---------------------------------------------------------------- calls
// A call is recorded as two separate tracks: "me" (your microphone) and "them" (the Mac's sound
// output, i.e. everyone else on Zoom/Meet). Separate tracks tell us who said what without guessing.
let callRecorders = [];
let callStartedAt; // when recording began (ms since 1970); names the call's folder by its start, not its end

let callPoll; // timer that re-checks the list while a call is still processing

// The calls table, plus one call's details when the URL is #/calls/<id>.
async function showCalls(id) {
  clearTimeout(callPoll);
  const calls = await getJSON("/api/calls");
  const picked = id && calls.find((c) => c.id === id);
  $("callDetail").innerHTML = picked ? callHtml(picked) : "";
  $("callList").innerHTML = calls.map((c) => {
    const len = c.turns?.length ? Math.round(c.turns.at(-1).end / 60) + " min" : "–";
    const share = c.conversation ? Math.round(c.conversation.talk_share * 100) + "%" : "–";
    return `<tr onclick="location.hash='#/calls/${c.id}'"><td>${c.id.replace("_", " ").slice(0, 16)}</td>
      <td>${len}</td><td>${share}</td><td>${c.metrics?.filler_total ?? "–"}</td><td>${esc(c.status)}</td></tr>`;
  }).join("") || `<tr><td colspan="5" class="muted">No calls yet.</td></tr>`;
  // Still transcribing? Look again in 5 seconds, as long as you're still on the Calls page.
  if (calls.some((c) => c.status === "processing"))
    callPoll = setTimeout(() => location.hash.startsWith("#/calls") && showCalls(id), 5000);
}

// One call: numbers, coaching, then the You/Them transcript.
function callHtml(c) {
  if (c.status === "processing") return `<div class="card muted">Transcribing and coaching this call… (a few minutes for long calls)</div>`;
  if (c.status === "error") return `<div class="card">Processing failed: ${esc(c.error)}</div>`;
  const m = c.metrics, v = c.conversation, f = c.feedback || {};
  const stat = (value, label) => `<div class="card kpi"><div class="value">${value}</div><div class="hint">${label}</div></div>`;
  // "00:12:04" -> a link that jumps both audio players to that moment.
  const at = (time) => `<a href="#" onclick="playAt('${time}');return false">${esc(time)}</a>`;
  return `<div class="results">
    <div class="section-title">Your numbers</div>
    <div class="kpis">
      ${stat(Math.round(v.talk_share * 100) + "%", "of the talking was you")}
      ${stat(v.longest_monologue_sec + "s", "longest stretch talking")}
      ${stat(v.avg_answer_sec + "s", "average answer")}
      ${stat(v.wpm ?? m.wpm, "words / min (aim 130–160)")}
      ${stat(m.filler_total, "fillers")}
      ${stat(v.interruptions_by_you, "times you interrupted")}
    </div>
    <audio controls id="callAudio" src="/call-audio/${c.id}/call.webm"></audio>

    <div class="section-title">Coach feedback</div>
    <div class="card">
      <p class="verdict">${esc(f.summary || "")}</p>
      ${f.best_moments?.length ? `<div class="fb-label">What worked</div><ul>${f.best_moments.map((x) =>
        `<li>${at(x.time)} “${esc(x.quote)}”: ${esc(x.why)}</li>`).join("")}</ul>` : ""}
      ${f.fumbles?.length ? `<div class="fb-label">Moments to redo</div>${f.fumbles.map((x) =>
        `<div class="turn">${at(x.time)} <b>${esc(x.question)}</b><br>You said: ${esc(x.said)}<br>Better:<div class="rewrite">${esc(x.better)}</div><span class="muted">${esc(x.why)}</span></div>`).join("")}` : ""}
      ${f.fix ? `<div class="fb-label">Fix this next call</div><p>${esc(f.fix)}</p>` : ""}
      ${f.raw ? `<pre>${esc(f.raw)}</pre>` : ""}
    </div>

    <div class="section-title">Transcript <button class="btn ghost" id="copyBtn" onclick="copyTranscript()">Copy transcript</button></div>
    <div class="card transcript" id="callTranscript">${c.turns.map((t) =>
      `<p class="turn ${t.speaker === "You" ? "you" : "them"}">${at(clock(t.start))} <b>${t.speaker}:</b> ${esc(t.text)}</p>`).join("")}</div>
  </div>`;
}

const clock = (sec) => new Date(Math.floor(sec) * 1000).toISOString().slice(11, 19); // 65 -> "00:01:05"

// Jump the combined recording (both sides mixed) to a timestamp and play from there.
function playAt(time) {
  const [h, mi, s] = time.split(":").map(Number);
  $("callAudio").currentTime = h * 3600 + mi * 60 + s;
  $("callAudio").play();
}

// Copies the plain-text transcript ("[00:12:04] You: ...") to paste into Claude or compare with Granola.
async function copyTranscript() {
  const id = location.hash.split("/")[2];
  try {
    await navigator.clipboard.writeText((await getJSON(`/api/calls/${id}`)).transcript);
    $("copyBtn").textContent = "Copied ✓";
  } catch {
    $("copyBtn").textContent = "Couldn't copy: select the transcript below and press ⌘C";
  }
}

$("callBtn").onclick = () => (callRecorders.length ? stopCall() : startCall());

async function startCall() {
  try {
    const mic = await navigator.mediaDevices.getUserMedia({ audio: true });
    // getDisplayMedia is the browser's screen-share API. Inside the desktop app it returns the
    // screen plus the Mac's sound without asking (see desktop/main.js). We only want the sound.
    // macOS asks for this permission only once; if it was ever denied, say exactly where to fix it.
    const screen = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: true }).catch(() => {
      throw new Error("macOS is blocking system audio. Open System Settings → Privacy & Security → "
        + "Screen & System Audio Recording, switch on Speech Coach (shows as \"Electron\" while in development), then restart the app.");
    });
    screen.getVideoTracks().forEach((t) => t.stop());
    if (!screen.getAudioTracks().length) throw new Error("No system audio track. Is Screen & System Audio Recording allowed for Speech Coach?");
    callRecorders = [record(mic, "me"), record(new MediaStream(screen.getAudioTracks()), "them")];
    callStartedAt = Date.now();
  } catch (e) {
    $("callStatus").textContent = `Couldn't start recording: ${e.message}`;
    return;
  }
  window.desktop?.setRecording(true); // shows the notch pill (only exists inside the desktop app)
  $("callBtn").innerHTML = '<span class="dot"></span> Stop call';
  $("callBtn").classList.add("recording");
  $("callStatus").textContent = "Recording…";
}

// One MediaRecorder per track. Each resolves with {name, blob} when stopped.
function record(stream, name) {
  const rec = new MediaRecorder(stream), parts = [];
  rec.ondataavailable = (e) => parts.push(e.data);
  rec.done = new Promise((resolve) => (rec.onstop = () => {
    stream.getTracks().forEach((t) => t.stop()); // release the mic / screen capture
    resolve({ name, blob: new Blob(parts, { type: rec.mimeType }) });
  }));
  rec.start(1000); // hand over data every second, so a crash loses at most a second
  return rec;
}

async function stopCall() {
  callRecorders.forEach((r) => r.stop());
  const tracks = await Promise.all(callRecorders.map((r) => r.done));
  callRecorders = [];
  window.desktop?.setRecording(false);
  $("callBtn").innerHTML = '<span class="dot"></span> Record call';
  $("callBtn").classList.remove("recording");
  $("callStatus").textContent = "Saving…";
  const form = new FormData();
  tracks.forEach(({ name, blob }) => form.append(name, blob, `${name}.webm`));
  form.append("started_at", callStartedAt);
  const res = await fetch("/api/calls", { method: "POST", body: form });
  const data = await res.json();
  $("callStatus").textContent = res.ok ? "" : data.error;
  if (res.ok) location.hash = `#/calls/${data.id}`; // opens the call; it shows "Transcribing…" until done
}

// ---------------------------------------------------------------- history
async function showHistory(id) {
  const sessions = await getJSON("/api/sessions");
  const picked = id && sessions.find((s) => s.id === id);
  $("historyDetail").innerHTML = picked
    ? `<div class="row" style="margin-top:0;justify-content:space-between">
         <a class="back" href="#/history">← All sessions</a>
         <button class="btn danger" id="deleteSession">Delete recording</button></div>
       <div class="eyebrow" style="margin-top:12px">${esc(picked.prompt)}</div>${resultsHtml(picked)}`
    : "";
  if (picked) $("deleteSession").onclick = async () => {
    if (!confirm("Delete this recording? This can't be undone.")) return;
    await fetch(`/api/sessions/${picked.id}`, { method: "DELETE" });
    location.hash = "#/history"; // back to the list, which re-reads sessions without this one
  };
  $("history").innerHTML = sessions.map((s) => `
    <tr data-id="${s.id}">
      <td>${s.id.replace("_", " ").slice(0, 16).replace(/-(\d\d)$/, ":$1")}</td>
      <td>${esc(s.prompt)}</td><td class="num">${s.metrics.wpm}</td><td class="num">${s.metrics.filler_total}</td>
      <td class="num">${s.feedback.structure_score ?? "–"}</td></tr>`).join("")
    || `<tr><td colspan="5" class="empty">No sessions yet. Record your first one on the Practice page.</td></tr>`;
  document.querySelectorAll("#history tr[data-id]").forEach((row) => {
    row.onclick = () => { location.hash = `#/history/${row.dataset.id}`; scrollTo(0, 0); };
  });
}

// ---------------------------------------------------------------- settings
let questions = []; // the bank as you're editing it; only written to prompts.json when you click Save

async function showSettings() {
  questions = await getJSON("/api/questions");
  renderQuestions();
  $("coachText").value = (await getJSON("/api/coach-prompt")).text;
  $("qMsg").textContent = $("cMsg").textContent = "";
}

document.querySelectorAll("[data-tab]").forEach((tab) => {
  tab.onclick = () => {
    document.querySelectorAll("[data-tab]").forEach((t) => t.classList.toggle("active", t === tab));
    document.querySelectorAll("[data-panel]").forEach((p) => (p.hidden = p.dataset.panel !== tab.dataset.tab));
  };
});

function renderQuestions() {
  $("qCount").textContent = `${questions.length} questions`;
  $("qList").innerHTML = questions.map((q, i) => `
    <li><span class="n">${i + 1}</span><input data-i="${i}" value="${esc(q)}">
      <button class="icon-btn" data-del="${i}" title="Delete">×</button></li>`).join("");
  $("qList").querySelectorAll("input").forEach((el) => (el.oninput = () => { questions[el.dataset.i] = el.value; unsaved("qMsg"); }));
  $("qList").querySelectorAll("[data-del]").forEach((el) => (el.onclick = () => {
    questions.splice(el.dataset.del, 1);
    renderQuestions();
    unsaved("qMsg");
  }));
}

$("addQuestion").onsubmit = (e) => {
  e.preventDefault(); // stop the browser from reloading the page on form submit
  const q = $("newQuestion").value.trim();
  if (!q) return;
  questions.unshift(q); // newest at the top so you can see it was added
  $("newQuestion").value = "";
  renderQuestions();
  unsaved("qMsg");
};

$("saveQuestions").onclick = () => save("/api/questions", questions, "qMsg");
$("saveCoach").onclick = () => save("/api/coach-prompt", { text: $("coachText").value }, "cMsg");
$("coachText").oninput = () => unsaved("cMsg");

// Sends the data to the server and shows "Saved" or the server's error message next to the button.
async function save(url, body, msgId) {
  const res = await fetch(url, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await res.json();
  $(msgId).className = `save-msg ${res.ok ? "ok" : "err"}`;
  $(msgId).textContent = res.ok ? "✓ Saved" : data.error;
}
function unsaved(msgId) { $(msgId).className = "save-msg muted"; $(msgId).textContent = "Unsaved changes"; }

// ---------------------------------------------------------------- small helpers
// Escape text before inserting it as HTML, so odd characters can't break the page.
const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

route();
