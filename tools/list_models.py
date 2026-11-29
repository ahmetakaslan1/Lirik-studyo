"""Anahtarın erişebildiği Gemini modellerini ve desteklenen yöntemlerini listeler.

Neden: app_config.json'daki model adı tahmindir; geçerli adı buradan seçeriz.
"""
from __future__ import annotations

import sys
from pathlib import Path

from dotenv import dotenv_values
from google import genai

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    key = (dotenv_values(ROOT / ".env").get("GEMINI_API_KEY") or "").strip()  # yalnızca .env
    if not key or key == "buraya_yazilir":
        print("GEMINI_API_KEY .env dosyasında bulunamadı.")
        return 1
    client = genai.Client(api_key=key)
    only_generate = "--hepsi" not in sys.argv
    rows = []
    for model in client.models.list():
        actions = list(getattr(model, "supported_actions", None) or [])
        if only_generate and "generateContent" not in actions:
            continue
        rows.append((model.name or "", ", ".join(actions)))
    for name, actions in sorted(rows):
        print(f"{name}\n    yöntemler: {actions}")
    print(f"\nToplam: {len(rows)} model" + (" (yalnızca generateContent; hepsi için --hepsi)" if only_generate else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
