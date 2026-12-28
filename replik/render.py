"""One virtual canvas and the same line breaks for Qt and FFmpeg/libass."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPen,
    QTextLayout,
    QTextOption,
)

from .captions import Cue, Style, clean


@dataclass(frozen=True)
class Canvas:
    width: int
    height: int

    @classmethod
    def for_video(cls, width: int, height: int):
        ratio = width / height
        h = max(1080, round(840 / ratio))
        return cls(round(h * ratio), h)

    @property
    def x(self):
        return round(self.width * 0.05)

    @property
    def y(self):
        return round(self.height * 0.065)


def font_for(style: Style) -> QFont:
    font = QFont(style.font)
    font.setPixelSize(100)
    font.setBold(style.bold)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


@lru_cache(maxsize=1024)
def layout(text: str, style: Style, canvas: Canvas) -> tuple[list[str], int]:
    font = font_for(style)
    metrics = QFontMetricsF(font)
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    size = style.size
    while True:
        lines = []
        available = (canvas.width - 2 * canvas.x) * metrics.height() / size
        for paragraph in clean(text).splitlines():
            # Qt counts UTF-16 code units, even for characters outside the BMP.
            encoded = paragraph.encode("utf-16-le")
            block = QTextLayout(paragraph, font)
            block.setTextOption(option)
            block.beginLayout()
            while (line := block.createLine()).isValid():
                line.setLineWidth(available)
                start = line.textStart() * 2
                raw = encoded[start : start + line.textLength() * 2]
                lines.append(raw.decode("utf-16-le").strip())
            block.endLayout()
        if len(lines) * size <= canvas.height - 2 * canvas.y or size <= 10:
            return lines, size
        size = max(10, int(size * 0.85))


def border(style: Style, size: int) -> float:
    return round(size * 0.048, 2) if style.outline else 0.0


def paint_caption(painter: QPainter, rect: QRectF, canvas: Canvas, text: str, style: Style):
    lines, size = layout(text, style, canvas)
    font = font_for(style)
    metrics = QFontMetricsF(font)
    scale = size / metrics.height()
    col, row = (style.position - 1) % 3, (style.position - 1) // 3
    height = size * len(lines)
    top = (canvas.height - canvas.y - height, (canvas.height - height) / 2, canvas.y)[row]
    painter.save()
    painter.setClipRect(rect)
    painter.translate(rect.topLeft())
    painter.scale(rect.width() / canvas.width, rect.height() / canvas.height)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    for i, line in enumerate(lines):
        width = metrics.horizontalAdvance(line) * scale
        x = (canvas.x, (canvas.width - width) / 2, canvas.width - canvas.x - width)[col]
        y = top + i * size + metrics.ascent() * scale
        path.addText(x / scale, y / scale, font, line)
    painter.scale(scale, scale)
    if style.outline:
        pen = QPen(QColor("#0B0B0D"), 2 * border(style, size) / scale)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.strokePath(path, pen)
    painter.fillPath(path, QColor(style.color))
    painter.restore()


def ass_time(ms: int) -> str:
    total, cs = divmod((ms + 5) // 10, 100)
    minutes, seconds = divmod(total, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}.{cs:02}"


def escape_ass(line: str) -> str:
    # Keep literal backslashes (e.g. \N) and braces out of the ASS override syntax.
    return line.replace("\\", "\\\u2060").replace("{", r"\{").replace("}", r"\}")


def ass_script(cues: list[Cue], style: Style, canvas: Canvas) -> str:
    rgb = style.color
    bgr = rgb[5:7] + rgb[3:5] + rgb[1:3]
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {canvas.width}
PlayResY: {canvas.height}
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,{style.font},{style.size},&H00{bgr},&H00{bgr},&H000D0B0B,&H00000000,{-int(style.bold)},0,0,0,100,100,0,0,1,{border(style, style.size)},0,{style.position},{canvas.x},{canvas.x},{canvas.y},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for cue in cues:
        lines, size = layout(cue.text, style, canvas)
        body = r"\N".join(escape_ass(line) for line in lines)
        if size != style.size:
            body = rf"{{\fs{size}\bord{border(style, size)}}}" + body
        start, end = ass_time(cue.start), ass_time(cue.end)
        if start == end:
            end = ass_time(cue.start + 10)
        events.append(f"Dialogue: 0,{start},{end},Main,,0,0,0,,{body}\n")
    return header + "".join(events)
