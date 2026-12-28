"""Millisecond timeline shared by the editor, the recognizer and all writers."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

MODEL = "large-v3-turbo"
SUBTITLE_ROOT = Path(__file__).resolve().parents[1] / "Altyazılar"


@dataclass
class Cue:
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class Style:
    font: str = "Arial"
    size: int = 62
    color: str = "#FFFFFF"
    position: int = 2  # ASS numbering: bottom-left = 1, top-right = 9
    bold: bool = True
    outline: bool = True

    def __post_init__(self):
        if not isinstance(self.font, str) or not self.font.strip() or re.search(r"[,\r\n]", self.font):
            raise ValueError("Geçersiz yazı tipi.")
        if type(self.size) is not int or not 16 <= self.size <= 140:
            raise ValueError("Boyut 16 ile 140 arasında olmalı.")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", self.color):
            raise ValueError("Geçersiz yazı rengi.")
        if type(self.position) is not int or not 1 <= self.position <= 9:
            raise ValueError("Geçersiz altyazı konumu.")
        if type(self.bold) is not bool or type(self.outline) is not bool:
            raise ValueError("Geçersiz yazı biçimi.")


def timestamp(ms: int, separator=".") -> str:
    total, fraction = divmod(ms, 1000)
    minutes, seconds = divmod(total, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}{separator}{fraction:03}"


def milliseconds(value: str) -> int:
    match = re.fullmatch(r"(\d{1,4}):([0-5]\d):([0-5]\d)[.,](\d{3})", value.strip())
    if not match:
        raise ValueError("Zamanı 00:00:00.000 biçiminde girin.")
    h, m, s, ms = map(int, match.groups())
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def check_cues(cues: list[Cue], duration: int):
    if not cues:
        raise ValueError("Henüz altyazı yok.")
    previous = 0
    for n, cue in enumerate(cues, 1):
        if not isinstance(cue.text, str) or not cue.text.strip():
            raise ValueError(f"{n}. altyazı boş. Metin girin veya satırı silin.")
        if not 0 <= cue.start < cue.end <= duration:
            raise ValueError(f"{n}. altyazının zamanları video sınırları içinde ve artan olmalı.")
        if cue.start < previous:
            raise ValueError(f"{n}. altyazı önceki satırla çakışıyor.")
        previous = cue.end


def clean(text: str) -> str:
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def srt(cues: list[Cue]) -> str:
    return "".join(
        f"{i}\n{timestamp(c.start, ',')} --> {timestamp(c.end, ',')}\n{clean(c.text)}\n\n"
        for i, c in enumerate(cues, 1)
    )


def project(source: Path, language: str | None, cues: list[Cue], style: Style) -> str:
    data = {
        "video": source.name,
        "language": language,
        "time_unit": "seconds",
        "style": asdict(style),
        "segments": [
            {"id": i, "start": c.start / 1000, "end": c.end / 1000, "text": clean(c.text)}
            for i, c in enumerate(cues, 1)
        ],
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def read_subtitles(path: Path, duration: int) -> tuple[list[Cue], Style | None, str | None]:
    content = path.read_text(encoding="utf-8-sig").strip()
    cues = []
    style = language = None
    if path.suffix.lower() == ".json":
        data = json.loads(content)
        style = Style(**data["style"]) if "style" in data else None
        language = data.get("language")
        for seg in data["segments"]:
            cues.append(Cue(round(float(seg["start"]) * 1000), round(float(seg["end"]) * 1000), seg["text"]))
    else:
        for block in re.split(r"\n[ \t]*\n+", content):
            lines = block.splitlines()
            if lines and lines[0].strip().isdigit():
                lines.pop(0)
            if not lines or "-->" not in lines[0]:
                raise ValueError("SRT zaman satırı bulunamadı.")
            start, end = lines[0].split("-->", 1)
            cues.append(Cue(milliseconds(start), milliseconds(end), "\n".join(lines[1:])))
    check_cues(cues, duration)
    return cues, style, language


def write_text(path: Path, text: str):
    """Avoid truncating an existing file if a write fails."""
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        tmp = Path(temp.name)
    try:
        tmp.write_text(text, encoding="utf-8", newline="\n")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def subtitle_folder(video: Path) -> Path:
    # A filename such as "...mp4" must never turn into a parent directory.
    name = video.stem.rstrip(" .") or "Video"
    return SUBTITLE_ROOT / name


def unused_pair(video: Path, language: str = "") -> tuple[Path, Path]:
    folder = subtitle_folder(video)
    name = folder.name + (f".{language}" if language else "")
    suffix = ""
    i = 1
    while True:
        files = tuple(folder / f"{name}{suffix}.{ext}" for ext in ("srt", "json"))
        if not any(p.exists() for p in files):
            return files
        i += 1
        suffix = f" ({i})"


def segment_cues(segment, previous_end: int, duration: int) -> list[Cue]:
    """Split long Whisper segments at word boundaries, preserving word spacing."""
    cues = []

    def emit(start, end, text):
        lower = cues[-1].end if cues else previous_end
        start = max(lower, round(start * 1000))
        end = min(duration, round(end * 1000))
        if text.strip() and end > start:
            cues.append(Cue(start, end, text.strip()))

    if not segment.words:
        emit(segment.start, segment.end, segment.text)
        return cues

    start = end = segment.words[0].start
    text = ""
    for word in segment.words:
        if (
            text
            and end > start
            and (
                word.start - end >= 0.60
                or word.end - start > 5.5
                or len(text + word.word) > 68
                or (end - start > 1.2 and text.rstrip().endswith((".", "!", "?", "…")))
            )
        ):
            emit(start, end, text)
            start = word.start
            text = ""
        text += word.word
        end = word.end
    emit(start, end, text)
    return cues
