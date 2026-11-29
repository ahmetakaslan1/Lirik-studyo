"""Kullanıcıya gösterilecek sade Türkçe hataları ve teknik detaylarını tanımlar.

Arayüz katmanı yalnızca `message_tr` alanını ekrana yansıtır; `detail` alanı
ham hata bilgisini kullanıcıdan gizleyip `logs/app.log` dosyasına yazmak içindir.
"""
from __future__ import annotations


class UserFacingError(Exception):
    """Kullanıcıya Türkçe mesaj olarak gösterilebilen temel hata sınıfı."""

    def __init__(self, message_tr: str, detail: str = "") -> None:
        super().__init__(message_tr)
        self.message_tr = message_tr
        self.detail = detail


class ConfigError(UserFacingError):
    """Ayar dosyası (app_config.json) okunamadığında veya geçersiz olduğunda fırlatılır."""


class FFmpegMissingError(UserFacingError):
    """Sistemde ffmpeg veya ffprobe bulunamadığında fırlatılır."""


class FFmpegExecutionError(UserFacingError):
    """FFmpeg işlemi hata koduyla sonlandığında fırlatılır."""


class OperationCancelledError(UserFacingError):
    """Kullanıcı arka plan işlemini iptal ettiğinde fırlatılır."""


class ValidationError(UserFacingError):
    """Kullanıcının girdiği süre, aralık veya dosya bilgileri geçersiz olduğunda fırlatılır."""
