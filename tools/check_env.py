"""Ortam kontrolü: Python, FFmpeg, NVENC, .env anahtarı ve Gemini bağlantısı.

Neden: Faz 0'da deneylere başlamadan önce eksik bir şey olup olmadığını görmek için.
API anahtarının değeri hiçbir zaman yazdırılmaz.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "app_config.json"


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    # CREATE_NO_WINDOW: konsol penceresi açılmasın (Windows kuralı)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        creationflags=flags, timeout=60,
    )


def report(ok: bool, name: str, note: str = "") -> bool:
    mark = "OK  " if ok else "HATA"
    print(f"[{mark}] {name}" + (f" - {note}" if note else ""))
    return ok


def check_python() -> bool:
    v = sys.version_info
    return report(v >= (3, 11), "Python sürümü", f"{v.major}.{v.minor}.{v.micro} (3.11+ gerekli)")


def check_ffmpeg() -> bool:
    all_ok = True
    for tool in ("ffmpeg", "ffprobe"):
        path = shutil.which(tool)
        if not path:
            report(False, tool, "PATH'te bulunamadı (terminali kapatıp açın)")
            all_ok = False
            continue
        first_line = _run([tool, "-version"]).stdout.splitlines()[0]
        report(True, tool, first_line)
    return all_ok


def check_nvenc() -> bool:
    if not shutil.which("ffmpeg"):
        return report(False, "NVENC", "ffmpeg yok, test edilemedi")
    listed = _run(["ffmpeg", "-hide_banner", "-encoders"]).stdout
    if "h264_nvenc" not in listed:
        return report(False, "NVENC", "bu FFmpeg derlemesinde h264_nvenc yok (libx264 kullanılacak)")
    # Listede olması çalıştığı anlamına gelmez; çok kısa bir deneme kodlaması yap.
    result = _run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
        "-i", "color=c=black:s=256x144:d=0.5", "-c:v", "h264_nvenc", "-f", "null", "-",
    ])
    if result.returncode == 0:
        return report(True, "NVENC", "çalışıyor")
    last = (result.stderr.strip().splitlines() or ["bilinmeyen hata"])[-1]
    return report(False, "NVENC", f"deneme kodlaması başarısız ({last}); libx264 kullanılacak")


def check_api_key() -> str | None:
    from dotenv import dotenv_values

    # Kural (00_AI_KURALLARI.md madde 7): anahtar yalnızca .env dosyasından okunur;
    # bu yüzden sistem ortam değişkenlerine bakılmaz.
    key = (dotenv_values(ROOT / ".env").get("GEMINI_API_KEY") or "").strip()
    has_key = bool(key) and key != "buraya_yazilir"
    report(has_key, ".env içinde GEMINI_API_KEY", "var" if has_key else "yok veya örnek değerde")
    if not has_key and os.environ.get("GEMINI_API_KEY"):
        print("       Not: Sistem ortam değişkeninde bir GEMINI_API_KEY var ama kullanılmıyor (kural: yalnızca .env).")
    return key if has_key else None


def check_gemini(key: str) -> bool:
    # Ücretsiz sayılan model listeleme çağrısı; içerik üretmez.
    from google import genai

    try:
        client = genai.Client(api_key=key)
        count = sum(1 for _ in client.models.list())
    except Exception as exc:  # noqa: BLE001 - kullanıcıya yalnızca sade mesaj göster
        return report(False, "Gemini bağlantısı", type(exc).__name__)
    return report(True, "Gemini bağlantısı", f"{count} model görüldü")


def main() -> int:
    print(f"Proje klasörü: {ROOT}\n")
    results = [check_python(), check_ffmpeg()]
    check_nvenc()  # NVENC zorunlu değil, sonucu genel durumu etkilemez
    key = check_api_key()
    if key:
        results.append(check_gemini(key))
    else:
        results.append(False)
    print()
    print("Genel durum:", "HAZIR" if all(results) else "EKSİKLER VAR")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
