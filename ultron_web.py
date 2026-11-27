"""Embed the MIT-licensed Sagar Tamang orb UI in the existing Qt assistant."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading

from PyQt6.QtCore import QTimer, QUrl
from PyQt6.QtWidgets import QMessageBox
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEnginePage

_server = None


class _Assets(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def list_directory(self, path):
        self.send_error(404)
        return None


def create_orb_view(parent):
    global _server
    root = Path(__file__).resolve().parent / "ultron_ui" / "out"
    if not (root / "index.html").exists():
        return None
    if _server is None:
        _server = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Assets, directory=str(root)))
        threading.Thread(target=_server.serve_forever, daemon=True, name="ultron-ui-assets").start()
    origin = f"http://127.0.0.1:{_server.server_port}"
    view = QWebEngineView(parent)
    view.setStyleSheet("background: #080503")
    view.setGeometry(parent.rect())

    def permission(url, feature):
        allowed = False
        if url.toString().rstrip('/') == origin and feature == QWebEnginePage.Feature.MediaVideoCapture:
            allowed = QMessageBox.question(parent, "Ultron hand gestures", "Allow the orb interface to use your webcam for hand gestures?") == QMessageBox.StandardButton.Yes
        policy = QWebEnginePage.PermissionPolicy.PermissionGrantedByUser if allowed else QWebEnginePage.PermissionPolicy.PermissionDeniedByUser
        view.page().setFeaturePermission(url, feature, policy)

    view.page().featurePermissionRequested.connect(permission)
    view.loadFinished.connect(lambda ok: view.setVisible(ok))
    view.page().renderProcessTerminated.connect(lambda *_: view.hide())
    view.setUrl(QUrl(origin + '/'))
    timer = QTimer(view)

    def sync():
        state = {"state": parent.state, "speaking": parent.speaking, "muted": parent.muted}
        view.page().runJavaScript("window.dispatchEvent(new CustomEvent('ultron-state', {detail:" + json.dumps(state) + "}));")

    timer.timeout.connect(sync)
    timer.start(250)
    view._state_timer = timer
    return view
