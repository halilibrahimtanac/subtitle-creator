import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

if os.name != "nt":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from replik import captions
from replik.captions import (
    Cue,
    Style,
    check_cues,
    milliseconds,
    project,
    read_subtitles,
    segment_cues,
    srt,
    timestamp,
    unused_pair,
    write_text,
)
from replik.media import Cancelled, Job, Video, export_video, probe, recognize
from replik.recognize import trim_leading_silence
from replik.render import Canvas, ass_script, ass_time, layout
from replik.theme import apply_theme
from replik.window import Window


@pytest.fixture(scope="session")
def app():
    instance = QApplication.instance() or QApplication([])
    apply_theme(instance)
    return instance


@pytest.fixture
def subtitle_root(tmp_path, monkeypatch):
    folder = tmp_path / "proje" / "Altyazılar"
    monkeypatch.setattr(captions, "SUBTITLE_ROOT", folder)
    return folder


@pytest.mark.parametrize("ms", [0, 1, 999, 60_001, 3_599_999, 360_000_001])
def test_time(ms):
    assert milliseconds(timestamp(ms)) == ms
    assert milliseconds(timestamp(ms, ",")) == ms


def test_ass_rounding():
    assert ass_time(59_996) == "0:01:00.00"
    assert ass_time(3_600_045) == "1:00:00.05"


def test_sidecars(tmp_path, subtitle_root):
    video = tmp_path / "görüşme.1.mp4"
    cues = [Cue(0, 3200, "Başlıyoruz!"), Cue(3250, 5999, "İkinci satır\nÇığ ÖÜ")]
    style = Style("Georgia", 77, "#F0A123", 8, False, True)
    sub, data = unused_pair(video)
    assert sub == subtitle_root / "görüşme.1" / "görüşme.1.srt"
    assert data == sub.with_suffix(".json")
    assert captions.subtitle_folder(Path("...mp4")).parent == subtitle_root
    sub.parent.mkdir(parents=True)
    write_text(sub, srt(cues))
    assert unused_pair(video)[1].name == "görüşme.1 (2).json"
    write_text(data, project(video, "tr", cues, style))
    assert "00:00:03,250 --> 00:00:05,999" in sub.read_text(encoding="utf-8")
    assert read_subtitles(sub, 6000) == (cues, None, None)
    assert read_subtitles(data, 6000) == (cues, style, "tr")
    assert unused_pair(video)[0].name == "görüşme.1 (2).srt"


def test_bad_cues_and_style():
    for cues in (
        [],
        [Cue(-1, 400, "a")],
        [Cue(0, 0, "a")],
        [Cue(5, 200, "  ")],
        [Cue(100, 1001, "a")],
        [Cue(0, 600, "a"), Cue(500, 800, "b")],
    ):
        with pytest.raises(ValueError):
            check_cues(cues, 1000)
    with pytest.raises(ValueError):
        Style(font="Arial,\n[Events]")
    with pytest.raises(ValueError):
        milliseconds("00:70:51.000")


def test_word_breaks():
    words = [
        SimpleNamespace(start=a, end=b, word=w)
        for a, b, w in [(0, 0.5, " Bir"), (0.5, 1.5, " cümle."), (2.5, 3.7, " İki!")]
    ]
    assert segment_cues(SimpleNamespace(words=words), 200, 3500) == [
        Cue(200, 1500, "Bir cümle."),
        Cue(2500, 3500, "İki!"),
    ]


def test_trim_only_confident_silence():
    samples = np.zeros(32000, dtype=np.float32)
    cue = Cue(100, 1800, "Merhaba")
    trim_leading_silence(cue, samples)
    assert cue.start == 100
    samples[8000:] = 0.1
    trim_leading_silence(cue, samples)
    assert cue.start == 420
    short = Cue(100, 650, "a")
    trim_leading_silence(short, samples)
    assert short.start == 100


def test_wrap_and_escape(app):
    text = r"🎬 Başlık {\pos(12,12)} \N" + "\n" + "Örnek yazı " * 7
    style = Style(color="#FFBB00", position=9)
    canvas = Canvas.for_video(1080, 1920)
    lines, _ = layout(text, style, canvas)
    assert len(lines) > 2
    assert "".join("".join(lines).split()) == "".join(text.split())
    script = ass_script([Cue(5, 1250, text)], style, canvas)
    assert "&H0000BBFF" in script and r"{\pos" not in script and "🎬" in script


