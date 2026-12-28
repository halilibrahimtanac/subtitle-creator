from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

ACCENT = "#FF946A"
LIGHT = "#E8EAF0"
MUTED = "#999FAE"
INK = "#1B1411"

GLYPHS = {
    "link": '<path d="M10 13a5 5 0 0 0 7 .5l3-3a5 5 0 0 0-7-7L11 5.5M14 11a5 5 0 0 0-7-.5l-3 3a5 5 0 0 0 7 7l2-2"/>',
    "folder": '<path d="M3 18V6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v2H7L4 19h15l3-8"/>',
    "save": '<path d="M4 4h13l3 3v13H4zM8 4v6h8V4M8 20v-6h8v6"/>',
    "export": '<path d="M12 15V3m-5 5 5-5 5 5M4 14v5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-5"/>',
    "import": '<path d="M12 3v12m-5-5 5 5 5-5M4 14v5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-5"/>',
    "wave": '<path d="M3 10v4m4-8v12m5-15v18m5-14v10m4-7v4" stroke-width="2.25"/>',
    "file": '<rect x="2" y="5" width="20" height="14" rx="3"/><path d="m10 9 5 3-5 3z"/>',
    "type": '<path d="M3 7V4h13v3M9.5 4v16m-3 0h6m1-7v-2h8v2m-4-2v9m-2 0h4"/>',
    "caption": '<rect x="2" y="4" width="20" height="16" rx="3"/><path d="M6 12h2m3 0h7M6 16h7m3 0h2"/>',
    "plus": '<path d="M5 12h14M12 5v14"/>',
    "reset": '<path d="M4 10a8 8 0 1 1 1 7M4 5v5h5"/>',
    "play": '<path fill="currentColor" d="M6 4.5Q6 3 7.5 4l12 7q1.5 1 0 2l-12 7Q6 21 6 19.5Z"/>',
    "pause": '<path stroke-width="4" d="M8 5v14M16 5v14"/>',
    "sound": '<path d="M3 9h4l5-5v16l-5-5H3zM16 8a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14"/>',
    "mute": '<path d="M3 9h4l5-5v16l-5-5H3zM16 9l6 6m-6 0 6-6"/>',
    "bin": '<path d="M3 6h18M6 6l1 14h10l1-14M9 6V3h6v3M10 10v6m4-6v6"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "lock": '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 4v3"/>',
    "arrow": '<path d="M4 12h16m-6-6 6 6-6 6"/>',
    "bold": '<path stroke-width="3.2" d="M6 4h7a4 4 0 0 1 0 8H6m0 0h8a4 4 0 0 1 0 8H6V4"/>',
    "check": '<path stroke-width="2.6" d="M4 12l5 5L20 6"/>',
    "down": '<path d="m6 9 6 6 6-6"/>',
    "cross": '<path d="M6 6l12 12M6 18 18 6"/>',
    "step": '<path d="M6 5v14l10-7zM19 5v14"/>',
    "back": '<path d="M18 5v14L8 12zM5 5v14"/>',
    "edit": '<path d="m4 16 13-13 4 4-13 13-5 1zM14 6l4 4"/>',
    "palette": '<path d="M20 14a9 9 0 1 0-8 7c3 0 1-3 2-5 1-2 5 0 6-2z"/><path stroke-width="2.8" d="M7 11h.1M11 7h.1M16 10h.1"/>',
    "lines": '<path d="M3 6h18M3 12h12M3 18h16"/>',
    "cpu": '<rect x="5" y="5" width="14" height="14" rx="2"/><path d="M9 9h6v6H9ZM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3"/>',
}


def icon(name, color=LIGHT, size=20):
    if name == "logo":
        body = (
            '<rect width="24" height="24" rx="6" fill="#FF946A" stroke="none"/>'
            '<path d="M5 10v4m3.5-7v10M12 5v14m3.5-11v8M19 10v4" stroke="#1B1411" stroke-width="2.1"/>'
        )
    else:
        body = GLYPHS[name].replace("currentColor", color)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" stroke="{color}" '
        f'stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" fill="none">{body}</svg>'
    )
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


def glyph(name, color=LIGHT, size=20):
    widget = QLabel()
    widget.setPixmap(icon(name, color, size).pixmap(QSize(size, size), widget.devicePixelRatioF()))
    widget.setFixedSize(size, size)
    return widget


def button(text="", symbol=None, role="plain", tip="", height=36, color=None):
    widget = QPushButton(text)
    widget.setObjectName(role)
    widget.setFixedHeight(height)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if symbol:
        widget.setIcon(icon(symbol, color or (INK if role == "primary" else LIGHT)))
        widget.setIconSize(QSize(18, 18))
    if not text:
        widget.setFixedWidth(height)
    if tip:
        widget.setToolTip(tip)
        widget.setAccessibleName(tip)
    return widget


