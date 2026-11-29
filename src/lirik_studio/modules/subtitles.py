"""Altyazı gömme, 5 sn hızlı önizleme ve format dönüştürme modülü (ALT-01..04).

PySide6 bağımlılığı içermez. Windows'ta libass yol sorununu önlemek için ASS
dosyasını ve fontları geçici klasöre kısa adlarla kopyalayıp FFmpeg'i o klasörde
`cwd` ile çalıştırır (02_MIMARI.md bölüm 4).
"""
from __future__ import annotations

from pathlib import Path
import shutil
import tempfile

from lirik_studio.core.app_config import load_app_config
from lirik_studio.core.encoder_detection import get_video_encoder_args
from lirik_studio.core.errors import ValidationError
from lirik_studio.core.ffmpeg_probe import probe_media
from lirik_studio.core.ffmpeg_runner import CancelCheck, ProgressCallback, run_ffmpeg_command
from lirik_studio.core.paths import FONTS_DIR
from lirik_studio.formats.ass import SubtitleStyle, write_ass_file
from lirik_studio.formats.lrc import read_lrc_file, write_lrc_file
from lirik_studio.formats.srt import SubtitleLine, read_srt_file, write_srt_file
from lirik_studio.formats.vtt import read_vtt_file, write_vtt_file

SUPPORTED_SUBTITLE_EXTS = {".srt", ".lrc", ".vtt"}
BUILTIN_FONT_FAMILIES = ["Noto Sans", "Noto Sans JP", "Noto Sans Arabic"]


def load_subtitle_file(path: Path) -> list[SubtitleLine]:
    """`.srt`, `.lrc` veya `.vtt` dosyasını okuyup ortak `SubtitleLine` listesi döndürür."""
    if not path.exists():
        raise ValidationError("Altyazı dosyası bulunamadı.", detail=str(path))
    ext = path.suffix.lower()
    if ext == ".srt":
        return read_srt_file(path)
    if ext == ".lrc":
        return read_lrc_file(path)
    if ext == ".vtt":
        return read_vtt_file(path)
    raise ValidationError(
        "Desteklenmeyen altyazı formatı. (Desteklenenler: .srt, .lrc, .vtt)",
        detail=f"Uzantı: {ext}",
    )


def save_subtitle_file(path: Path, lines: list[SubtitleLine], fmt: str | None = None) -> Path:
    """`SubtitleLine` listesini `.srt`, `.lrc` veya `.vtt` olarak kaydeder."""
    target_fmt = (fmt or path.suffix.lstrip(".") or "srt").lower()
    target_path = path.with_suffix(f".{target_fmt}")
    if target_fmt == "srt":
        return write_srt_file(target_path, lines)
    if target_fmt == "lrc":
        return write_lrc_file(target_path, lines)
    if target_fmt == "vtt":
        return write_vtt_file(target_path, lines)
    raise ValidationError(
        "Çıktı altyazı formatı yalnızca 'srt', 'lrc' veya 'vtt' olabilir.",
        detail=f"Format: {target_fmt}",
    )


def convert_subtitle_file(input_path: Path, output_path: Path, output_format: str | None = None) -> Path:
    """Bir altyazı dosyasını (`.srt/.lrc/.vtt`) diğerine dönüştürür (ALT-01)."""
    lines = load_subtitle_file(input_path)
    return save_subtitle_file(output_path, lines, fmt=output_format)


def list_available_font_families(custom_font_files: list[Path] | None = None) -> list[str]:
    """`assets/fonts/` içindeki yerleşik fontları ve eklenen özel font adlarını döndürür."""
    families = list(BUILTIN_FONT_FAMILIES)
    for font_file in custom_font_files or []:
        stem = font_file.stem.replace("-Regular", "").replace("-Bold", "").strip()
        if stem and stem not in families:
            families.append(stem)
    return families


def _prepare_temp_ass_workspace(
    work_dir: Path,
    lines: list[SubtitleLine],
    style: SubtitleStyle,
    play_res_x: int,
    play_res_y: int,
    extra_fonts: list[Path] | None = None,
) -> Path:
    fonts_subdir = work_dir / "fonts"
    fonts_subdir.mkdir(parents=True, exist_ok=True)
    if FONTS_DIR.exists():
        for font_path in FONTS_DIR.glob("*.[to]tf"):
            shutil.copy2(font_path, fonts_subdir / font_path.name)
    for extra in extra_fonts or []:
        if extra.exists() and extra.suffix.lower() in {".ttf", ".otf"}:
            shutil.copy2(extra, fonts_subdir / extra.name)

    ass_path = work_dir / "sub.ass"
    # Farklı video çözünürlüklerinde (360p/720p/1080p/4K) yazı boyutunun orantılı kalması için 1080p tabanlı ölçekle
    canonical_y = 1080
    canonical_x = max(640, int(round(canonical_y * play_res_x / max(1, play_res_y))))
    write_ass_file(ass_path, lines, style, play_res_x=canonical_x, play_res_y=canonical_y)
    return ass_path


