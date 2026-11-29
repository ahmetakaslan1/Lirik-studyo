"""Yapay zeka API çağrılarının kullanım günlüğünü (`logs/ai_usage.jsonl`) yazar.

Kural (AI-02 ve 00_AI_KURALLARI.md madde 7): Günlük kaydına yalnızca zaman, model,
amaç, token sayıları ve süre yazılır; API anahtarı ve sözlerin içeriği asla yazılmaz.
"""
from __future__ import annotations

from datetime import datetime
import json

from lirik_studio.core.paths import AI_USAGE_LOG_PATH, ensure_runtime_dirs


def log_ai_usage(
    model: str,
    purpose: str,
    prompt_tokens: int | None,
    output_tokens: int | None,
    duration_s: float,
) -> None:
    """Tek bir yapay zeka çağrısının meta verisini `logs/ai_usage.jsonl` dosyasına ekler."""
    ensure_runtime_dirs()
    record = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "model": model,
        "purpose": purpose,
        "prompt_tokens": prompt_tokens,
        "output_tokens": output_tokens,
        "duration_s": round(float(duration_s), 2),
    }
    with AI_USAGE_LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
