"""ffprobe ile medya dosyalarının süre, çözünürlük ve kodek bilgilerini okur.

Ayrıca sistemde `ffmpeg` ve `ffprobe` araçlarının bulunup bulunmadığını doğrular
ve `xfade` filtresinin desteklediği geçiş listesini sorgular.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from lirik_studio.core.errors import FFmpegExecutionError, FFmpegMissingError
from lirik_studio.core.paths import BUNDLED_BIN_DIR

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass
class MediaInfo:
    duration: float
    width: int | None = None
    height: int | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    fps: float | None = None


def _find_binary(name: str) -> str | None:
    """Aracı sırasıyla paket içi `bin/`, PATH ve Winget bağlantı klasöründe arar."""
    exe_dir = Path(sys.executable).resolve().parent
    bundled_candidates = (
        BUNDLED_BIN_DIR / f"{name}.exe",
        exe_dir / "bin" / f"{name}.exe",
        exe_dir / f"{name}.exe",
    )
    for cand in bundled_candidates:
        if cand.exists():
            return str(cand)
    found = shutil.which(name)
    if found:
        return found
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        winget_link = Path(local_app_data) / "Microsoft" / "WinGet" / "Links" / f"{name}.exe"
        if winget_link.exists():
            return str(winget_link)
    return None


def ensure_ffmpeg_binaries() -> tuple[str, str]:
    """`ffmpeg` ve `ffprobe` yollarını döndürür; biri eksikse Türkçe hata fırlatır."""
    ffmpeg_bin = _find_binary("ffmpeg")
    ffprobe_bin = _find_binary("ffprobe")
    if not ffmpeg_bin or not ffprobe_bin:
        missing = [name for name, path in (("ffmpeg", ffmpeg_bin), ("ffprobe", ffprobe_bin)) if not path]
        raise FFmpegMissingError(
            "Bilgisayarda FFmpeg/ffprobe bulunamadı. Lütfen FFmpeg'in kurulu olduğundan "
            "emin olun ve terminali/uygulamayı yeniden başlatın.",
            detail=f"Eksik araçlar: {', '.join(missing)}",
        )
    return ffmpeg_bin, ffprobe_bin


def _parse_fps(rate_str: str | None) -> float | None:
    if not rate_str or rate_str == "0/0":
        return None
    if "/" in rate_str:
        num_str, _, den_str = rate_str.partition("/")
        try:
            den = float(den_str)
            return round(float(num_str) / den, 3) if den > 0 else None
        except ValueError:
            return None
    try:
        return float(rate_str)
    except ValueError:
        return None


def probe_media(media_path: Path) -> MediaInfo:
    """Medya dosyasının süresini, çözünürlüğünü ve kodek bilgilerini döndürür."""
    _, ffprobe_bin = ensure_ffmpeg_binaries()
    if not media_path.exists():
        raise FFmpegExecutionError(
            "Medya dosyası bulunamadı.",
            detail=f"Dosya yok: {media_path}",
        )

    cmd = [
        ffprobe_bin,
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(media_path),
    ]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=NO_WINDOW,
        timeout=30,
    )
    if result.returncode != 0:
        raise FFmpegExecutionError(
            "Medya dosyası okunamadı veya desteklenmeyen bir biçimde.",
            detail=result.stderr.strip(),
        )

    try:
        data = json.loads(result.stdout)
    except Exception as exc:  # noqa: BLE001
        raise FFmpegExecutionError(
            "Medya bilgileri çözümlenemedi.",
            detail=str(exc),
        ) from exc

    fmt = data.get("format") or {}
    duration = float(fmt.get("duration") or 0.0)
    width: int | None = None
    height: int | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    fps: float | None = None

    for stream in data.get("streams") or []:
        codec_type = stream.get("codec_type")
        if codec_type == "video" and video_codec is None:
            video_codec = stream.get("codec_name")
            width = int(stream["width"]) if "width" in stream else None
            height = int(stream["height"]) if "height" in stream else None
            fps = _parse_fps(stream.get("avg_frame_rate") or stream.get("r_frame_rate"))
            if duration <= 0 and "duration" in stream:
                duration = float(stream["duration"])
        elif codec_type == "audio" and audio_codec is None:
            audio_codec = stream.get("codec_name")
            if duration <= 0 and "duration" in stream:
                duration = float(stream["duration"])

    return MediaInfo(
        duration=max(0.0, duration),
        width=width,
        height=height,
        video_codec=video_codec,
        audio_codec=audio_codec,
        fps=fps,
    )


def get_supported_xfade_transitions() -> list[str]:
    """FFmpeg'in `xfade` filtresinde desteklenen geçiş adlarını döndürür."""
    ffmpeg_bin, _ = ensure_ffmpeg_binaries()
    result = subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-h", "filter=xfade"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=NO_WINDOW,
        timeout=15,
    )
    names: set[str] = set()
    collecting = False
    for line in result.stdout.splitlines():
        if line.strip().startswith("transition"):
            collecting = True
            continue
        if collecting:
            parts = line.split()
            if not parts or parts[0] in {"duration", "offset", "expr"}:
                break
            if parts[0] != "custom":
                names.add(parts[0])
    return sorted(names)
