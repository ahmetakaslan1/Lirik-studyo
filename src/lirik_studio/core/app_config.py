"""`config/app_config.json` dosyasını okur, doğrular ve veri sınıflarına dönüştürür.

Model adı, sağlayıcı ve FFmpeg tercihleri koda gömülmek yerine bu yapı üzerinden
okunur; böylece kod değişmeden ayar değişikliği yapılabilir (AI-01).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from lirik_studio.core.errors import ConfigError
from lirik_studio.core.paths import APP_CONFIG_PATH, bootstrap_user_data

VALID_TIMESTAMP_FORMATS = {"seconds", "mmss"}
VALID_RESOLUTIONS = {"720p", "1080p", "4k", "4K"}


@dataclass
class AIConfig:
    provider: str = "gemini"
    model: str = "gemini-3.8-flash"
    temperature: float = 0.0
    max_audio_minutes: int = 10
    timestamp_format: str = "mmss"


@dataclass
class FFmpegConfig:
    prefer_nvenc: bool = True
    video_crf: int = 18
    default_fps: int = 30


@dataclass
class ExportConfig:
    default_resolution: str = "1080p"


@dataclass
class ShortcutsConfig:
    play_pause: str = "Space"
    fullscreen: str = "F"
    delete_item: str = "Delete"
    move_up: str = "Ctrl+Left"
    move_down: str = "Ctrl+Right"
    mute_clip: str = "M"
    save_project: str = "Ctrl+S"
    preview_scene: str = "Ctrl+P"
    export_video: str = "Ctrl+E"
    switch_view: str = "Ctrl+G"


@dataclass
class AppConfig:
    ai: AIConfig
    ffmpeg: FFmpegConfig
    export: ExportConfig
    shortcuts: ShortcutsConfig = field(default_factory=ShortcutsConfig)


def _validate_config(config: AppConfig) -> None:
    if not config.ai.provider or not isinstance(config.ai.provider, str):
        raise ConfigError("Yapay zeka sağlayıcısı ayar dosyasında boş bırakılamaz.")
    if not config.ai.model or not isinstance(config.ai.model, str):
        raise ConfigError("Yapay zeka model adı ayar dosyasında boş bırakılamaz.")
    if config.ai.timestamp_format not in VALID_TIMESTAMP_FORMATS:
        raise ConfigError(
            "Ayar dosyasındaki zaman biçimi geçersiz ('seconds' veya 'mmss' olmalı).",
            detail=f"timestamp_format={config.ai.timestamp_format!r}",
        )
    if config.ai.max_audio_minutes <= 0:
        raise ConfigError("Maksimum ses süresi 0'dan büyük olmalıdır.")
    if not (0 <= config.ffmpeg.video_crf <= 51):
        raise ConfigError("Video kalite değeri (video_crf) 0 ile 51 arasında olmalıdır.")
    if config.ffmpeg.default_fps <= 0:
        raise ConfigError("Varsayılan kare hızı (default_fps) 0'dan büyük olmalıdır.")
    if config.export.default_resolution not in VALID_RESOLUTIONS:
        raise ConfigError(
            "Varsayılan çözünürlük geçersiz ('720p', '1080p' veya '4K' olmalı).",
            detail=f"default_resolution={config.export.default_resolution!r}",
        )


def load_app_config(config_path: Path | None = None) -> AppConfig:
    """Ayar dosyasını diskten okur ve doğrulayarak `AppConfig` nesnesi döndürür."""
    target = config_path or APP_CONFIG_PATH
    if config_path is None and not target.exists():
        bootstrap_user_data()
    if not target.exists():
        raise ConfigError(
            "Ayar dosyası (config/app_config.json) bulunamadı.",
            detail=f"Eksik dosya: {target}",
        )
    try:
        raw: dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise ConfigError(
            "Ayar dosyası (config/app_config.json) bozuk veya okunamıyor.",
            detail=str(exc),
        ) from exc

    ai_raw = raw.get("ai") or {}
    ffmpeg_raw = raw.get("ffmpeg") or {}
    export_raw = raw.get("export") or {}
    shortcuts_raw = raw.get("shortcuts") or {}
    sc_def = ShortcutsConfig()

    config = AppConfig(
        ai=AIConfig(
            provider=str(ai_raw.get("provider", "gemini")).strip(),
            model=str(ai_raw.get("model", "")).strip(),
            temperature=float(ai_raw.get("temperature", 0.0)),
            max_audio_minutes=int(ai_raw.get("max_audio_minutes", 10)),
            timestamp_format=str(ai_raw.get("timestamp_format", "mmss")).strip(),
        ),
        ffmpeg=FFmpegConfig(
            prefer_nvenc=bool(ffmpeg_raw.get("prefer_nvenc", True)),
            video_crf=int(ffmpeg_raw.get("video_crf", 18)),
            default_fps=int(ffmpeg_raw.get("default_fps", 30)),
        ),
        export=ExportConfig(
            default_resolution=str(export_raw.get("default_resolution", "1080p")).strip(),
        ),
        shortcuts=ShortcutsConfig(
            play_pause=str(shortcuts_raw.get("play_pause", sc_def.play_pause)).strip() or sc_def.play_pause,
            fullscreen=str(shortcuts_raw.get("fullscreen", sc_def.fullscreen)).strip() or sc_def.fullscreen,
            delete_item=str(shortcuts_raw.get("delete_item", sc_def.delete_item)).strip() or sc_def.delete_item,
            move_up=str(shortcuts_raw.get("move_up", sc_def.move_up)).strip() or sc_def.move_up,
            move_down=str(shortcuts_raw.get("move_down", sc_def.move_down)).strip() or sc_def.move_down,
            mute_clip=str(shortcuts_raw.get("mute_clip", sc_def.mute_clip)).strip() or sc_def.mute_clip,
            save_project=str(shortcuts_raw.get("save_project", sc_def.save_project)).strip() or sc_def.save_project,
            preview_scene=str(shortcuts_raw.get("preview_scene", sc_def.preview_scene)).strip() or sc_def.preview_scene,
            export_video=str(shortcuts_raw.get("export_video", sc_def.export_video)).strip() or sc_def.export_video,
            switch_view=str(shortcuts_raw.get("switch_view", sc_def.switch_view)).strip() or sc_def.switch_view,
        ),
    )
    _validate_config(config)
    return config


def save_app_config(config: AppConfig, config_path: Path | None = None) -> None:
    """`AppConfig` nesnesini doğrular ve JSON olarak diske yazar."""
    _validate_config(config)
    target = config_path or APP_CONFIG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(asdict(config), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