def burn_subtitles_to_video(
    video_path: Path,
    subtitle_lines: list[SubtitleLine],
    style: SubtitleStyle,
    output_path: Path,
    extra_fonts: list[Path] | None = None,
    progress_callback: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
) -> Path:
    """Altyazıyı verilen stille videoya kalıcı ve filigransız olarak gömer (ALT-03)."""
    if not video_path.exists():
        raise ValidationError("Altyazı gömülecek video dosyası bulunamadı.", detail=str(video_path))
    if not subtitle_lines:
        raise ValidationError("Altyazı dosyasında gömülecek satır bulunamadı.")

    info = probe_media(video_path)
    res_x = info.width or 1920
    res_y = info.height or 1080

    try:
        cfg = load_app_config()
        prefer_nvenc = cfg.ffmpeg.prefer_nvenc
        crf = cfg.ffmpeg.video_crf
    except Exception:  # noqa: BLE001
        prefer_nvenc = True
        crf = 18

    video_enc = get_video_encoder_args(prefer_nvenc=prefer_nvenc, crf=crf)
    audio_enc = ["-c:a", "aac", "-b:a", "192k"] if info.audio_codec else ["-an"]

    with tempfile.TemporaryDirectory(prefix="lirik_sub_burn_") as tmp:
        work = Path(tmp)
        _prepare_temp_ass_workspace(work, subtitle_lines, style, res_x, res_y, extra_fonts)

        args = [
            "-i", str(video_path.resolve()),
            "-vf", "ass=sub.ass:fontsdir=fonts",
            *video_enc,
            *audio_enc,
            "-movflags", "+faststart",
        ]
        run_ffmpeg_command(
            args=args,
            output_path=output_path.resolve(),
            total_duration=info.duration,
            progress_callback=progress_callback,
            cancel_check=cancel_check,
            cwd=work,
        )

    return output_path


def render_subtitle_preview(
    video_path: Path,
    subtitle_lines: list[SubtitleLine],
    style: SubtitleStyle,
    output_path: Path,
    preview_start_sec: float = 0.0,
    preview_duration_sec: float = 5.0,
    extra_fonts: list[Path] | None = None,
    progress_callback: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
) -> Path:
    """Seçilen saniyeden itibaren 5 sn'lik düşük çözünürlüklü (640x360) hızlı önizleme üretir (ALT-04)."""
    if not video_path.exists():
        raise ValidationError("Önizleme yapılacak video dosyası bulunamadı.", detail=str(video_path))

    info = probe_media(video_path)
    start_s = max(0.0, min(preview_start_sec, max(0.0, info.duration - 0.5)))
    dur_s = min(preview_duration_sec, max(1.0, info.duration - start_s))

    # Önizleme`start_s`'den başladığı için altyazı zamanlarını `start_s` kadar geri kaydır
    shifted_lines: list[SubtitleLine] = []
    for item in subtitle_lines:
        if item.end <= start_s or item.start >= start_s + dur_s:
            continue
        shifted_lines.append(
            SubtitleLine(
                start=max(0.0, round(item.start - start_s, 3)),
                end=min(dur_s, round(item.end - start_s, 3)),
                text=item.text,
            )
        )

    res_x = info.width or 1920
    res_y = info.height or 1080
    audio_enc = ["-c:a", "aac", "-b:a", "128k"] if info.audio_codec else ["-an"]

    with tempfile.TemporaryDirectory(prefix="lirik_sub_prev_") as tmp:
        work = Path(tmp)
        _prepare_temp_ass_workspace(work, shifted_lines, style, res_x, res_y, extra_fonts)

        args = [
            "-ss", f"{start_s:.3f}",
            "-t", f"{dur_s:.3f}",
            "-i", str(video_path.resolve()),
            "-vf", "ass=sub.ass:fontsdir=fonts,scale=640:360:force_original_aspect_ratio=decrease,pad=640:360:(ow-iw)/2:(oh-ih)/2",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "23",
            "-pix_fmt", "yuv420p",
            *audio_enc,
            "-movflags", "+faststart",
        ]
        run_ffmpeg_command(
            args=args,
            output_path=output_path.resolve(),
            total_duration=dur_s,
            progress_callback=progress_callback,
            cancel_check=cancel_check,
            cwd=work,
        )

    return output_path
