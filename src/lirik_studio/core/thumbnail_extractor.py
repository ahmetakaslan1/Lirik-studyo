"""Medya havuzu (Stüdyo Medyam) için hızlı önbellekli video küçük resmi (thumbnail) üretici."""
from __future__ import annotations

import hashlib
from pathlib import Path
import subprocess

from lirik_studio.core.ffmpeg_probe import ensure_ffmpeg_binaries
from lirik_studio.core.paths import TEMP_DIR, ensure_runtime_dirs


def get_or_create_video_thumbnail(video_path: Path) -> Path | None:
    """Video dosyasından önbellekli `160px` genişlikte tek kare JPG küçük resmi üretir."""
    if not video_path.exists():
        return None
    ensure_runtime_dirs()
    thumbs_dir = TEMP_DIR / "thumbs"
    thumbs_dir.mkdir(parents=True, exist_ok=True)

    try:
        stat = video_path.stat()
        sig = f"{video_path.resolve()}|{stat.st_mtime_ns}|{stat.st_size}"
    except OSError:
        sig = str(video_path)
    digest = hashlib.sha1(sig.encode("utf-8", errors="ignore")).hexdigest()[:16]
    out_jpg = thumbs_dir / f"thumb_{digest}.jpg"
    if out_jpg.exists() and out_jpg.stat().st_size > 0:
        return out_jpg

    try:
        ffmpeg_bin, _ = ensure_ffmpeg_binaries()
    except Exception:  # noqa: BLE001
        return None

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    cmd = [
        str(ffmpeg_bin),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-ss",
        "0.5",
        "-i",
        str(video_path.resolve()),
        "-frames:v",
        "1",
        "-vf",
        "scale=160:90:force_original_aspect_ratio=decrease,pad=160:90:(ow-iw)/2:(oh-ih)/2:color=0x0f172a",
        str(out_jpg),
    ]
    try:
        subprocess.run(
            cmd,
            capture_output=True,
            timeout=8,
            creationflags=creationflags,
            check=False,
        )
    except Exception:  # noqa: BLE001
        return None

    return out_jpg if out_jpg.exists() and out_jpg.stat().st_size > 0 else None
