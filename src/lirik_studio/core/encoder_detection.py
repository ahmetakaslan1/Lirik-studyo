"""NVIDIA NVENC (`h264_nvenc`) donanım kodlayıcısının çalışıp çalışmadığını sınar.

Listede görünmesi yeterli değildir; ekran kartı veya sürücü desteklemiyorsa
kodlama sırasında hata verir. Bu yüzden kısa bir deneme kodlamasıyla doğrulanır
ve başarısızsa sessizce `libx264`'e dönülür (02_MIMARI.md bölüm 4.7).
"""
from __future__ import annotations

import subprocess

from lirik_studio.core.ffmpeg_probe import NO_WINDOW, ensure_ffmpeg_binaries
from lirik_studio.core.logging_setup import get_app_logger

_nvenc_cache: bool | None = None


def is_nvenc_available(force_recheck: bool = False) -> bool:
    """`h264_nvenc` kodlayıcısını 0.2 saniyelik boş bir kareyle test eder."""
    global _nvenc_cache
    if _nvenc_cache is not None and not force_recheck:
        return _nvenc_cache

    try:
        ffmpeg_bin, _ = ensure_ffmpeg_binaries()
        result = subprocess.run(
            [
                ffmpeg_bin,
                "-hide_banner",
                "-loglevel", "error",
                "-f", "lavfi",
                "-i", "color=c=black:s=256x144:d=0.2",
                "-c:v", "h264_nvenc",
                "-f", "null",
                "-",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=NO_WINDOW,
            timeout=15,
        )
        _nvenc_cache = result.returncode == 0
    except Exception as exc:  # noqa: BLE001
        get_app_logger().info("NVENC denemesi başarısız, libx264 kullanılacak: %s", exc)
        _nvenc_cache = False

    return _nvenc_cache


def get_video_encoder_args(prefer_nvenc: bool = True, crf: int = 18) -> list[str]:
    """Tercih ve donanım durumuna göre FFmpeg video kodlayıcı parametrelerini döndürür."""
    if prefer_nvenc and is_nvenc_available():
        return [
            "-c:v", "h264_nvenc",
            "-rc", "vbr",
            "-cq", str(crf),
            "-b:v", "0",
            "-pix_fmt", "yuv420p",
        ]
    return [
        "-c:v", "libx264",
        "-crf", str(crf),
        "-pix_fmt", "yuv420p",
    ]
