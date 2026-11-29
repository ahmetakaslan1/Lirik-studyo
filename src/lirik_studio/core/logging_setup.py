"""Uygulama ve FFmpeg günlük (log) dosyalarını yapılandırır.

Gizli bilgiler (API anahtarı vb.) loglara asla yazılmaz. Tüm loglar UTF-8
kodlamasıyla `logs/app.log` ve `logs/ffmpeg.log` altında tutulur.
"""
from __future__ import annotations

import logging
from pathlib import Path

from lirik_studio.core.paths import APP_LOG_PATH, FFMPEG_LOG_PATH, ensure_runtime_dirs

APP_LOGGER_NAME = "lirik_studio.app"
FFMPEG_LOGGER_NAME = "lirik_studio.ffmpeg"


def _configure_file_logger(name: str, log_path: Path) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    # Aynı dosya için mükerrer handler eklenmesini önle
    target_resolved = log_path.resolve()
    for handler in list(logger.handlers):
        if isinstance(handler, logging.FileHandler):
            if Path(handler.baseFilename).resolve() == target_resolved:
                return logger

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    return logger


def setup_logging() -> None:
    """Uygulama başlangıcında log klasörünü ve günlükleyicileri hazırlar."""
    ensure_runtime_dirs()
    _configure_file_logger(APP_LOGGER_NAME, APP_LOG_PATH)
    _configure_file_logger(FFMPEG_LOGGER_NAME, FFMPEG_LOG_PATH)


def get_app_logger() -> logging.Logger:
    """Genel uygulama olayları ve hataları için günlükleyici döndürür."""
    setup_logging()
    return logging.getLogger(APP_LOGGER_NAME)


def get_ffmpeg_logger() -> logging.Logger:
    """Çalıştırılan FFmpeg komutlarını ve hata çıktılarını kaydetmek için günlükleyici döndürür."""
    setup_logging()
    return logging.getLogger(FFMPEG_LOGGER_NAME)
