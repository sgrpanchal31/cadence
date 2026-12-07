// Speech Coach as a desktop app (Electron's "main process": the part that can talk to macOS).
//
// Start it with:  cd desktop && npm start
//
// What it does:
//   1. Starts the Python server (Whisper, metrics, Claude) and stops it when you quit.
//   2. Opens the existing pages (http://localhost:5050) in a window.
//   3. Answers the page's microphone/screen-audio permission questions itself, so you
//      aren't asked on every launch. macOS still asks once, the very first time.
//   4. Shows a small "● REC" pill over the notch while recording, hidden from screen sharing.
const { app, BrowserWindow, desktopCapturer, ipcMain, screen, session, systemPreferences } = require("electron");
const { spawn } = require("child_process");
const path = require("path");

const PORT = 5050;
const URL = `http://localhost:${PORT}`;
// The folder with server.py. Inside the packaged app, __dirname points into the app bundle, so
// `npm run build` writes the project folder's path into the app's package.json (projectDir).
const PROJECT = app.isPackaged ? require("./package.json").projectDir : path.join(__dirname, "..");

// Lets Chromium capture the Mac's sound output ("loopback") without a virtual audio driver.
// Harmless if this Electron version already has it on by default.
app.commandLine.appendSwitch("enable-features", "MacLoopbackAudioForScreenShare,MacCatapLoopbackAudioForScreenShare");

let server, mainWindow, notch;

// ---------------------------------------------------------------- Python server
async function serverIsUp() {
  try { return (await fetch(URL)).ok; } catch { return false; }
}

async function startServer() {
  if (await serverIsUp()) return; // already running (e.g. you started `uv run server.py` yourself)
  // Apps opened from Finder don't load your terminal setup, so add where uv and claude live.
  const env = { ...process.env, PATH: `/opt/homebrew/bin:${process.env.HOME}/.local/bin:${process.env.PATH}` };
  // Run the Flask app without debug mode: debug's auto-reloader starts a second process
  // that would keep running after we quit.
  server = spawn("uv", ["run", "python", "-c", `from server import app; app.run(port=${PORT})`],
                 { cwd: PROJECT, env, stdio: "inherit" });
  // Whisper's import takes a few seconds, so wait until the server answers (up to 60s).
  for (let i = 0; i < 120 && !(await serverIsUp()); i++) await new Promise((r) => setTimeout(r, 500));
}

// ---------------------------------------------------------------- permissions
function allowOwnPage() {
  const ours = (url) => (url || "").startsWith(URL);
  // "media" = microphone; "display-capture" = screen capture, which is how we get the Mac's sound;
  // "clipboard-sanitized-write" = the Copy transcript button. Only our own localhost page gets them.
  const allowed = ["media", "display-capture", "clipboard-sanitized-write"];
  session.defaultSession.setPermissionRequestHandler((wc, permission, callback, details) =>
    callback(allowed.includes(permission) && ours(details.requestingUrl)));
  session.defaultSession.setPermissionCheckHandler((wc, permission, origin) => allowed.includes(permission) && ours(origin));
  // When the page asks to capture the screen (to get system audio), answer without the
  // screen-picker dialog: use the main screen and its sound. The page throws the video away.
  session.defaultSession.setDisplayMediaRequestHandler(async (request, callback) => {
    const [screenSource] = await desktopCapturer.getSources({ types: ["screen"] });
    callback({ video: screenSource, audio: "loopback" });
  });
}

// ---------------------------------------------------------------- windows
function createMainWindow() {
  mainWindow = new BrowserWindow({
    title: "Speech Coach", width: 1200, height: 800,
    webPreferences: { preload: path.join(__dirname, "preload.js") },
  });
  mainWindow.loadURL(URL);
}

// A black pill at the top centre of the screen, around the notch. The notch is black too, so
// the pill looks like the notch grew "ears": red dot on the left, timer on the right.
function createNotch() {
  const { width } = screen.getPrimaryDisplay().bounds;
  const pillWidth = 320, pillHeight = 32;
  notch = new BrowserWindow({
    width: pillWidth, height: pillHeight, x: Math.round((width - pillWidth) / 2), y: 0,
    type: "panel",            // a floating panel: never steals focus from your call app
    frame: false, transparent: true, hasShadow: false, resizable: false, movable: false,
    focusable: false, skipTaskbar: true, show: false, enableLargerThanScreen: true,
    // Our own local file, never a web page, so it's safe to let it use Electron directly.
    webPreferences: { nodeIntegration: true, contextIsolation: false },
  });
  notch.setAlwaysOnTop(true, "screen-saver");          // above the menu bar and full-screen apps
  notch.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });
  notch.setContentProtection(true);                   // left out of screenshots and screen sharing
  notch.setIgnoreMouseEvents(true);                   // clicks pass through to whatever is below
  notch.loadFile(path.join(__dirname, "notch.html"));
}

// Notch pill turned off for now (felt janky during interviews). Set to true to bring it back.
const SHOW_NOTCH = false;

// The page tells us when recording starts/stops (via preload.js), and we show/hide the pill.
ipcMain.on("recording", (event, on) => {
  if (on && SHOW_NOTCH) { notch.webContents.send("start"); notch.showInactive(); } // showInactive: don't take focus
  else notch.hide();
});

// ---------------------------------------------------------------- start / quit
// Only one copy of the app at a time. A second copy would find the first one's server on
// port 5050 and silently use it, even if that server is running older code.
if (!app.requestSingleInstanceLock()) app.quit();
app.on("second-instance", () => { mainWindow?.show(); mainWindow?.focus(); }); // bring the open one forward

app.whenReady().then(async () => {
  allowOwnPage();
  await systemPreferences.askForMediaAccess("microphone"); // macOS's own prompt; remembered after the first "Allow"
  await startServer();
  createMainWindow();
  createNotch();
});

app.on("window-all-closed", () => app.quit());
app.on("quit", () => server?.kill()); // stop the Python server we started
