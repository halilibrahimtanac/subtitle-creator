from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontDatabase, QIcon, QPainter
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .captions import Style
from .theme import ACCENT, INK, button, glyph, icon, label


class PositionGrid(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedSize(126, 101)
        self.setToolTip("Altyazının videodaki konumunu seçin")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Altyazı konumu")
        self.value = 2

    def mousePressEvent(self, event):
        x = int(3 * event.position().x() / self.width())
        y = int(3 * event.position().y() / self.height())
        self.value = (2 - y) * 3 + x + 1
        self.update()
        self.changed.emit()

    def keyPressEvent(self, event):
        key = event.key()
        delta = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Up: 3, Qt.Key.Key_Down: -3}
        if key in delta:
            self.value = min(9, max(1, self.value + delta[key]))
            self.update()
            self.changed.emit()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor("#131519"))
        p.setPen(QColor(ACCENT if self.hasFocus() else "#363A44"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        for n in range(9):
            col, row = n % 3, 2 - n // 3
            x, y = 21 + col * 42, 17 + row * 33.5
            active = n + 1 == self.value
            if active:
                p.setBrush(QColor("#53352B"))
                p.setPen(QColor("#C77753"))
                p.drawRoundedRect(QRectF(x - 16, y - 12, 32, 24), 5, 5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(ACCENT if active else "#636978"))
            p.drawRoundedRect(QRectF(x - 8, y - 2, 16, 4), 2, 2)
        p.end()


class StylePanel(QFrame):
    changed = Signal(object)

    def __init__(self):
        super().__init__()
        self.setObjectName("panel")
        self.setting = False
        col = QVBoxLayout(self)
        col.setContentsMargins(19, 14, 19, 18)
        col.setSpacing(9)
        head = QHBoxLayout()
        head.setSpacing(9)
        head.addWidget(glyph("type", ACCENT))
        head.addWidget(label("Altyazı stili", "title"))
        head.addStretch()
        reset = button(" Sıfırla", "reset", "ghost", height=27, color="#A6ACBB")
        reset.setIconSize(reset.iconSize() * 0.85)
        reset.clicked.connect(lambda: self.set_style(Style()))
        head.addWidget(reset)
        col.addLayout(head)
        row = QHBoxLayout()
        row.setSpacing(14)
        tools = QVBoxLayout()
        tools.setSpacing(12)
        fields = QHBoxLayout()
        fields.setSpacing(12)
        self.fonts = QComboBox()
        fonts = QFontDatabase.families(QFontDatabase.WritingSystem.Latin) or ["Arial"]
        first = [
            "Arial",
            "Segoe UI",
            "Calibri",
            "Georgia",
            "Verdana",
            "Impact",
            "Tahoma",
            "Trebuchet MS",
            "Times New Roman",
            "Consolas",
        ]
        self.fonts.addItems(
            [f for f in first if f in fonts]
            + [f for f in fonts if f not in first and "," not in f and not f.startswith("@")]
        )
        self.fonts.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.fonts.setMinimumContentsLength(9)
        self.fonts.setFixedHeight(35)
        self.fonts.currentIndexChanged.connect(self.emit_style)
        self.size_box = QSpinBox()
        self.size_box.setFixedSize(76, 35)
        self.size_box.setRange(16, 140)
        self.size_box.setSingleStep(2)
        self.size_box.setToolTip("Video boyutuna göre ölçeklenen yazı boyutu")
        self.size_box.valueChanged.connect(self.emit_style)
        self.bold = button(symbol="bold", role="square", tip="Kalın yazı", height=35)
        self.outline = button("Kontur", tip="Siyah dış çizgi", height=35)
        self.bold.setCheckable(True)
        self.outline.setCheckable(True)
        self.bold.toggled.connect(self.emit_style)
        self.outline.toggled.connect(self.emit_style)
        fields.addLayout(self.field("Yazı tipi", self.fonts), 1)
        fields.addLayout(self.field("Boyut", self.size_box))
        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        buttons.addWidget(self.bold)
        buttons.addWidget(self.outline)
        group = QVBoxLayout()
        group.setSpacing(5)
        group.addWidget(label("Biçim", "muted"))
        group.addLayout(buttons)
        fields.addLayout(group)
        tools.addLayout(fields)
        tools.addStretch()
        palette = QHBoxLayout()
        palette.setSpacing(8)
        palette.addWidget(label("Renk"))
        palette.addSpacing(3)
        self.swatches = {}
        for shade in ("#FFFFFF", "#FFE36E", "#FF946A", "#FF87B0", "#8EEAC1", "#84CAFF", "#B7A2FF", "#141418"):
            dot = button(role="square", tip=shade, height=25)
            dot.clicked.connect(lambda checked, hex_color=shade: self.pick(hex_color))
            palette.addWidget(dot)
            self.swatches[shade] = dot
        palette.addSpacing(2)
        self.custom = button(symbol="palette", role="square", height=31, tip="Özel renk seç")
        self.custom.clicked.connect(self.choose_color)
        palette.addWidget(self.custom)
        palette.addStretch()
        tools.addLayout(palette)
        row.addLayout(tools, 1)
        self.grid = PositionGrid()
        self.grid.changed.connect(self.emit_style)
        row.addLayout(self.field("Konum", self.grid))
        col.addLayout(row)
        self.set_style(Style())

    @staticmethod
    def field(text, widget):
        layout = QVBoxLayout()
        layout.setSpacing(5)
        layout.addWidget(label(text))
        layout.addWidget(widget)
        return layout

    def choose_color(self):
        color = QColorDialog.getColor(QColor(self.color), self, "Altyazı rengi")
        if color.isValid():
            self.pick(color.name().upper())

    def pick(self, color):
        self.color = color
        for shade, dot in self.swatches.items():
            active = shade == color
            edge = "#FFFFFF" if active else "#626878" if shade == "#141418" else shade
            dot.setStyleSheet(
                f"QPushButton#square {{background:{shade};border:1px solid {edge};border-radius:12px;}}"
                "QPushButton#square:hover {border:2px solid #FFFFFF;}"
            )
            dot.setIcon(
                icon("check", INK if QColor(shade).lightness() > 80 else "#FFF") if active else QIcon()
            )
        self.custom.setIcon(icon("palette", color if color not in self.swatches else "#DEE0E7"))
        self.custom.setToolTip(f"Özel renk seç  ·  {color}")
        self.emit_style()

    def set_style(self, style):
        self.setting = True
        self.fonts.setCurrentText(style.font)
        self.size_box.setValue(style.size)
        self.bold.setChecked(style.bold)
        self.outline.setChecked(style.outline)
        self.grid.value = style.position
        self.grid.update()
        self.pick(style.color)
        self.setting = False
        self.emit_style()

    def value(self):
        return Style(
            self.fonts.currentText(),
            self.size_box.value(),
            self.color,
            self.grid.value,
            self.bold.isChecked(),
            self.outline.isChecked(),
        )

    def emit_style(self):
        if not self.setting:
            self.changed.emit(self.value())
