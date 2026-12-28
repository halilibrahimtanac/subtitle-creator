import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QFileDialog

from replik import captions, window
from replik.ai_api import ApiSettings
from replik.captions import Cue, read_subtitles
from replik.media import Video
from replik.translation import parse_reply
from replik.window import Window


def response(items):
    content = json.dumps({"segments": items}, ensure_ascii=False)
    choice = {"finish_reason": "stop", "message": {"content": content}}
    return json.dumps({"choices": [choice]}).encode()


@pytest.mark.parametrize(
    "items",
    [
        [],
        [{"id": 1, "text": "A"}, {"id": 1, "text": "B"}],
        [{"id": 1, "text": "A"}, {"id": 3, "text": "B"}],
        [{"id": 1, "text": "A"}, {"id": 2, "text": " "}],
        [{"id": 1, "text": "A"}, {"id": 2, "text": None}],
    ],
)
def test_invalid_translation(items):
    with pytest.raises(ValueError, match="geçersiz"):
        parse_reply(response(items), [{"id": 1}, {"id": 2}])


@pytest.fixture
def service(monkeypatch):
    requests = []
    release = Event()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, self.headers.get("Authorization"), data))
            segments = json.loads(data["messages"][1]["content"])["segments"]
            if self.server.mode == "wait":
                release.wait(5)
                return
            if self.server.mode == "redirect":
                self.send_response(307)
                self.send_header("Location", "/other")
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            if self.server.mode == "broken" and len(requests) == 2:
                segments = []
            items = [{"id": s["id"], "text": f"Çeviri {s['id']}"} for s in reversed(segments)]
            self.wfile.write(response(items))

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.mode = "ok"
    settings = ApiSettings(f"http://127.0.0.1:{server.server_port}/v1", "demo", "dummy")
    monkeypatch.setattr(window, "load_settings", lambda: settings)
    thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    try:
        yield server, requests
    finally:
        release.set()
        server.shutdown()
        thread.join()
        server.server_close()


@pytest.fixture
def editor(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(captions, "SUBTITLE_ROOT", tmp_path)
    win = Window()
    win.video = Video(tmp_path / "private.mp4", 30_000, 1280, 720, True)
    win.player.timeline.duration = win.video.duration
    assert not win.editor.translate.isEnabled()
    cues = [Cue(i * 1000, i * 1000 + 900, f"Source {i + 1}") for i in range(21)]
    win.recognized((cues, "en", "CPU"))
    assert win.editor.translate.isEnabled()
    yield win
    if win.job:
        win.cancel()
        win.job.wait(3000)
        app.processEvents()
    win.confirm = lambda *args: True
    win.close()
    app.processEvents()


def run_translation(win, cancel_when=None):
    errors = []
    win.error = errors.append
    QTimer.singleShot(0, lambda: QApplication.activeModalWidget().start.click())
    win.editor.translate.click()
    assert win.job and not win.editor.isEnabled()
    loop = QEventLoop()
    win.job.finished.connect(loop.quit)
    timer = QTimer()
    if cancel_when:
        timer.timeout.connect(lambda: win.stop_btn.click() if cancel_when() else None)
        timer.start(10)
    QTimer.singleShot(4000, loop.quit)
    loop.exec()
    timer.stop()
    assert win.job is None
    assert win.editor.translate.isEnabled()
    return errors


def test_translate_and_switch(editor, service):
    _, requests = service
    win = editor
    source = win.pair
    original = win.editor.cues
    win.editor.text.setPlainText("Unsaved edit")
    win.player.refresh(1100)
    assert not run_translation(win)
    assert len(requests) == 2
    path, auth, data = requests[0]
    assert (path, auth) == ("/v1/chat/completions", "Bearer dummy")
    assert data["model"] == "demo"
    assert "private.mp4" not in str(data)
    assert "Türkçe" in data["messages"][0]["content"]
    first = json.loads(data["messages"][1]["content"])
    assert first["segments"][0] == {"id": 1, "text": "Unsaved edit"}
    second = json.loads(requests[1][2]["messages"][1]["content"])
    assert second["context"][-1] == {"source": "Source 20", "translation": "Çeviri 20"}
    assert win.player.screen.caption == "Çeviri 2"
    assert win.pair[0].name == "private.tr.srt"
    result, style, language = read_subtitles(win.pair[1], win.video.duration)
    assert language == "tr" and style == win.style_panel.value()
    assert result == [Cue(c.start, c.end, f"Çeviri {i}") for i, c in enumerate(original, 1)]
    assert read_subtitles(win.pair[0], win.video.duration)[0] == result
    assert win.has_unsaved_changes() and not win.dirty
    win.style_panel.pick("#FF946A")
    win.editor.text.setPlainText("Yeni")
    win.save_btn.click()
    win.editor.tracks.setCurrentIndex(0)
    assert win.pair == source and win.dirty
    assert win.style_panel.value() == style
    assert win.editor.cues[0].text == "Unsaved edit"
    assert read_subtitles(source[0], win.video.duration)[0][0].text == "Source 1"
    win.save_btn.click()
    win.editor.tracks.setCurrentIndex(1)
    assert win.style_panel.value().color == "#FF946A"
    assert "Yeni" in win.contents("srt")
    assert not win.has_unsaved_changes()
    win.editor.tracks.setCurrentIndex(0)
    assert not run_translation(win)
    assert win.pair[0].name == "private.tr (2).srt"
    assert win.editor.tracks.count() == 3


@pytest.mark.parametrize("mode", ["broken", "redirect", "wait"])
def test_no_partial_translation(editor, service, mode):
    server, requests = service
    server.mode = mode
    original = editor.pair
    errors = run_translation(editor, (lambda: bool(requests)) if mode == "wait" else None)
    assert len(requests) == (2 if mode == "broken" else 1)
    assert len(errors) == (0 if mode == "wait" else 1)
    assert editor.pair == original and editor.editor.cues[0].text == "Source 1"
    assert editor.editor.tracks.isHidden()
    assert set(original[0].parent.iterdir()) == set(original)


def test_missing_settings_and_decline(editor, service, monkeypatch):
    _, requests = service
    QTimer.singleShot(0, lambda: QApplication.activeModalWidget().reject())
    editor.editor.translate.click()
    assert not requests and not editor.job
    monkeypatch.setattr(window, "load_settings", lambda: None)
    opened = []
    monkeypatch.setattr(editor, "open_api_settings", lambda: opened.append(True))
    editor.editor.translate.click()
    assert opened and not requests and not editor.job


def test_export_active_track(editor, service, monkeypatch):
    win = editor
    assert not run_translation(win)
    exports = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda parent, title, path, fmt: (path, fmt))
    monkeypatch.setattr(win, "run", lambda *args: exports.append(args))
    win.export("mp4")
    task, _, _, script, target, _ = exports.pop()
    assert task == window.export_video and target.name == "private_altyazili_tr.mp4"
    assert "Çeviri 1" in script and "Source 1" not in script
    win.editor.tracks.setCurrentIndex(0)
    win.export("mp4")
    _, _, _, script, target, _ = exports.pop()
    assert target.name == "private_altyazili.mp4"
    assert "Source 1" in script and "Çeviri 1" not in script
