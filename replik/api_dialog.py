from PySide6.QtCore import Qt
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)

from .ai_api import ApiSettings, load_settings, model_names, save_settings
from .theme import ACCENT, button, label
from .translation import LANGUAGES


class TranslationDialog(QDialog):
    def __init__(self, settings, source, count, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Altyazıyı çevir · Replik")
        self.setFixedWidth(460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(12)
        layout.addWidget(label("Altyazıyı çevir", "title"))
        info = label(f"{settings.base_url}\nModel · {settings.model}")
        info.setWordWrap(True)
        layout.addWidget(info)
        self.target = QComboBox()
        for code, name in LANGUAGES.items():
            self.target.addItem(name, code)
        self.target.setCurrentIndex(self.target.findData("en" if source == "tr" else "tr"))
        caption = label("Hedef dil", "strong")
        caption.setBuddy(self.target)
        layout.addWidget(caption)
        layout.addWidget(self.target)
        notice = label(
            f"{count} satırın metni çeviri için bu hizmete gönderilecek. Video ve ses "
            "bilgisayarınızda kalır. Hizmet kullanım ücreti alabilir.\n\n"
            "Çeviri aynı zaman kodlarıyla ayrı SRT ve JSON dosyalarına kaydedilir."
        )
        notice.setWordWrap(True)
        layout.addWidget(notice)
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = button("Vazgeç", role="ghost")
        cancel.clicked.connect(self.reject)
        cancel.setAutoDefault(False)
        actions.addWidget(cancel)
        self.start = button("Çeviriyi başlat", role="primary")
        self.start.clicked.connect(self.accept)
        self.start.setAutoDefault(False)
        actions.addWidget(self.start)
        layout.addLayout(actions)


class ApiDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Çeviri API’si · Replik")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(490)
        self.network = QNetworkAccessManager(self)
        self.network.finished.connect(self.test_finished)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(8)
        layout.addWidget(label("Çeviri API’si", "title"))
        intro = label(
            "OpenAI uyumlu bir sohbet modeli seçin. Test yalnızca model listesini ister. "
            "Altyazı metni çeviriyi başlattığınızda gönderilir."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.address = QLineEdit()
        self.address.setPlaceholderText("https://api.example.com/v1")
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("API anahtarınızı yapıştırın")
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.model.lineEdit().setPlaceholderText("Model kimliği girin veya testten sonra seçin")
        for title, widget in (
            ("API temel adresi", self.address),
            ("API anahtarı", self.key),
            ("Model", self.model),
        ):
            layout.addSpacing(6)
            caption = label(title, "strong")
            caption.setBuddy(widget)
            layout.addWidget(caption)
            layout.addWidget(widget)
        layout.addWidget(label("Ayarlar Windows Kimlik Bilgisi Yöneticisi’nde saklanır.", "tiny"))
        self.status = label("")
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(40)
        layout.addWidget(self.status)

        actions = QHBoxLayout()
        self.remove_btn = button("Kaydı sil", role="ghost")
        self.remove_btn.clicked.connect(self.remove)
        actions.addWidget(self.remove_btn)
        actions.addStretch()
        self.test_btn = button("Bağlantıyı test et")
        self.test_btn.clicked.connect(self.test_connection)
        cancel = button("Vazgeç", role="ghost")
        cancel.clicked.connect(self.reject)
        self.save_btn = button("Kaydet", role="primary")
        self.save_btn.clicked.connect(self.save)
        for btn in (self.remove_btn, self.test_btn, cancel, self.save_btn):
            btn.setAutoDefault(False)
        actions.addWidget(self.test_btn)
        actions.addWidget(cancel)
        actions.addWidget(self.save_btn)
        layout.addLayout(actions)

        saved = None
        try:
            saved = load_settings()
        except RuntimeError as exc:
            self.message(str(exc))
        self.remove_btn.setVisible(saved is not None)
        if saved:
            self.address.setText(saved.base_url)
            self.key.setText(saved.api_key)
            self.model.setEditText(saved.model)
        self.saved_key = bool(saved and saved.api_key)
        self.address.textChanged.connect(self.address_changed)
        self.key.textChanged.connect(self.key_changed)
        self.model.editTextChanged.connect(self.status.clear)

    def message(self, text, color=ACCENT):
        self.status.setStyleSheet(f"color: {color}")
        self.status.setText(text)

    def address_changed(self):
        # Never reuse a stored credential with a newly entered server.
        if self.saved_key:
            self.key.clear()
        self.key_changed()

    def key_changed(self):
        self.saved_key = False
        current = self.model.currentText()
        self.model.clear()
        self.model.setEditText(current)
        self.status.clear()

    def settings(self):
        return ApiSettings(
            self.address.text().strip().rstrip("/"),
            self.model.currentText().strip(),
            self.key.text().strip(),
        )

    def busy(self, active):
        for widget in (
            self.address,
            self.key,
            self.model,
            self.test_btn,
            self.save_btn,
            self.remove_btn,
        ):
            widget.setEnabled(not active)

    def test_connection(self):
        try:
            request = self.settings().request("models")
        except ValueError as exc:
            self.message(str(exc))
            return
        self.busy(True)
        self.message("Model listesi alınıyor…", "#A6ACBB")
        self.network.get(request)

    def test_finished(self, reply):
        self.busy(False)
        reply.deleteLater()
        code = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if code in (401, 403):
            self.message("Erişim reddedildi. API anahtarını ve izinlerini kontrol edin.")
        elif code == 429:
            self.message("İstek sınırına ulaşıldı. Kotanızı kontrol edin veya daha sonra deneyin.")
        elif code and code != 200:
            self.message(f"Model listesi alınamadı (HTTP {code}). API temel adresini kontrol edin.")
        elif reply.error() != QNetworkReply.NetworkError.NoError:
            self.message("Bağlantı kurulamadı. Adresi, ağ bağlantısını ve sertifikayı kontrol edin.")
        else:
            try:
                names = model_names(bytes(reply.readAll()))
            except ValueError as exc:
                self.message(str(exc))
                return
            current = self.model.currentText().strip()
            self.model.clear()
            self.model.addItems(names)
            self.model.setCurrentIndex(-1)
            self.model.setEditText(current)
            if current and current not in names:
                self.message("Bağlantı başarılı, ancak girilen model listede yok.")
            elif names:
                self.message(f"Bağlantı başarılı. {len(names)} model listelendi.", "#83DAB8")
            else:
                self.message("Bağlantı başarılı. Hizmet boş bir model listesi döndürdü.")

    def save(self):
        try:
            save_settings(self.settings())
        except (ValueError, RuntimeError) as exc:
            self.message(str(exc))
            return
        self.accept()

    def remove(self):
        if (
            QMessageBox.question(
                self,
                "Replik",
                "Kayıtlı API anahtarı ve ayarları silinsin mi?",
                defaultButton=QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        ):
            try:
                save_settings(None)
            except RuntimeError as exc:
                self.message(str(exc))
                return
            self.accept()
