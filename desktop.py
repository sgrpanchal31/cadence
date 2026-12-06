"""Speech Coach as a Mac app: the server and its own window, in one process.

Start it with:  uv run desktop.py   (the Speech Coach.app built by make_app.sh runs this)

Closing the window ends this script, and the server goes with it, so nothing
keeps running in the background. For development, `uv run server.py` still works.
"""
import threading

import AppKit  # Apple's Mac UI library (installed with pywebview), used to reach WebKit settings
import webview  # pywebview: opens a native Mac window that shows a web page
from webview.platforms.cocoa import BrowserView  # pywebview's Mac window code

from server import app

PORT = 5050

# daemon=True: this thread never keeps the program alive on its own, so when the
# window closes and the main program ends, the server stops too.
# No debug mode here: its auto-reloader starts a second process that would outlive the window.
threading.Thread(target=lambda: app.run(port=PORT), daemon=True).start()


def enable_mic_then_load(window):
    # WebKit hides the page's mic API (navigator.mediaDevices) in app windows unless this
    # setting is on, and it decides when a page loads. So: open empty, switch on, then load.
    window.events.shown.wait()  # this runs in its own thread, possibly before the window exists
    def switch_on():  # WebKit settings must be changed on the main (UI) thread
        web_view = BrowserView.instances[window.uid].webview  # pywebview's own handle on the page view
        web_view.configuration().preferences().setValue_forKey_(True, "mediaDevicesEnabled")
    AppKit.NSOperationQueue.mainQueue().addOperationWithBlock_(switch_on)
    window.load_url(f"http://localhost:{PORT}")


# TODO(human): pick the window's title and size (see webview.create_window options).
window = webview.create_window("Speech Coach", width=1200, height=800)
webview.start(enable_mic_then_load, window)  # blocks until the window is closed (or Cmd+Q)
