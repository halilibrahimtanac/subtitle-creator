from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .ai_api import load_settings
from .api_dialog import ApiDialog, TranslationDialog
from .captions import (
    MODEL,
    Cue,
    Style,
    check_cues,
    project,
    read_subtitles,
    srt,
    subtitle_folder,
    unused_pair,
    write_text,
)
from .editor import Editor
from .media import Job, export_video, probe, recognize
from .player import Player
from .recognize import installed
from .render import Canvas, ass_script
from .style_panel import StylePanel
from .theme import MUTED, button, glyph, icon, label
from .translation import LANGUAGES, translate

VIDEOS = "Video (*.mp4 *.mkv *.mov *.avi *.webm *.m4v *.mts *.m2ts *.mpeg *.mpg *.wmv *.flv *.ts)"


@dataclass
class SubtitleTrack:
    cues: list[Cue]
    language: str | None
    style: Style
    pair: tuple[Path, Path] | None = None
    dirty: bool = False


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.video = self.job = None
        self.closing = False
        self.setWindowIcon(icon("logo", size=64))
        self.resize(1250, 845)
        self.setAcceptDrops(True)
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.header())
        body = QHBoxLayout()
        body.setContentsMargins(21, 19, 21, 0)
        body.setSpacing(17)
        left = QVBoxLayout()
        left.setSpacing(15)
        self.player, self.style_panel, self.editor = Player(), StylePanel(), Editor()
        left.addWidget(self.player, 1)
        left.addWidget(self.style_panel)
        self.editor.setMinimumWidth(366)
        body.addLayout(left, 62)
        body.addWidget(self.editor, 38)
        layout.addLayout(body, 1)
        layout.addWidget(self.footer())
        self.player.screen.style = self.style_panel.value()
        self.player.openRequested.connect(self.open_video)
        self.player.activeChanged.connect(self.editor.set_active)
        self.player.playbackError.connect(lambda msg: self.notice("Önizleme açılamadı. " + msg))
        self.style_panel.changed.connect(self.change_style)
        self.editor.changed.connect(self.modified)
        self.editor.pause.connect(self.player.media.pause)
        self.editor.seek.connect(self.player.seek)
        self.editor.notice.connect(self.notice)
        self.editor.addRequested.connect(self.add_cue)
        self.editor.transcribe.connect(self.start_transcription)
        self.editor.importRequested.connect(self.import_captions)
        self.editor.translate.clicked.connect(self.start_translation)
        self.editor.tracks.currentIndexChanged.connect(self.switch_track)
        self.reset_tracks([], None)
        QShortcut(QKeySequence.StandardKey.Open, self, self.open_video)
        QShortcut(QKeySequence.StandardKey.Save, self, self.save_pair)
        QShortcut(QKeySequence("Ctrl+E"), self, lambda: self.export("mp4"))
        self.update_actions()
        self.notice("Video açarak başlayın.")

    def header(self):
        bar = QFrame()
        bar.setObjectName("header")
        row = QHBoxLayout(bar)
        row.setContentsMargins(24, 15, 24, 15)
        row.setSpacing(10)
        row.addWidget(glyph("logo", size=34))
        row.addWidget(label("Replik", "brand"))
        row.addSpacing(9)
        separator = QFrame()
        separator.setObjectName("rule")
        separator.setFixedSize(1, 23)
        row.addWidget(separator)
        row.addSpacing(9)
        self.filename = label("Yeni proje")
        self.filename.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.filename, 1)
        self.api_btn = button("  Çeviri API’si", "link", "ghost", "Yapay zekâ bağlantısını ayarla")
        self.api_btn.clicked.connect(self.open_api_settings)
        row.addWidget(self.api_btn)
        row.addSpacing(10)
        self.open_btn = button("  Video aç", "folder", "ghost", "Video aç (Ctrl+O)")
        self.open_btn.clicked.connect(self.open_video)
        self.save_btn = button("  Kaydet", "save", tip="SRT ve JSON'u proje klasörüne kaydet (Ctrl+S)")
        self.save_btn.clicked.connect(self.save_pair)
        self.export_btn = button("  Dışa aktar", "export", "primary", "Dışa aktarma seçenekleri")
        menu = QMenu(self.export_btn)
        for name, ext in (
            ("Altyazılı video  ·  MP4", "mp4"),
            ("Altyazı  ·  SRT", "srt"),
            ("Proje  ·  JSON", "json"),
        ):
            action = menu.addAction(name)
            action.triggered.connect(lambda checked, suffix=ext: self.export(suffix))
        self.export_btn.setMenu(menu)
        row.addWidget(self.open_btn)
        row.addSpacing(4)
        row.addWidget(self.save_btn)
        row.addWidget(self.export_btn)
        return bar

    def open_api_settings(self):
        self.player.media.pause()
        ApiDialog(self).open()

    def footer(self):
        bar = QWidget()
        row = QHBoxLayout(bar)
        row.setSpacing(8)
        row.setContentsMargins(24, 7, 24, 8)
        self.status = label("", "tiny")
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.status.setMinimumHeight(26)
        row.addWidget(glyph("lock", "#83DAB8", 15))
        row.addWidget(self.status, 1)
        self.folder_btn = button(" Klasörü aç", "folder", "ghost", height=26)
        self.folder_btn.clicked.connect(self.open_subtitle_folder)
        row.addWidget(self.folder_btn)
        self.progress = QProgressBar()
        self.progress.setFixedSize(160, 6)
        self.progress.setTextVisible(False)
        self.stop_btn = button("İptal", role="ghost", height=26)
        self.stop_btn.clicked.connect(self.cancel)
        self.progress.hide()
        self.stop_btn.hide()
        row.addWidget(self.progress)
        row.addWidget(self.stop_btn)
        row.addSpacing(7)
        row.addWidget(glyph("cpu", MUTED, 16))
        row.addWidget(label(f"Faster-Whisper  ·  {MODEL}", "tiny"))
        return bar

    def notice(self, message):
        self.status.setToolTip(message)
        self.status.setText(message)

    @property
    def pair(self):
        return self.track.pair

    @property
    def dirty(self):
        return self.track.dirty

    @dirty.setter
    def dirty(self, value):
        self.track.dirty = value

    def has_unsaved_changes(self):
        return any(track.dirty for track in self.tracks)

    def reset_tracks(self, cues, language):
        self.track = SubtitleTrack(cues, language, self.style_panel.value())
        self.tracks = [self.track]
        with QSignalBlocker(self.editor.tracks):
            self.editor.tracks.clear()
            self.editor.tracks.addItem("Orijinal")
        self.editor.tracks.hide()
        self.editor.reset(cues, self.video)

    def switch_track(self, index):
        self.player.media.pause()
        self.track = self.tracks[index]
        with QSignalBlocker(self.style_panel):
            self.style_panel.set_style(self.track.style)
        self.player.screen.style = self.track.style
        self.player.screen.update()
        self.editor.reset(self.track.cues, self.video)
        self.player.timeline.cues = self.track.cues
        self.player.refresh(self.player.timeline.time)
        self.editor.set_active(self.player.active)
        self.update_actions()
        self.notice("Seçili altyazı önizleme, düzenleme ve dışa aktarma için kullanılır.")

    def update_actions(self):
        editable = not self.job
        ready = bool(editable and self.editor.cues)
        self.api_btn.setEnabled(editable)
        self.editor.translate.setEnabled(ready)
        self.open_btn.setEnabled(editable)
        self.save_btn.setEnabled(ready)
        self.export_btn.setEnabled(ready)
        self.folder_btn.setVisible(bool(editable and self.pair))
        if self.pair:
            self.folder_btn.setToolTip(str(self.pair[0].parent))
        index = self.editor.tracks.currentIndex()
        title = f"{LANGUAGES[self.track.language]} · Çeviri {index}" if index else "Orijinal"
        self.editor.tracks.setItemText(index, ("•  " if self.dirty else "") + title)
        self.editor.setEnabled(editable)
        self.style_panel.setEnabled(editable)
        self.progress.setVisible(not editable)
        self.stop_btn.setVisible(not editable)
        self.stop_btn.setEnabled(True)
        title = self.video.path.name if self.video else "Yeni proje"
        display = ("•  " if self.has_unsaved_changes() else "") + title
        self.setWindowTitle(display + "  ·  Replik")
        self.filename.setText(display)
        self.filename.setToolTip(str(self.video.path) if self.video else "")

    def report(self, message, percent):
        if self.job is None or self.job.stopped.is_set():
            return
        self.progress.setRange(0, 0 if percent < 0 else 100)
        if percent >= 0:
            self.progress.setValue(percent)
            message += f"  %{percent}"
        self.notice(message)

    def run(self, task, callback, *args):
        if self.job:
            return
        self.player.media.pause()
        self.job = Job(task, *args)
        self.job.progress.connect(self.report)
        self.job.result.connect(callback)
        self.job.error.connect(self.error)
        self.job.finished.connect(self.finish)
        self.update_actions()
        self.report("Hazırlanıyor…", -1)
        self.job.start()

    def finish(self):
        self.job.deleteLater()
        self.job = None
        self.update_actions()
        if self.closing:
            self.closing = False
            QTimer.singleShot(0, self.close)

    def cancel(self):
        if self.job:
            self.job.cancel()
            self.stop_btn.setEnabled(False)
            self.notice("İşlem iptal edildi.")

    def error(self, message):
        self.notice("İşlem tamamlanamadı.")
        QMessageBox.warning(self, "Replik", message)

    def confirm(self, message, accept="Devam et"):
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Replik")
        dialog.setText(message)
        dialog.setIcon(QMessageBox.Icon.Question)
        yes = dialog.addButton(accept, QMessageBox.ButtonRole.AcceptRole)
        no = dialog.addButton("Vazgeç", QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(no)
        dialog.exec()
        return dialog.clickedButton() is yes

    def can_leave(self):
        return not self.has_unsaved_changes() or self.confirm(
            "Tüm altyazı sürümlerindeki kaydedilmemiş değişiklikler kaybolacak. Devam edilsin mi?",
            "Kaydetmeden devam et",
        )

    def open_video(self):
        if self.job:
            return
        chosen, _ = QFileDialog.getOpenFileName(self, "Video aç", "", VIDEOS + ";;Tüm dosyalar (*)")
        if chosen:
            self.load(Path(chosen))

    def load(self, path: Path):
        if not self.job and self.can_leave():
            self.run(probe, self.video_ready, path.resolve())

    def video_ready(self, video):
        self.video = video
        self.reset_tracks([], None)
        self.player.load(video)
        info = f"{video.width} × {video.height}"
        if not video.audio:
            info += "  ·  Ses kanalı bulunamadı."
        elif not installed():
            info += "  ·  İlk kullanımda model indirilecek (1,6 GB)."
        else:
            info += "  ·  Model hazır. Konuşma tanıma bu bilgisayarda çalışır."
        self.notice(info)

    def start_transcription(self):
        if self.job or not self.video:
            return
        if (self.editor.cues or len(self.tracks) > 1) and not self.confirm(
            "Yeni metin hazır olduğunda açık altyazı sürümleri kapanacak. "
            "Kaydedilmemiş değişiklikler kaybolacak.",
            "Yeniden oluştur",
        ):
            return
        self.run(
            recognize,
            self.recognized,
            self.video,
            self.editor.devices.currentData(),
            self.editor.languages.currentData(),
        )

    def recognized(self, result):
        cues, language, device = result
        self.set_cues(cues, language)
        self.dirty = True
        self.save_pair(automatic=True, prefix=f"{device} · {language.upper()} · {len(cues)} satır")

    def set_cues(self, cues, language=None):
        self.reset_tracks(cues, language)
        self.player.timeline.cues = cues
        self.player.seek(cues[0].start)
        self.editor.set_active(self.player.active)
        self.update_actions()

    def start_translation(self):
        if self.job or not self.video or not self.editor.cues:
            return
        self.player.media.pause()
        try:
            self.validate()
            settings = load_settings()
        except (ValueError, RuntimeError) as exc:
            self.error(str(exc))
            return
        if not settings:
            self.notice("API ayarlarını kaydettikten sonra Altyazıyı çevir düğmesine tekrar basın.")
            self.open_api_settings()
            return
        dialog = TranslationDialog(settings, self.track.language, len(self.editor.cues), self)
        if dialog.exec():
            self.run(translate, self.translated, settings, dialog.target.currentData(), self.editor.cues)
        dialog.deleteLater()

    def translated(self, result):
        if self.job and self.job.stopped.is_set():
            return
        cues, target = result
        track = SubtitleTrack(cues, target, self.style_panel.value(), dirty=True)
        self.tracks.append(track)
        picker = self.editor.tracks
        picker.addItem("")
        picker.show()
        picker.setCurrentIndex(len(self.tracks) - 1)
        self.save_pair(automatic=True, prefix=f"{LANGUAGES[target]} · {len(cues)} satır çevrildi")

    def open_subtitle_folder(self):
        if self.pair:
            folder = self.pair[0].parent
            if not folder.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
                self.error(f"Altyazı klasörü açılamadı.\n{folder}")

    def import_captions(self):
        folder = subtitle_folder(self.video.path)
        if not folder.is_dir():
            folder = self.video.path.parent
        path, _ = QFileDialog.getOpenFileName(
            self, "Altyazı aç", str(folder), "Altyazı veya proje (*.srt *.json)"
        )
        if not path or not self.can_leave():
            return
        try:
            cues, style, language = read_subtitles(Path(path), self.video.duration)
            self.player.media.pause()
            if style:
                self.style_panel.set_style(style)
            self.set_cues(cues, language)
            self.notice(f"{len(cues)} altyazı içe aktarıldı. Kaydet ile yeni SRT ve JSON oluşturabilirsiniz.")
        except (ValueError, KeyError, AttributeError, OSError, TypeError, OverflowError) as exc:
            self.error(f"Altyazı okunamadı.\n{exc}")

    def add_cue(self):
        self.player.media.pause()
        self.editor.insert(self.player.timeline.time, self.video)

    def modified(self):
        self.track.cues = self.editor.cues
        self.player.timeline.cues = self.editor.cues
        self.player.refresh()
        self.dirty = True
        self.update_actions()
        self.notice("Değişiklikleri SRT ve JSON dosyalarına kaydetmek için Ctrl+S kullanın.")

    def change_style(self, style):
        self.track.style = style
        self.player.screen.style = style
        self.player.screen.update()
        if self.editor.cues:
            self.modified()

    def contents(self, suffix):
        if suffix == "srt":
            return srt(self.editor.cues)
        return project(self.video.path, self.track.language, self.editor.cues, self.style_panel.value())

    def validate(self):
        self.editor.change_times()
        check_cues(self.editor.cues, self.video.duration)

    def save_pair(self, checked=False, *, automatic=False, prefix=""):
        if (self.job and not automatic) or not self.video or not self.editor.cues:
            return
        try:
            self.validate()
            language = self.track.language if self.track is not self.tracks[0] else ""
            srt_path, json_path = self.pair or unused_pair(self.video.path, language)
            folder = srt_path.parent
            folder.mkdir(parents=True, exist_ok=True)
            write_text(srt_path, self.contents("srt"))
            write_text(json_path, self.contents("json"))
            self.track.pair = srt_path, json_path
            self.dirty = False
            self.update_actions()
            self.notice(
                (prefix + "  ·  " if prefix else "")
                + f"SRT ve JSON kaydedildi  ·  {folder.parent.name}/{folder.name}/"
            )
            self.status.setToolTip(f"{srt_path}\n{json_path}")
        except ValueError as exc:
            self.error(str(exc))
        except OSError as exc:
            self.error(
                f"Altyazılar proje klasörüne kaydedilemedi. Dışa aktar ile başka bir konum seçin.\n{exc}"
            )

    def export(self, suffix):
        if self.job or not self.video or not self.editor.cues:
            return
        try:
            self.validate()
            self.player.media.pause()
            source = self.video.path
            language = f"_{self.track.language}" if self.track is not self.tracks[0] else ""
            dest = source.with_name(f"{source.stem}_altyazili{language}.{suffix}")
            name, _ = QFileDialog.getSaveFileName(
                self, "Dışa aktar", str(dest), f"{suffix.upper()} (*.{suffix})"
            )
            if not name:
                return
            target = Path(name)
            if target.suffix.lower() != "." + suffix:
                target = Path(name + "." + suffix)
                if target.exists() and not self.confirm(f"{target.name} üzerine yazılsın mı?", "Üzerine yaz"):
                    return
            if source.resolve() == target.resolve() or (target.exists() and target.samefile(source)):
                raise ValueError("Kaynak videonun üzerine yazılamaz.")
            if suffix == "mp4":
                canvas = Canvas.for_video(self.video.width, self.video.height)
                script = ass_script(self.editor.cues, self.style_panel.value(), canvas)
                self.run(
                    export_video, self.exported, self.video, script, target, self.editor.devices.currentData()
                )
            else:
                write_text(target, self.contents(suffix))
                self.exported(target)
        except (ValueError, OSError) as exc:
            self.error(str(exc))

    def exported(self, target):
        self.notice(f"Dışa aktarıldı  ·  {target}")

    def dragEnterEvent(self, event):
        if not self.job and event.mimeData().hasUrls() and event.mimeData().urls()[0].isLocalFile():
            event.acceptProposedAction()
            self.player.screen.dragging = True
            self.player.screen.update()

    def dragLeaveEvent(self, event):
        self.player.screen.dragging = False
        self.player.screen.update()

    def dropEvent(self, event):
        self.dragLeaveEvent(event)
        path = Path(event.mimeData().urls()[0].toLocalFile())
        if path.is_file():
            self.load(path)
            event.acceptProposedAction()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Space and not isinstance(
            QApplication.focusWidget(), (QLineEdit, QPlainTextEdit)
        ):
            self.player.toggle()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        if self.job:
            event.ignore()
            if self.confirm("Çalışan işlem iptal edilsin mi?", "İşlemi durdur"):
                self.closing = True
                self.cancel()
                if not self.job:
                    QTimer.singleShot(0, self.close)
        elif self.can_leave():
            self.player.media.stop()
            event.accept()
        else:
            event.ignore()
