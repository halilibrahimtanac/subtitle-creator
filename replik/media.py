"""Local media pipeline. All blocking processes run outside the GUI thread."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from threading import Event

from PySide6.QtCore import QThread, Signal

from .captions import Cue, check_cues
from .recognize import ROOT, installed


@dataclass(frozen=True)
class Video:
    path: Path
    duration: int
    width: int
    height: int
    audio: bool


class Cancelled(Exception):
    pass


class Job(QThread):
    progress = Signal(str, int)
    result = Signal(object)
    error = Signal(str)
    cancelled = Signal()

    def __init__(self, operation, *args):
        super().__init__()
        self.operation = operation
        self.args = args
        self.stopped = Event()
        self.process = None

    def run(self):
        try:
            value = self.operation(self, *self.args)
            self.result.emit(value)
        except Cancelled:
            pass
        except Exception as exc:  # noqa: BLE001 - surface worker errors at the GUI boundary
            self.error.emit(str(exc))

    def cancel(self):
        self.stopped.set()
        self.cancelled.emit()
        process = self.process
        if process is not None:
            process.kill()

    def check(self):
        if self.stopped.is_set():
            raise Cancelled

    def execute(self, args, *, cwd=ROOT, on_line=None):
        self.check()
        # A separate file keeps verbose FFmpeg errors from filling a pipe.
        with (
            tempfile.TemporaryFile() as errors,
            subprocess.Popen(
                args,
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=errors,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            ) as process,
        ):
            self.process = process
            chunks = []
            try:
                self.check()
                for raw in process.stdout:
                    self.check()
                    line = raw.decode("utf-8", "replace")
                    if on_line:
                        on_line(line)
                    else:
                        chunks.append(line)
                code = process.wait()
                self.check()
            finally:
                self.process = None
                if process.poll() is None:
                    process.kill()
            if code != 0:
                errors.seek(0)
                detail = errors.read().decode("utf-8", "replace").strip()[-1200:]
                raise RuntimeError(detail or f"İşlem durdu (kod {code}).")
            return "".join(chunks)


def executable(name: str):
    program = shutil.which(name)
    if not program:
        raise RuntimeError(f"{name} bulunamadı. FFmpeg ve FFprobe'u PATH'e ekleyin.")
    return program


def probe(job: Job, path: Path) -> Video:
    job.progress.emit("Video bilgileri okunuyor…", -1)
    raw = job.execute(
        [
            executable("ffprobe"),
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(path),
        ]
    )
    data = json.loads(raw)
    streams = data.get("streams", [])
    track = next(
        (
            s
            for s in streams
            if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    if not track:
        raise ValueError("Dosyada oynatılabilir bir video akışı bulunamadı.")
    duration = round(float(data["format"].get("duration") or track.get("duration") or 0) * 1000)
    if duration <= 0:
        raise ValueError("Video süresi okunamadı.")
    w, h = track["width"], track["height"]
    sar = track.get("sample_aspect_ratio", "1:1")
    if ":" in sar:
        x, y = map(int, sar.split(":"))
        if x and y:
            w = round(w * x / y)
    if any(abs(item.get("rotation", 0)) % 180 == 90 for item in track.get("side_data_list", [])):
        w, h = h, w
    return Video(path, duration, w, h, any(s["codec_type"] == "audio" for s in streams))


def ffmpeg(source: Path) -> list[str]:
    return [
        executable("ffmpeg"),
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-copyts",
        "-start_at_zero",
        "-i",
        str(source),
    ]


def recognize(job: Job, video: Video, device: str, language: str):
    if not video.audio:
        raise ValueError("Bu videoda ses kanalı yok. Altyazıları elle ekleyebilirsiniz.")
    worker = [sys.executable, "-m", "replik.recognize"]
    if not installed():
        job.progress.emit("large-v3-turbo indiriliyor (1,6 GB)…", -1)
        try:
            job.execute(worker + ["--download"])
        except RuntimeError as exc:
            raise RuntimeError(f"Model indirilemedi. İlk kurulum için internet gerekli.\n{exc}") from exc
    with tempfile.TemporaryDirectory(prefix="replik-") as tmp:
        audio = Path(tmp) / "audio.wav"
        job.progress.emit("Ses hazırlanıyor…", -1)
        job.execute(
            ffmpeg(video.path)
            + [
                "-map",
                "0:a:0",
                "-vn",
                "-af",
                "aresample=async=1:first_pts=0",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(audio),
            ]
        )

        def attempt(target):
            label = "GPU" if target == "cuda" else "CPU"
            cues = []
            detected = None
            job.progress.emit(f"{label} · Model yükleniyor…", -1)

            def update(line):
                nonlocal detected
                data = json.loads(line)
                if "language" in data:
                    detected = data["language"]
                    job.progress.emit(f"{label} · Konuşma çözümleniyor…", -1)
                if "cue" in data:
                    cue = Cue(**data["cue"])
                    cues.append(cue)
                    job.progress.emit(f"{label} · {len(cues)} altyazı", int(cue.end * 100 / video.duration))

            job.execute(
                worker
                + [
                    "--audio",
                    str(audio),
                    "--duration",
                    str(video.duration),
                    "--device",
                    target,
                    "--language",
                    language,
                ],
                on_line=update,
            )
            return cues, detected, label

        if device == "cpu":
            result = attempt("cpu")
        else:
            try:
                result = attempt("cuda")
            except RuntimeError as exc:
                if device != "auto":
                    raise RuntimeError(
                        f"GPU kullanılamadı. CUDA kurulumunu kontrol edin veya CPU seçin.\n{exc}"
                    ) from exc
                job.progress.emit("GPU kullanılamadı, CPU ile deneniyor…", -1)
                result = attempt("cpu")
    if not result[0]:
        raise ValueError("Konuşma algılanamadı. Ses kanalını ve dil seçimini kontrol edin.")
    check_cues(result[0], video.duration)
    return result


def export_video(job: Job, video: Video, script: str, target: Path, device="auto"):
    if target.resolve() == video.path.resolve() or (target.exists() and target.samefile(video.path)):
        raise ValueError("Kaynak videonun üzerine yazılamaz. Farklı bir dosya seçin.")
    job.progress.emit("Altyazılar videoya gömülüyor…", 0)
    # Relative, fixed filter path avoids all FFmpeg quoting issues on Windows.
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".replik-") as tmp:
        root = Path(tmp)
        (root / "captions.ass").write_text(script, encoding="utf-8")
        output = root / "video.mp4"

        def update(line):
            if line.startswith("out_time_us="):
                value = line.partition("=")[2].strip()
                if value.isdigit():
                    percent = min(99, int(value) // (video.duration * 10))
                    job.progress.emit(f"{encoder} · MP4 hazırlanıyor…", percent)

        inputs = ffmpeg(video.path) + [
            "-map",
            "0:V:0",
            "-map",
            "0:a:0?",
            "-sn",
            "-dn",
            "-vf",
            "pad=ceil(iw/2)*2:ceil(ih/2)*2,ass=captions.ass",
        ]
        outputs = [
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            "-progress",
            "pipe:1",
            "-nostats",
            str(output),
        ]
        encoders = {
            "NVENC": ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19", "-b:v", "0"],
            "CPU": ["-c:v", "libx264", "-crf", "18", "-preset", "medium"],
        }
        order = {"auto": ["NVENC", "CPU"], "cuda": ["NVENC"], "cpu": ["CPU"]}
        for encoder in order[device]:
            job.progress.emit(f"{encoder} · MP4 hazırlanıyor…", 0)
            try:
                job.execute(inputs + encoders[encoder] + outputs, cwd=root, on_line=update)
                break
            except RuntimeError as exc:
                if encoder == "CPU":
                    raise
                if device == "cuda":
                    raise RuntimeError(f"NVENC ile dışa aktarılamadı. CPU ile deneyin.\n{exc}") from exc
        job.check()
        output.replace(target)
    return target