def test_editor_and_live_preview(app, tmp_path, subtitle_root):
    window = Window()
    video = Video(tmp_path / "demo.mp4", 10_000, 1280, 720, True)
    window.video = video
    window.player.timeline.duration = video.duration
    window.editor.reset([], video)
    window.add_cue()
    window.editor.text.setPlainText("Gökyüzü")
    window.editor.start.setText("00:00:00.300")
    window.editor.change_times()
    window.style_panel.pick("#FF946A")
    window.player.refresh(300)
    assert window.player.screen.caption == "Gökyüzü"
    window.player.refresh(2500)
    assert window.player.screen.caption == ""
    window.editor.insert(5000, video)
    window.editor.start.setText("00:00:00.100")
    window.editor.change_times()
    assert window.editor.cues[1].start == 5000
    window.save_btn.click()
    assert window.pair[0] == subtitle_root / "demo" / "demo.srt"
    assert read_subtitles(window.pair[1], video.duration)[1].color == "#FF946A"
    window.editor.remove()
    assert len(window.editor.cues) == 1
    window.editor.remove()
    assert not window.save_btn.isEnabled()
    window.dirty = False
    window.close()


def test_auto_save_and_update_in_project(app, tmp_path, subtitle_root, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "Kayıt 01.mp4"
    source.with_suffix(".srt").write_text("Önceki kayıt", encoding="utf-8")
    window = Window()
    window.video = Video(source, 10000, 1280, 720, True)
    window.player.timeline.duration = window.video.duration
    window.recognized(([Cue(100, 2200, "İlk metin")], "tr", "CPU"))
    folder = subtitle_root / "Kayıt 01"
    sub, data = window.pair
    assert sub.parent == data.parent == folder
    assert not window.folder_btn.isHidden()
    assert str(folder) == window.folder_btn.toolTip()
    window.editor.text.setPlainText("Düzenlendi")
    window.save_btn.click()
    assert window.pair == (sub, data)
    for path in (sub, data):
        assert read_subtitles(path, 10000)[0][0].text == "Düzenlendi"
    window.recognized(([Cue(100, 2200, "Yeni çözümleme")], "tr", "CPU"))
    assert window.pair == (folder / "Kayıt 01 (2).srt", folder / "Kayıt 01 (2).json")
    assert read_subtitles(sub, 10000)[0][0].text == "Düzenlendi"
    assert source.with_suffix(".srt").read_text(encoding="utf-8") == "Önceki kayıt"
    assert not source.with_suffix(".json").exists()
    window.close()


def test_protect_source_and_cancel(tmp_path):
    source = tmp_path / "film.mp4"
    source.write_bytes(b"input")
    target = tmp_path / "export.mp4"
    target.write_bytes(b"previous export")
    job = Job(None)
    video = Video(source, 2000, 1920, 1080, True)
    with pytest.raises(ValueError):
        export_video(job, video, "", source)
    job.cancel()
    with pytest.raises(Cancelled):
        export_video(job, video, "", target)
    assert target.read_bytes() == b"previous export"
    assert source.read_bytes() == b"input"


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="FFmpeg missing")
@pytest.mark.parametrize("audio", [False, True])
def test_burn_in_by_frame(app, tmp_path, audio):
    source = tmp_path / "Örnek 'video'.mp4"
    out = tmp_path / "çıkış.mp4"
    cmd = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=320x240:r=25:d=2"]
    if audio:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono:d=2", "-c:a", "aac"]
    subprocess.run(cmd + ["-c:v", "libx264", str(source)], check=True)
    job = Job(None)
    video = probe(job, source)
    assert video.audio is audio
    style = Style(size=100, position=9, color="#FFFF00")
    script = ass_script([Cue(400, 1200, "Şehir")], style, Canvas.for_video(320, 240))
    export_video(job, video, script, out, os.environ.get("REPLIK_TEST_ENCODER", "cpu"))
    assert probe(job, out).audio is audio
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(out),
            "-an",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ]
    )
    frames = np.frombuffer(raw, np.uint8).reshape(-1, 240, 320, 3)
    assert len(frames) == 50
    # Exactly [400, 1200) ms at 25 fps. Top-right, yellow, background stays black.
    yellow = (frames[..., 0] > 150) & (frames[..., 1] > 150) & (frames[..., 2] < 90)
    assert np.flatnonzero(yellow.any(axis=(1, 2))).tolist() == list(range(10, 30))
    _, y, x = np.where(yellow)
    assert x.min() > 160 and y.max() < 100


@pytest.mark.skipif(not os.environ.get("REPLIK_TEST_VIDEO"), reason="Set REPLIK_TEST_VIDEO to a spoken video")
def test_whisper_offline(app, monkeypatch):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    job = Job(None)
    video = probe(job, Path(os.environ["REPLIK_TEST_VIDEO"]).resolve())
    cues, language, device = recognize(job, video, os.environ.get("REPLIK_TEST_DEVICE", "auto"), "")
    check_cues(cues, video.duration)
    assert language and device in {"GPU", "CPU"}
