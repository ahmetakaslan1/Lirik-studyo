"""Uygulama genelindeki sabit klasör ve dosya yollarını yönetir.

Çalışma zamanı klasörleri (workspace, temp, exports, logs) buradan tek merkezden
oluşturulur; böylece modüller sabit metin yollar kullanmak zorunda kalmaz.
"""
from __future__ import annotations

import os
import shutil
import sys
import uuid
from pathlib import Path

IS_FROZEN: bool = bool(getattr(sys, "frozen", False))


def get_bundle_root() -> Path:
    """Salt-okunur varlıkların (`assets/`, varsayılan `config/`) bulunduğu kök klasörü döndürür."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        return Path(meipass) if meipass else Path(sys.executable).resolve().parent
    # src/lirik_studio/core/paths.py -> 4 seviye üstü proje köküdür
    return Path(__file__).resolve().parents[3]


def get_user_data_dir(frozen: bool | None = None, local_app_data: Path | None = None) -> Path:
    """Kullanıcıya özel yazılabilir veri kökünü (`.env`, `workspace/`, `logs/`, `config/`) döndürür."""
    use_frozen = IS_FROZEN if frozen is None else frozen
    if use_frozen:
        base = local_app_data or Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
        return base / "LirikStudyo"
    return Path(__file__).resolve().parents[3]


BUNDLE_ROOT: Path = get_bundle_root()
PROJECT_ROOT: Path = BUNDLE_ROOT
USER_DATA_DIR: Path = get_user_data_dir()

DEFAULT_APP_CONFIG_PATH: Path = BUNDLE_ROOT / "config" / "app_config.json"
CONFIG_DIR: Path = USER_DATA_DIR / "config"
APP_CONFIG_PATH: Path = CONFIG_DIR / "app_config.json"
ENV_PATH: Path = USER_DATA_DIR / ".env"

ASSETS_DIR: Path = BUNDLE_ROOT / "assets"
FONTS_DIR: Path = ASSETS_DIR / "fonts"
ICONS_DIR: Path = ASSETS_DIR / "icons"
APP_ICON_PNG: Path = ICONS_DIR / "lirik_studyo.png"
APP_ICON_ICO: Path = ICONS_DIR / "lirik_studyo.ico"
BUNDLED_BIN_DIR: Path = BUNDLE_ROOT / "bin"

WORKSPACE_DIR: Path = USER_DATA_DIR / "workspace"
PROJECTS_DIR: Path = WORKSPACE_DIR / "projects"
TEMP_DIR: Path = WORKSPACE_DIR / "temp"
EXPORTS_DIR: Path = WORKSPACE_DIR / "exports"

LOGS_DIR: Path = USER_DATA_DIR / "logs"
APP_LOG_PATH: Path = LOGS_DIR / "app.log"
FFMPEG_LOG_PATH: Path = LOGS_DIR / "ffmpeg.log"
AI_USAGE_LOG_PATH: Path = LOGS_DIR / "ai_usage.jsonl"


def bootstrap_user_data(
    user_data_dir: Path | None = None,
    bundle_root: Path | None = None,
    create_env_if_missing: bool | None = None,
) -> None:
    """İlk açılışta eksik kullanıcı klasörlerini, `app_config.json` ve `.env` dosyalarını otomatik oluşturur."""
    u_dir = user_data_dir or USER_DATA_DIR
    b_root = bundle_root or BUNDLE_ROOT
    cfg_dir = u_dir / "config"
    cfg_path = cfg_dir / "app_config.json"
    default_cfg = b_root / "config" / "app_config.json"
    env_file = u_dir / ".env"

    for directory in (cfg_dir, u_dir / "workspace" / "projects", u_dir / "workspace" / "temp", u_dir / "workspace" / "exports", u_dir / "logs"):
        directory.mkdir(parents=True, exist_ok=True)

    if not cfg_path.exists() and default_cfg.exists():
        shutil.copy2(default_cfg, cfg_path)

    should_create_env = IS_FROZEN if create_env_if_missing is None else create_env_if_missing
    if should_create_env and not env_file.exists():
        env_file.write_text(
            "# Lirik Stüdyo yerel ortam dosyası (Ayarlar penceresinden de düzenlenebilir)\n",
            encoding="utf-8",
        )


def ensure_runtime_dirs() -> None:
    """Uygulama çalışırken ihtiyaç duyulan klasörlerin ve başlangıç dosyalarının varlığını garanti eder."""
    for directory in (CONFIG_DIR, PROJECTS_DIR, TEMP_DIR, EXPORTS_DIR, LOGS_DIR):
        directory.mkdir(parents=True, exist_ok=True)
    bootstrap_user_data(USER_DATA_DIR, BUNDLE_ROOT, create_env_if_missing=IS_FROZEN)


def create_temp_file_path(suffix: str, prefix: str = "tmp_") -> Path:
    """workspace/temp altında çakışmayan bir geçici dosya yolu üretir.

    FFmpeg çıktıları önce buraya yazılır, işlem başarıyla bittiğinde hedefe taşınır.
    """
    ensure_runtime_dirs()
    clean_suffix = suffix if suffix.startswith(".") else f".{suffix}"
    unique_name = f"{prefix}{uuid.uuid4().hex[:10]}{clean_suffix}"
    return TEMP_DIR / unique_name
