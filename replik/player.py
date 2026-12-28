from __future__ import annotations

from bisect import bisect_right

from PySide6.QtCore import QPointF, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoFrame, QVideoSink
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QVBoxLayout, QWidget

from .captions import Style, timestamp
from .render import Canvas, paint_caption
from .theme import ACCENT, button, icon, label

CENTER = Qt.AlignmentFlag.AlignCenter
ROUND = Qt.PenCapStyle.RoundCap


class DropArt(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(180, 100)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(90, 50)
        for angle, ink, fill in [
            (-13, "#664237", "#372521"),
            (9, "#94563E", "#492F26"),
            (0, "#FE986E", "#241D1D"),
        ]:
            p.save()
            p.rotate(angle)
            p.setBrush(QColor(fill))
            p.setPen(QPen(QColor(ink), 1.5))
            p.drawRoundedRect(QRectF(-53, -32, 106, 64), 10, 10)
            p.restore()
        p.setPen(QPen(QColor(ACCENT), 3, Qt.PenStyle.SolidLine, ROUND))
        for i, h in enumerate([3, 6, 4, 8, 12, 7, 4, 9, 14, 10, 6, 3, 7, 5, 3]):
            p.drawLine(5 * i - 35, -h - 5, 5 * i - 35, h - 5)
        p.setPen(QPen(QColor("#FFE1D3"), 3, Qt.PenStyle.SolidLine, ROUND))
        p.drawLine(-23, 17, -9, 17)
        p.drawLine(-3, 17, 23, 17)
        p.end()


class Screen(QWidget):
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(235)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.video = None
        self.frame = QVideoFrame()
        self.style = Style()
        self.caption = ""
        self.dragging = False
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self.set_frame)
        self.empty = QWidget()
        layout = QVBoxLayout(self.empty)
        layout.setSpacing(7)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(DropArt(), alignment=CENTER)
        title = label("Videonu buraya sürükle", "title")
        title.setStyleSheet("font-size: 21px; font-weight: 600; letter-spacing: -0.4px;")
        layout.addWidget(title, alignment=CENTER)
        layout.addWidget(label("MP4, MOV, MKV, AVI veya WebM"), alignment=CENTER)
        layout.addSpacing(9)
        choose = button("  Video seç", "folder", "primary", height=38)
        choose.clicked.connect(self.clicked)
        layout.addWidget(choose, alignment=CENTER)
        QVBoxLayout(self).addWidget(self.empty, alignment=CENTER)

    def set_frame(self, frame):
        self.frame = QVideoFrame(frame)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        clip = QPainterPath()
        clip.addRoundedRect(box, 10, 10)
        p.setClipPath(clip)
        if self.video:
            p.fillRect(box, QColor("#090A0D"))
            v = self.video
            factor = min(box.width() / v.width, box.height() / v.height)
            target = QRectF(0, 0, v.width * factor, v.height * factor)
            target.moveCenter(box.center())
            if self.frame.isValid():
                options = QVideoFrame.PaintOptions()
                options.aspectRatioMode = Qt.AspectRatioMode.IgnoreAspectRatio
                self.frame.paint(p, target, options)
            if self.caption:
                paint_caption(p, target, Canvas.for_video(v.width, v.height), self.caption, self.style)
        else:
            fade = QRadialGradient(box.center(), box.width() * 0.55)
            fade.setColorAt(0, QColor("#26201F"))
            fade.setColorAt(1, QColor("#121418"))
            p.fillRect(box, fade)
            p.setPen(QPen(QColor(255, 235, 222, 24), 1.5, Qt.PenStyle.SolidLine, ROUND))
            for x in range(12, self.width(), 21):
                for y in range(12, self.height(), 21):
                    if abs(x - box.center().x()) > 157 or abs(y - box.center().y()) > 121:
                        p.drawPoint(x, y)
            p.setPen(QPen(QColor("#44444D"), 1.3, Qt.PenStyle.DashLine))
            p.drawRoundedRect(box, 10, 10)
        if self.dragging:
            p.fillRect(box, QColor(255, 148, 106, 35))
            p.setPen(QPen(QColor(ACCENT), 3))
            p.drawRoundedRect(box, 10, 10)
        p.end()


class Timeline(QWidget):
    seek = Signal(int)

    def __init__(self):
        super().__init__()
        self.duration = 0
        self.time = 0
        self.cues = []
        self.setFixedHeight(22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event):
        if self.duration and event.buttons() & Qt.MouseButton.LeftButton:
            ratio = (event.position().x() - 7) / max(1, self.width() - 14)
            self.seek.emit(round(max(0, min(1, ratio)) * self.duration))

    mouseMoveEvent = mousePressEvent

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        unit = (self.width() - 14) / max(1, self.duration)
        pos = 7 + self.time * unit
        p.setPen(QPen(QColor("#3C3F48"), 4, Qt.PenStyle.SolidLine, ROUND))
        p.drawLine(7, 11, self.width() - 7, 11)
        if self.duration:
            p.setPen(QPen(QColor("#8B6554"), 7))
            for cue in self.cues:
                p.drawLine(QPointF(7 + cue.start * unit, 11), QPointF(7 + cue.end * unit, 11))
            p.setPen(QPen(QColor(ACCENT), 4, Qt.PenStyle.SolidLine, ROUND))
            p.drawLine(QPointF(7, 11), QPointF(pos, 11))
            p.setBrush(QColor(ACCENT))
            p.drawEllipse(QPointF(pos, 11), 4, 4)
        p.end()


