"""`modules/audio_cutter.py` ve `modules/video_cutter.py` için birim testleri."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from lirik_studio.core.ffmpeg_probe import probe_media
from lirik_studio.core.ffmpeg_runner import run_ffmpeg_command
from lirik_studio.modules.audio_cutter import cut_audio, merge_audio_files
from lirik_studio.modules.video_cutter import (
    compute_kept_segments,
    cut_video_range,
    merge_video_files,
    remove_ranges_and_merge,
    split_video_at,
)


def _create_sample_audio(target: Path, duration: float = 4.0) -> Path:
    run_ffmpeg_command(
        args=[
            "-f", "lavfi",
            "-i", f"sine=frequency=440:duration={duration}",
            "-c:a", "libmp3lame",
        ],
        output_path=target,
        total_duration=duration,
    )
    return target


def _create_sample_video(target: Path, duration: float = 6.0) -> Path:
    run_ffmpeg_command(
        args=[
            "-f", "lavfi",
            "-i", f"testsrc=size=320x240:rate=15:duration={duration}",
            "-f", "lavfi",
            "-i", f"sine=frequency=330:duration={duration}",
            "-c:v", "libx264",
            "-crf", "24",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
        ],
        output_path=target,
        total_duration=duration,
    )
    return target


def test_modules_do_not_import_pyside6() -> None:
    """Katman kuralı: modules/ içindeki dosyalar PySide6 import etmemelidir."""
    modules_dir = Path(__file__).resolve().parent.parent / "src" / "lirik_studio" / "modules"
    for py_file in modules_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("PySide6"), f"{py_file.name} PySide6 import ediyor!"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("PySide6"), f"{py_file.name} PySide6 import ediyor!"


def test_audio_cutter_mp3_and_wav_in_turkish_dir(tmp_path: Path) -> None:
    """Ses kesicinin Türkçe karakterli klasörde mp3 ve wav ürettiğini doğrular (SES-01)."""
    work_dir = tmp_path / "Müzik Kesim ğüşiöç ÇĞİÖŞÜ"
    source_mp3 = _create_sample_audio(work_dir / "kaynak şarkı.mp3", duration=4.0)

    out_mp3 = cut_audio(source_mp3, work_dir / "kesilen_parça.mp3", start_sec=1.0, end_sec=3.0, output_format="mp3")
    out_wav = cut_audio(source_mp3, work_dir / "kesilen_parça.wav", start_sec=0.5, end_sec=2.0, output_format="wav")

    assert out_mp3.exists() and out_mp3.suffix == ".mp3"
    assert out_wav.exists() and out_wav.suffix == ".wav"
    assert abs(probe_media(out_mp3).duration - 2.0) < 0.25
    assert abs(probe_media(out_wav).duration - 1.5) < 0.25

    # Çoklu ses birleştirme (2.0 sn + 1.5 sn = ~3.5 sn)
    merged_mp3 = merge_audio_files(
        [out_mp3, out_wav],
        work_dir / "coklu_birlesik_ses.mp3",
        output_format="mp3",
    )
    assert merged_mp3.exists()
    assert abs(probe_media(merged_mp3).duration - 3.5) < 0.35


def test_video_cutter_cut_split_and_remove_ranges(tmp_path: Path) -> None:
    """Video kesicinin kesme (VID-01), bölme (VID-02) ve aralık atıp birleştirme (VID-03) işlevlerini doğrular."""
    work_dir = tmp_path / "Video İşlemleri ŞĞÜÇİÖ"
    source_video = _create_sample_video(work_dir / "kaynak klip.mp4", duration=6.0)

    # VID-01: Hassas kesim
    cut_precise = cut_video_range(
        source_video,
        work_dir / "hassas_kesim.mp4",
        start_sec=1.0,
        end_sec=3.5,
        fast_copy=False,
    )
    assert cut_precise.exists()
    assert abs(probe_media(cut_precise).duration - 2.5) < 0.3

    # VID-01: Hızlı kesim (kopyalama)
    cut_fast = cut_video_range(
        source_video,
        work_dir / "hızlı_kesim.mp4",
        start_sec=0.0,
        end_sec=3.0,
        fast_copy=True,
    )
    assert cut_fast.exists()
    assert probe_media(cut_fast).duration > 1.0

    # VID-02: Belirli saniyede ikiye bölme
    part1, part2 = split_video_at(
        source_video,
        work_dir / "bölüm_1.mp4",
        work_dir / "bölüm_2.mp4",
        split_sec=2.5,
        fast_copy=False,
    )
    assert part1.exists() and part2.exists()
    assert abs(probe_media(part1).duration - 2.5) < 0.3
    assert abs(probe_media(part2).duration - 3.5) < 0.3

    # VID-03: Seçilen aralıkları at, kalanları birleştir (6 sn'den 1..2 ve 3.5..4.5 atılırsa 4 sn kalır)
    kept = compute_kept_segments(6.0, [(1.0, 2.0), (3.5, 4.5)])
    assert kept == [(0.0, 1.0), (2.0, 3.5), (4.5, 6.0)]

    merged = remove_ranges_and_merge(
        source_video,
        work_dir / "birleşik_çıktı.mp4",
        remove_ranges=[(1.0, 2.0), (3.5, 4.5)],
    )
    assert merged.exists()
    assert abs(probe_media(merged).duration - 4.0) < 0.35

    # Çoklu video birleştirme (part1 ~2.5 sn + cut_precise ~2.5 sn = ~5.0 sn)
    multi_merged = merge_video_files(
        [part1, cut_precise],
        work_dir / "coklu_video_birlesik.mp4",
    )
    assert multi_merged.exists()
    assert abs(probe_media(multi_merged).duration - 5.0) < 0.45