def label(text, role="muted"):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(role)
    return widget


def apply_theme(app: QApplication):
    app.setStyle("Fusion")
    arrow = Path(__file__).with_name("chevron.svg").as_posix()
    app.setStyleSheet(
        """
    QWidget { font-family: "Segoe UI", "DejaVu Sans"; font-size: 14px; color: #E8EAF0; }
    QMainWindow, QWidget#root, QDialog, QMessageBox { background: #101114; }
    QFrame#header { background: #16171B; border-bottom: 1px solid #292B32; }
    QFrame#panel { background: #1B1D22; border: 1px solid #2E3038; border-radius: 14px; }
    QFrame#rule { background: #30323A; border: none; }
    QFrame#tools { background: #21242B; border: 1px solid #353841; border-radius: 10px; }
    QLabel { background: transparent; }
    QLabel#brand { font-size: 22px; font-weight: 700; letter-spacing: -0.9px; }
    QLabel#title { font-size: 17px; font-weight: 600; }
    QLabel#muted { font-size: 13px; color: #A6ACBB; }
    QLabel#tiny { font-size: 12px; color: #9DA4B4; font-weight: 500; }
    QLabel#strong { font-size: 13px; font-weight: 600; }
    QLabel#count { font-weight: 600; background: #30323A; color: #CAD0DB;
                   border-radius: 9px; padding: 1px 8px 2px 8px; font-size: 12px; }
    QLabel#time { color: #D7DCE6; font: 13px "Consolas"; }
    QPushButton { background: #272A31; border: 1px solid #3A3D46; border-radius: 8px;
                  padding: 0 12px; font-weight: 600; font-size: 13px; }
    QPushButton:hover { background: #343841; border-color: #4C515F; }
    QPushButton:pressed { background: #404550; }
    QPushButton#primary { background: #FF946A; color: #1B1411; border: none; padding: 0 17px; font-size: 14px; }
    QPushButton#primary:hover { background: #FFAA89; }
    QPushButton#primary:pressed { background: #ED8056; }
    QPushButton#ghost { background: transparent; border: none; padding: 0 4px; color: #B2B8C6; }
    QPushButton#ghost:hover { background: #30333B; color: white; }
    QPushButton#square { padding: 0; }
    QPushButton:checked, QPushButton#square:checked { background: #55382E; border-color: #C77753; color: #FFAD89; }
    QPushButton:disabled, QPushButton#primary:disabled { color: #747A89; border: 1px solid #30333C; background: #272930; }
    QPushButton#ghost:disabled { background: transparent; border: 0; }
    QPushButton::menu-indicator { width: 0; height: 0; }
    QComboBox, QSpinBox, QLineEdit, QPlainTextEdit { border-radius: 7px; background: #131519;
        border: 1px solid #363A44; padding: 6px 9px; font-size: 13px; selection-background-color: #804830; }
    QComboBox:hover, QLineEdit:hover, QPlainTextEdit:hover { border-color: #565C69; }
    QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: #E58A63; }
    QLineEdit#clock { font: 13px "Consolas"; padding: 5px; }
    QComboBox::drop-down { border: none; width: 28px; }
    QComboBox::down-arrow { image: url("ARROWFILE"); width: 15px; height: 15px; }
    QSpinBox::up-button, QSpinBox::down-button { subcontrol-origin: border; width: 22px; border: none; }
    QSpinBox::up-button { subcontrol-position: top right; }
    QSpinBox::down-button { subcontrol-position: bottom right; }
    QSpinBox::up-arrow { image: url("UPFILE"); width: 13px; height: 13px; }
    QSpinBox::down-arrow { image: url("ARROWFILE"); width: 13px; height: 13px; }
    QComboBox QAbstractItemView, QMenu { background: #24272E; border: 1px solid #393C46; padding: 4px;
        selection-background-color: #50362E; selection-color: #FFD7C2; outline: none; }
    QMenu::item { padding: 8px 20px 8px 12px; border-radius: 4px; }
    QMenu::item:selected { background: #3D4049; }
    QListWidget { outline: none; border: none; background: transparent; }
    QScrollBar:vertical { width: 8px; background: transparent; }
    QScrollBar::handle:vertical { background: #444955; border-radius: 4px; min-height: 28px; }
    QScrollBar::sub-line:vertical, QScrollBar::add-line:vertical { height: 0px; }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
    QProgressBar { background: #363944; border: none; border-radius: 3px; }
    QProgressBar::chunk { background: #FF946A; border-radius: 3px; }
    QToolTip { background: #272A31; padding: 6px; color: #E8EAF0; border: 1px solid #454955; }
    """.replace("ARROWFILE", arrow).replace("UPFILE", Path(__file__).with_name("up.svg").as_posix())
    )
