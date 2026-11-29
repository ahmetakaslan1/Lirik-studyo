"""`core/ffmpeg_runner.py` ve `core/ffmpeg_probe.py` birim testleri."""
from __future__ import annotations

from pathlib import Path

import pytest

from lirik_studio.core import ffmpeg_probe
from lirik_studio.core.errors import FFmpegMissingError, OperationCancelledError
from lirik_studio.core.ffmpeg_probe import probe_media
from lirik_studio.core.ffmpeg_runner import run_ffmpeg_command


def test_missing_ffmpeg_raises_turkish_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """FFmpeg bulunamadığında anlaşılır Türkçe uyarı çıktığını doğrular."""
    monkeypatch.setattr(ffmpeg_probe, "_find_binary", lambda _name: None)
    with pytest.raises(FFmpegMissingError) as exc_info:
        ffmpeg_probe.ensure_ffmpeg_binaries()
    assert "FFmpeg/ffprobe bulunamadı" in exc_info.value.message_tr


def test_ffmpeg_runner_turkish_path_and_progress(tmp_path: Path) -> None:
    """Türkçe karakterli ve boşluklu klasörde çalıştığını ve ilerleme bildirdiğini doğrular."""
    tr_dir = tmp_path / "Türkçe Klasör ğüşiöç ÇĞİÖŞÜ"
    out_file = tr_dir / "örnek çıktı.mp4"
    progress_values: list[int] = []

    result_path = run_ffmpeg_command(
        args=[
            "-f", "lavfi",
            "-i", "color=c=blue:s=320x240:r=15:d=1.5",
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
        ],
        output_path=out_file,
        total_duration=1.5,
        progress_callback=progress_values.append,
    )

    assert result_path == out_file
    assert out_file.exists()
    assert progress_values[0] == 0
    assert progress_values[-1] == 100

    info = probe_media(out_file)
    assert abs(info.duration - 1.5) < 0.25
    assert info.width == 320
    assert info.height == 240


def test_ffmpeg_runner_cancellation_cleans_temp(tmp_path: Path) -> None:
    """İptal edildiğinde işlemin durduğunu ve yarım kalan dosyanın silindiğini doğrular."""
    out_file = tmp_path / "iptal_testi.mp4"

    with pytest.raises(OperationCancelledError):
        run_ffmpeg_command(
            args=[
                "-f", "lavfi",
                "-i", "color=c=black:s=640x360:r=30:d=10",
                "-c:v", "libx264",
            ],
            output_path=out_file,
            total_duration=10.0,
            cancel_check=lambda: True,
        )

    assert not out_file.exists()
