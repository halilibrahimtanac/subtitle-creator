from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from uuid import uuid4

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QLineEdit

from replik import ai_api, api_dialog
from replik.ai_api import ApiSettings, load_settings, model_names, save_settings
from replik.api_dialog import ApiDialog


@pytest.mark.parametrize(
    "address",
    [
        "",
        "https://",
        "http://example.org/v1",
        "http://localhost.example.org",
        "https://user:pass@example.org",
        "https://example.org?token=value",
        "https://example.org#test",
    ],
)
def test_invalid_address(address):
    with pytest.raises(ValueError):
        ApiSettings(address, "model", "key").request("models")


def test_api_settings():
    settings = ApiSettings("https://example.org/v1/", "", "private-value")
    assert "private-value" not in repr(settings)
    request = settings.request("models")
    assert request.url().toString() == "https://example.org/v1/models"
    assert bytes(request.rawHeader("Authorization")) == b"Bearer private-value"
    with pytest.raises(ValueError, match="model"):
        settings.validate()
    for key in ("", "a b", "a\r\nX-Extra:value"):
        with pytest.raises(ValueError):
            ApiSettings(settings.base_url, "model", key).request("models")
    local = ApiSettings("http://localhost:8000/v1", "model", "")
    assert not local.request("models").hasRawHeader("Authorization")


@pytest.mark.parametrize("payload", [b"not json", b"{}", b'{"data":[{"id":null}]}'])
def test_invalid_model_list(payload):
    with pytest.raises(ValueError):
        model_names(payload)


@pytest.mark.skipif(ai_api.win32cred is None, reason="Windows Credential Manager required")
def test_credential_round_trip(monkeypatch):
    monkeypatch.setattr(ai_api, "TARGET", f"Replik/Test-{uuid4()}")
    assert load_settings() is None
    settings = ApiSettings("https://example.org/v1", "deneme-ç", "dummy-token")
    try:
        save_settings(settings)
        assert load_settings() == settings
    finally:
        save_settings(None)
    assert load_settings() is None


@pytest.fixture
def server():
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            auth = self.headers["Authorization"]
            requests.append((self.path, auth, self.headers.get("Content-Length")))
            if auth == "Bearer redirect":
                self.send_response(302)
                self.send_header("Location", "/other")
            elif auth == "Bearer valid":
                self.send_response(200)
            else:
                self.send_response(401)
            self.end_headers()
            self.wfile.write(b'{"data":[{"id":"beta"},{"id":"alpha"}]}')

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=httpd.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}/v1", requests
    finally:
        httpd.shutdown()
        thread.join()
        httpd.server_close()


def test_dialog_connection(server, monkeypatch):
    app = QApplication.instance() or QApplication([])
    address, requests = server
    saved = []
    monkeypatch.setattr(api_dialog, "load_settings", lambda: ApiSettings(address, "beta", "valid"))
    monkeypatch.setattr(api_dialog, "save_settings", saved.append)
    dialog = ApiDialog()
    assert dialog.key.echoMode() == QLineEdit.EchoMode.Password
    assert not requests
    for key, message in (("redirect", "302"), ("invalid", "reddedildi"), ("valid", "başarılı")):
        dialog.key.setText(key)
        loop = QEventLoop()
        dialog.network.finished.connect(loop.quit)
        QTimer.singleShot(3000, loop.quit)
        dialog.test_btn.click()
        assert not dialog.save_btn.isEnabled()
        loop.exec()
        assert message in dialog.status.text()
        assert dialog.save_btn.isEnabled()
        assert requests == [("/v1/models", f"Bearer {key}", None)]
        requests.clear()
    assert not saved
    assert dialog.model.count() == 2
    assert dialog.model.currentText() == "beta"
    dialog.model.setCurrentIndex(0)
    dialog.save_btn.click()
    app.processEvents()
    assert saved == [ApiSettings(address, "alpha", "valid")]
    assert not requests
    reopened = ApiDialog()
    reopened.address.setText("https://example.org/v1")
    assert not reopened.key.text()
    reopened.reject()
