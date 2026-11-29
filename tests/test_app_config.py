"""`core/app_config.py` için doğrulama ve okuma/yazma testleri (AI-01)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from lirik_studio.core.app_config import load_app_config, save_app_config
from lirik_studio.core.errors import ConfigError


def test_load_real_app_config() -> None:
    """Projedeki gerçek config/app_config.json dosyasının hatasız okunduğunu doğrular."""
    cfg = load_app_config()
    assert cfg.ai.provider == "gemini"
    assert cfg.ai.model == "gemini-3.8-flash"
    assert cfg.ai.timestamp_format in {"seconds", "mmss"}
    assert cfg.ffmpeg.default_fps == 30


def test_change_model_without_code_change(tmp_path: Path) -> None:
    """Kod değişmeden yalnızca JSON dosyasındaki model adının değiştirilebildiğini doğrular."""
    custom_cfg_path = tmp_path / "app_config.json"
    cfg = load_app_config()
    cfg.ai.model = "gemini-2.5-pro"
    save_app_config(cfg, custom_cfg_path)

    reloaded = load_app_config(custom_cfg_path)
    assert reloaded.ai.model == "gemini-2.5-pro"


def test_invalid_config_raises_turkish_error(tmp_path: Path) -> None:
    """Geçersiz ayar değerinde kullanıcıya sade Türkçe ConfigError döndüğünü doğrular."""
    bad_path = tmp_path / "bad_config.json"
    bad_path.write_text(
        json.dumps({"ai": {"provider": "gemini", "model": "x", "timestamp_format": "hatali"}}),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError) as exc_info:
        load_app_config(bad_path)
    assert "zaman biçimi geçersiz" in exc_info.value.message_tr
