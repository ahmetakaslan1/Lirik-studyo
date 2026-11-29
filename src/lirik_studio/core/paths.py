"""Uygulama genelindeki sabit klasör ve dosya yollarını yönetir.

Çalışma zamanı klasörleri (workspace, temp, exports, logs) buradan tek merkezden
oluşturulur; böylece modüller sabit metin yollar kullanmak zorunda kalmaz.
"""
from __future__ import annotations

import uuid
from pathlib import Path

# src/lirik_studio/core/paths.py -> 4 seviye üstü proje köküdür
PROJECT_ROOT: Path = Path(__file__).resolve().parents[3]

CONFIG_DIR: Path = PROJECT_ROOT / "config"
APP_CONFIG_PATH: Path = CONFIG_DIR / "app_config.json"
ENV_PATH: Path = PROJECT_ROOT / ".env"

ASSETS_DIR: Path = PROJECT_ROOT / "assets"
FONTS_DIR: Path = ASSETS_DIR / "fonts"

WORKSPACE_DIR: Path = PROJECT_ROOT / "workspace"
PROJECTS_DIR: Path = WORKSPACE_DIR / "projects"
TEMP_DIR: Path = WORKSPACE_DIR / "temp"
EXPORTS_DIR: Path = WORKSPACE_DIR / "exports"

LOGS_DIR: Path = PROJECT_ROOT / "logs"
APP_LOG_PATH: Path = LOGS_DIR / "app.log"
FFMPEG_LOG_PATH: Path = LOGS_DIR / "ffmpeg.log"
AI_USAGE_LOG_PATH: Path = LOGS_DIR / "ai_usage.jsonl"


def ensure_runtime_dirs() -> None:
    """Uygulama çalışırken ihtiyaç duyulan klasörlerin varlığını garanti eder."""
    for directory in (PROJECTS_DIR, TEMP_DIR, EXPORTS_DIR, LOGS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def create_temp_file_path(suffix: str, prefix: str = "tmp_") -> Path:
    """workspace/temp altında çakışmayan bir geçici dosya yolu üretir.

    FFmpeg çıktıları önce buraya yazılır, işlem başarıyla bittiğinde hedefe taşınır.
    """
    ensure_runtime_dirs()
    clean_suffix = suffix if suffix.startswith(".") else f".{suffix}"
    unique_name = f"{prefix}{uuid.uuid4().hex[:10]}{clean_suffix}"
    return TEMP_DIR / unique_name
