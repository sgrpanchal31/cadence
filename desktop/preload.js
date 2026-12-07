// Runs inside the page before it loads, with access to Electron. It hands the page exactly one
// safe function, window.desktop.setRecording(true/false), instead of all of Electron.
// In a normal browser (`uv run server.py`) window.desktop doesn't exist, so app.js checks for it.
const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("desktop", {
  setRecording: (on) => ipcRenderer.send("recording", on),
});
