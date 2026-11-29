"""`config/app_config.json` içindeki `provider` adına göre yapay zeka sağlayıcısını seçer."""
from __future__ import annotations

from lirik_studio.ai.base import AIProvider
from lirik_studio.ai.gemini_provider import GeminiProvider
from lirik_studio.core.app_config import AppConfig, load_app_config
from lirik_studio.core.errors import ConfigError


def get_ai_provider(config: AppConfig | None = None) -> AIProvider:
    """Aktif ayarlara göre yapay zeka sağlayıcı nesnesini döndürür."""
    cfg = config or load_app_config()
    provider_name = cfg.ai.provider.strip().lower()
    if provider_name == "gemini":
        return GeminiProvider(config=cfg)
    raise ConfigError(
        f"Desteklenmeyen yapay zeka sağlayıcısı: '{cfg.ai.provider}'. "
        "İlk sürümde yalnızca 'gemini' desteklenmektedir."
    )
