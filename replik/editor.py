from __future__ import annotations

from bisect import bisect_right

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from .captions import Cue, milliseconds, timestamp
from .theme import ACCENT, LIGHT, MUTED, button, glyph, icon, label
from .translation import LANGUAGES


def rule():
    widget = QFrame()
    widget.setObjectName("rule")
    widget.setFixedHeight(1)
    return widget


class CueDelegate(QStyledItemDelegate):
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel

    def sizeHint(self, option, index):
        return QSize(200, 76)

    def paint(self, painter, option, index):
        row = index.row()
        cue = self.panel.cues[row]
        selected = option.state & QStyle.StateFlag.State_Selected
        hover = option.state & QStyle.StateFlag.State_MouseOver
        active = self.panel.active == row
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = option.rect.adjusted(0, 2, -4, -3)
        if selected or hover or active:
            painter.setPen(QColor("#985B43") if selected else Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#382923" if selected else "#282B32"))
            painter.drawRoundedRect(box, 8, 8)
        else:
            painter.setPen(QColor("#2B2E35"))
            painter.drawLine(box.bottomLeft(), box.bottomRight())
        x, y = box.x() + 13, box.y() + 10
        mono = QFont("Consolas")
        mono.setPixelSize(13)
        painter.setFont(mono)
        if active:
            icon("wave", ACCENT, 16).paint(painter, QRect(x, y, 16, 16))
        else:
            painter.setPen(QColor("#8C92A1"))
            painter.drawText(x, y + 13, f"{row + 1:02}")
        x += 37
        painter.setPen(QColor(ACCENT if selected or active else MUTED))
        painter.drawText(x, y + 13, f"{timestamp(cue.start)}  →  {timestamp(cue.end)}")
        if hover or selected:
            icon("edit", ACCENT if selected else MUTED, 15).paint(painter, QRect(box.right() - 29, y, 15, 15))
        painter.setFont(option.font)
        painter.setPen(QColor(LIGHT))
        text = " ".join(cue.text.split()) or "Metin girin…"
        painter.drawText(
            x,
            y + 42,
            painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, box.right() - x - 12),
        )
        painter.restore()