class Player(QFrame):
    openRequested = Signal()
    activeChanged = Signal(int)
    playbackError = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("panel")
        self.active = -1
        self.screen = Screen()
        self.audio = QAudioOutput(self)
        self.media = QMediaPlayer(self)
        self.media.setAudioOutput(self.audio)
        self.media.setVideoSink(self.screen.sink)
        self.timeline = Timeline()
        self.time = label("00:00:00  /  00:00:00", "time")
        self.play = button(symbol="play", role="ghost", tip="Oynat / duraklat (Boşluk)")
        self.prev = button(symbol="back", role="ghost", tip="Önceki altyazı")
        self.next = button(symbol="step", role="ghost", tip="Sonraki altyazı")
        self.mute = button(symbol="sound", role="ghost", tip="Sesi aç / kapat")
        self.speed = QComboBox()
        self.speed.setToolTip("Oynatma hızı")
        for value in (0.5, 0.75, 1.0, 1.25, 1.5, 2.0):
            self.speed.addItem(f"{value:g}×", value)
        self.speed.setCurrentIndex(2)
        self.speed.setFixedSize(83, 31)
        self.speed.currentIndexChanged.connect(lambda: self.media.setPlaybackRate(self.speed.currentData()))
        self.mute.clicked.connect(self.toggle_audio)
        self.play.clicked.connect(self.toggle)
        self.prev.clicked.connect(lambda: self.step(-1))
        self.next.clicked.connect(lambda: self.step(1))
        self.timeline.seek.connect(self.seek)
        self.screen.clicked.connect(self.toggle)
        self.media.positionChanged.connect(self.refresh)
        self.media.playbackStateChanged.connect(self.play_icon)
        self.media.errorOccurred.connect(lambda e, msg: self.playbackError.emit(msg))
        row = QHBoxLayout()
        row.setSpacing(2)
        self.controls = [self.prev, self.play, self.next, self.mute, self.speed]
        for w in self.controls:
            w.setEnabled(False)
        for w in self.controls[:3]:
            row.addWidget(w)
        row.addSpacing(10)
        row.addWidget(self.time)
        row.addStretch()
        row.addWidget(self.speed)
        row.addSpacing(5)
        row.addWidget(self.mute)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(13, 13, 13, 10)
        layout.setSpacing(5)
        layout.addWidget(self.screen, 1)
        layout.addWidget(self.timeline)
        layout.addLayout(row)

    def load(self, video):
        self.media.stop()
        self.screen.video = video
        self.screen.empty.hide()
        self.screen.set_frame(QVideoFrame())
        self.timeline.duration = video.duration
        self.timeline.cues = []
        self.media.setSource(QUrl.fromLocalFile(str(video.path)))
        self.media.pause()
        self.refresh(0)
        for widget in self.controls:
            widget.setEnabled(True)

    def toggle_audio(self):
        self.audio.setMuted(not self.audio.isMuted())
        self.mute.setIcon(icon("mute" if self.audio.isMuted() else "sound"))

    def toggle(self):
        if not self.screen.video:
            self.openRequested.emit()
        elif self.media.isPlaying():
            self.media.pause()
        else:
            if self.timeline.time >= self.timeline.duration:
                self.media.setPosition(0)
            self.media.play()

    def play_icon(self):
        self.play.setIcon(icon("pause" if self.media.isPlaying() else "play"))

    def step(self, direction):
        cues = self.timeline.cues
        if not cues:
            return
        pos = self.timeline.time
        index = bisect_right(cues, pos, key=lambda cue: cue.start)
        if direction < 0:
            index -= 1
            if index >= 0 and pos - cues[index].start < 300:
                index -= 1
        self.seek(cues[max(0, min(len(cues) - 1, index))].start)

    def seek(self, position):
        self.media.setPosition(position)
        self.refresh(position)

    def refresh(self, position=None):
        position = self.media.position() if position is None else position
        self.timeline.time = min(position, self.timeline.duration)
        self.timeline.update()
        self.time.setText(f"{timestamp(position)[:8]}  /  {timestamp(self.timeline.duration)[:8]}")
        cues = self.timeline.cues
        index = bisect_right(cues, position, key=lambda cue: cue.start) - 1
        if index >= 0 and position >= cues[index].end:
            index = -1
        text = cues[index].text if index >= 0 else ""
        if text != self.screen.caption:
            self.screen.caption = text
            self.screen.update()
        if index != self.active:
            self.active = index
            self.activeChanged.emit(index)
