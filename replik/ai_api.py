"""Connection settings for an OpenAI-compatible service."""

import json
import re
from dataclasses import asdict, dataclass, field

from PySide6.QtCore import QUrl
from PySide6.QtNetwork import QNetworkRequest

try:
    import pywintypes
    import win32cred
    import winerror
except ImportError:
    win32cred = None


TARGET = "Replik/TranslationAPI"


@dataclass(frozen=True)
class ApiSettings:
    base_url: str
    model: str
    api_key: str = field(repr=False)

    def validate(self, *, require_model=True):
        url = QUrl(self.base_url, QUrl.ParsingMode.StrictMode)
        if (
            not url.isValid()
            or not url.host()
            or "@" in url.authority()
            or url.hasQuery()
            or url.hasFragment()
        ):
            raise ValueError("Sorgu veya kullanıcı bilgisi içermeyen bir API adresi girin.")
        local = url.host() in {"localhost", "127.0.0.1", "::1"}
        if url.scheme() != "https" and not (local and url.scheme() == "http"):
            raise ValueError("HTTPS kullanın. HTTP yalnızca bu bilgisayarda kullanılabilir.")
        if not self.api_key and not local:
            raise ValueError("API anahtarını girin.")
        if not re.fullmatch(r"[!-~]*", self.api_key):
            raise ValueError("API anahtarında geçersiz karakter var.")
        if require_model and not self.model.strip():
            raise ValueError("Bir model seçin veya model kimliğini girin.")

    def request(self, endpoint: str) -> QNetworkRequest:
        self.validate(require_model=False)
        request = QNetworkRequest(QUrl(self.base_url.rstrip("/") + "/" + endpoint))
        request.setTransferTimeout(15000)
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.ManualRedirectPolicy,
        )
        request.setRawHeader(b"Accept", b"application/json")
        if self.api_key:
            request.setRawHeader(b"Authorization", b"Bearer " + self.api_key.encode("ascii"))
        return request


def load_settings() -> ApiSettings | None:
    if win32cred is None:
        raise RuntimeError("Windows'ta API ayarlarını kullanmak için Kurulum.bat dosyasını çalıştırın.")
    try:
        record = win32cred.CredRead(TARGET, win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error as exc:
        if exc.winerror == winerror.ERROR_NOT_FOUND:
            return None
        raise RuntimeError("Windows Kimlik Bilgisi Yöneticisi açılamadı.") from None
    try:
        data = json.loads(record["CredentialBlob"].decode("utf-16-le"))
        if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
            raise ValueError
        settings = ApiSettings(**data)
        settings.validate()
        return settings
    except (TypeError, ValueError):
        raise RuntimeError("Kayıtlı API ayarları okunamadı. Bilgileri yeniden girin.") from None


def save_settings(settings: ApiSettings | None):
    """Keep the endpoint and key together in one per-user Windows credential."""
    if win32cred is None:
        raise RuntimeError("API ayarlarını kaydetmek için Windows ve pywin32 gerekiyor.")
    try:
        if settings is None:
            win32cred.CredDelete(TARGET, win32cred.CRED_TYPE_GENERIC)
        else:
            settings.validate()
            win32cred.CredWrite(
                {
                    "Type": win32cred.CRED_TYPE_GENERIC,
                    "TargetName": TARGET,
                    "UserName": "Replik",
                    "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
                    "CredentialBlob": json.dumps(asdict(settings), ensure_ascii=False),
                }
            )
    except pywintypes.error as exc:
        if settings is None and exc.winerror == winerror.ERROR_NOT_FOUND:
            return
        raise RuntimeError("Windows Kimlik Bilgisi Yöneticisi güncellenemedi.") from None


def model_names(payload: bytes) -> list[str]:
    try:
        models = json.loads(payload)["data"]
        if isinstance(models, list):
            names = [item["id"] for item in models]
            if all(isinstance(name, str) and name.strip() for name in names):
                return sorted(set(names))
    except (KeyError, ValueError, TypeError):
        pass
    raise ValueError("Model listesi okunamadı. API adresini ve OpenAI uyumluluğunu kontrol edin.")
