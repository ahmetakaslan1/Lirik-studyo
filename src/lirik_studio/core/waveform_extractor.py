"""FFmpeg ile ses veya video dosyasından hızlı dalga formu (waveform) tepe noktaları çıkarır.

Ekstra Python kütüphanesi (numpy, pydub vb.) kullanmaz; FFmpeg'den düşük örneklemeli
16-bit PCM akışı alıp standart `array` modülüyle normalize edilmiş [0.0..1.0] listesi üretir.
"""
from __future__ import annotations

from array import array
import subprocess
from pathlib import Path

from lirik_studio.core.ffmpeg_probe import NO_WINDOW, ensure_ffmpeg_binaries


def extract_audio_peaks(media_path: Path, num_buckets: int = 300) -> list[float]:
    """Medya dosyasındaki ses kanalından `num_buckets` adet tepe genlik değeri (0.05..1.0) döndürür.

    Dosyada ses yoksa veya okuma başarısız olursa varsayılan düz bir şerit döndürür.
    """
    if num_buckets <= 0:
        return []
    if not media_path.exists():
        return [0.15] * num_buckets

    try:
        ffmpeg_bin, _ = ensure_ffmpeg_binaries()
        cmd = [
            ffmpeg_bin,
            "-hide_banner",
            "-loglevel", "error",
            "-i", str(media_path),
            "-vn",
            "-ac", "1",
            "-ar", "1000",
            "-f", "s16le",
            "pipe:1",
        ]
        result = subprocess.run(
            cmd,
            capture_output=True,
            creationflags=NO_WINDOW,
            timeout=20,
        )
        raw_bytes = result.stdout
        if result.returncode != 0 or len(raw_bytes) < 4:
            return [0.15] * num_buckets

        # Tek bayt kalırsa kırp
        if len(raw_bytes) % 2 != 0:
            raw_bytes = raw_bytes[:-1]

        samples = array("h")
        samples.frombytes(raw_bytes)
        total_samples = len(samples)
        if total_samples == 0:
            return [0.15] * num_buckets

        peaks: list[int] = []
        for idx in range(num_buckets):
            start_i = (idx * total_samples) // num_buckets
            end_i = max(start_i + 1, ((idx + 1) * total_samples) // num_buckets)
            segment = samples[start_i:end_i]
            peak = max((abs(val) for val in segment), default=0)
            peaks.append(peak)

        max_peak = max(peaks) if peaks else 1
        if max_peak <= 0:
            return [0.15] * num_buckets

        return [max(0.06, min(1.0, p / max_peak)) for p in peaks]
    except Exception:  # noqa: BLE001
        return [0.15] * num_buckets