class Editor(QFrame):
    transcribe = Signal()
    importRequested = Signal()
    addRequested = Signal()
    seek = Signal(int)
    changed = Signal()
    notice = Signal(str)
    pause = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("panel")
        self.duration = 0
        self.cues = []
        self.active = -1
        col = QVBoxLayout(self)
        col.setContentsMargins(18, 15, 18, 18)
        col.setSpacing(12)
        heading = QHBoxLayout()
        heading.setSpacing(8)
        heading.addWidget(glyph("caption", ACCENT))
        heading.addWidget(label("Altyazılar", "title"))
        self.count = label("0", "count")
        heading.addWidget(self.count)
        heading.addStretch()
        self.import_button = button(symbol="import", role="ghost", tip="SRT veya JSON aç", height=31)
        self.add = button(symbol="plus", role="square", tip="Oynatma konumuna altyazı ekle", height=31)
        self.import_button.clicked.connect(self.importRequested)
        self.add.clicked.connect(self.addRequested)
        heading.addWidget(self.import_button)
        heading.addWidget(self.add)
        col.addLayout(heading)
        col.addWidget(rule())
        settings = QHBoxLayout()
        settings.setSpacing(10)
        self.languages = QComboBox()
        self.languages.addItem("Otomatik", "")
        for code, name in LANGUAGES.items():
            self.languages.addItem(name, code)
        self.devices = QComboBox()
        self.devices.addItem("Otomatik", "auto")
        self.devices.addItem("GPU · CUDA", "cuda")
        self.devices.addItem("CPU", "cpu")
        self.devices.setToolTip(
            "GPU ile konuşma tanıma (CUDA) ve MP4 kodlama (NVENC).\nOtomatik modda gerekirse CPU kullanılır."
        )
        for text, combo in (("Konuşma dili", self.languages), ("Donanım", self.devices)):
            box = QVBoxLayout()
            box.setSpacing(5)
            box.addWidget(label(text))
            combo.setFixedHeight(36)
            box.addWidget(combo)
            settings.addLayout(box, 1)
        col.addLayout(settings)
        self.generate = button("  Altyazı oluştur", "wave", "primary", height=42)
        self.generate.clicked.connect(self.transcribe)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(self.generate, 1)
        self.translate = button("Altyazıyı çevir", height=42)
        actions.addWidget(self.translate, 1)
        col.addLayout(actions)
        self.tracks = QComboBox()
        self.tracks.setAccessibleName("Etkin altyazı")
        self.tracks.setToolTip("Önizleme, düzenleme ve dışa aktarma için altyazı seçin")
        self.tracks.hide()
        col.addWidget(self.tracks)
        col.addWidget(rule())

        self.empty = QWidget()
        empty = QVBoxLayout(self.empty)
        empty.setSpacing(10)
        center = Qt.AlignmentFlag.AlignCenter
        empty.addStretch()
        empty.addWidget(glyph("caption", "#6E7482", 45), alignment=center)
        empty.addWidget(label("Henüz altyazı yok", "title"), alignment=center)
        self.hint = label("")
        self.hint.setAlignment(center)
        empty.addWidget(self.hint)
        empty.addStretch()
        col.addWidget(self.empty, 1)
        self.rows = QListWidget()
        self.rows.setItemDelegate(CueDelegate(self))
        self.rows.setUniformItemSizes(True)
        self.rows.setMinimumHeight(84)
        self.rows.setMouseTracking(True)
        self.rows.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rows.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rows.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.rows.currentRowChanged.connect(self.show_editor)
        self.rows.itemClicked.connect(self.jump_to)
        self.rows.itemDoubleClicked.connect(self.edit_text)
        col.addWidget(self.rows, 1)

        self.details = QWidget()
        bottom = QVBoxLayout(self.details)
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(9)
        bottom.addWidget(rule())
        times = QHBoxLayout()
        times.setSpacing(6)
        self.start, self.end = QLineEdit(), QLineEdit()
        for field, name in ((self.start, "Başlangıç"), (self.end, "Bitiş")):
            field.setObjectName("clock")
            field.setMinimumWidth(105)
            field.setMaximumWidth(140)
            field.setFixedHeight(32)
            field.setAlignment(center)
            field.setToolTip(name + " (saat:dakika:saniye.milisaniye)")
            field.setAccessibleName(name)
            field.editingFinished.connect(self.change_times)
        times.addWidget(self.start)
        times.addWidget(glyph("arrow", MUTED, 16))
        times.addWidget(self.end)
        times.addStretch()
        remove = button(symbol="bin", role="ghost", tip="Seçili satırı sil", height=32)
        remove.clicked.connect(self.remove)
        times.addWidget(remove)
        bottom.addLayout(times)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("Altyazı metnini yazın…")
        self.text.setTabChangesFocus(True)
        self.text.setFixedHeight(83)
        self.text.textChanged.connect(self.change_text)
        bottom.addWidget(self.text)
        col.addWidget(self.details)
        self.reset([], None)

    def reset(self, cues, video, select=0):
        self.cues = cues
        self.duration = video.duration if video else 0
        self.rows.blockSignals(True)
        self.rows.clear()
        for n in range(len(cues)):
            self.rows.addItem(QListWidgetItem(str(n)))
        self.rows.blockSignals(False)
        self.import_button.setEnabled(bool(video))
        self.add.setEnabled(bool(video))
        self.generate.setEnabled(bool(video and video.audio))
        self.generate.setText("  Yeniden oluştur" if cues else "  Altyazı oluştur")
        self.generate.setIcon(icon("wave", "#1B1411" if video and video.audio else "#858A99"))
        self.empty.setVisible(not cues)
        self.rows.setVisible(bool(cues))
        self.details.setVisible(bool(cues))
        self.count.setText(str(len(cues)))
        if video and not video.audio:
            self.hint.setText("Ses kanalı yok. + ile satır ekleyin\nveya SRT / JSON içe aktarın.")
        elif video:
            self.hint.setText("Altyazı oluştur’a tıklayın veya\n+ ile ilk satırınızı ekleyin.")
        else:
            self.hint.setText("Bir video açtığınızda konuşmaları\nburada metne dönüştürebilirsiniz.")
        if cues:
            self.rows.setCurrentRow(min(select, len(cues) - 1))

    def jump_to(self, item):
        self.pause.emit()
        self.seek.emit(self.cues[self.rows.row(item)].start)

    def edit_text(self):
        self.text.setFocus()
        self.text.selectAll()

    def set_active(self, index):
        self.active = index
        self.rows.viewport().update()
        if 0 <= index < len(self.cues) and not any(w.hasFocus() for w in (self.start, self.end, self.text)):
            self.rows.setCurrentRow(index)

    def show_editor(self, row):
        if not 0 <= row < len(self.cues):
            return
        cue = self.cues[row]
        self.start.setText(timestamp(cue.start))
        self.end.setText(timestamp(cue.end))
        self.text.blockSignals(True)
        self.text.setPlainText(cue.text)
        self.text.blockSignals(False)

    def change_text(self):
        row = self.rows.currentRow()
        if row >= 0:
            self.cues[row].text = self.text.toPlainText()
            self.rows.viewport().update()
            self.changed.emit()

    def change_times(self):
        row = self.rows.currentRow()
        if row < 0:
            return
        cue = self.cues[row]
        try:
            start, end = milliseconds(self.start.text()), milliseconds(self.end.text())
            lower = self.cues[row - 1].end if row else 0
            upper = self.cues[row + 1].start if row + 1 < len(self.cues) else self.duration
            if not lower <= start < end <= upper:
                raise ValueError(f"Zaman aralığı {timestamp(lower)} ile {timestamp(upper)} arasında olmalı.")
            if (start, end) != (cue.start, cue.end):
                cue.start, cue.end = start, end
                self.rows.viewport().update()
                self.changed.emit()
                self.seek.emit(start)
        except ValueError as exc:
            self.notice.emit(str(exc))
        self.start.setText(timestamp(cue.start))
        self.end.setText(timestamp(cue.end))

    def insert(self, time, video):
        row = bisect_right(self.cues, time, key=lambda c: c.start)
        if row:
            time = max(time, self.cues[row - 1].end)
        stop = min(time + 2500, self.cues[row].start if row < len(self.cues) else self.duration)
        if stop - time < 10:
            self.notice.emit("Bu konumda yeterli boşluk yok. Zaman çizgisinde bir boşluk seçin.")
            return
        self.cues.insert(row, Cue(time, stop, "Yeni altyazı"))
        self.reset(self.cues, video, row)
        self.changed.emit()
        self.seek.emit(time)
        self.edit_text()

    def remove(self):
        row = self.rows.currentRow()
        if row >= 0:
            self.cues.pop(row)
            self.rows.takeItem(row)
            self.count.setText(str(len(self.cues)))
            if self.cues:
                self.rows.setCurrentRow(min(row, len(self.cues) - 1))
                self.show_editor(self.rows.currentRow())
                self.seek.emit(self.cues[self.rows.currentRow()].start)
            else:
                self.empty.show()
                self.rows.hide()
                self.details.hide()
                self.generate.setText("  Altyazı oluştur")
            self.changed.emit()
