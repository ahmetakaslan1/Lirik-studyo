"""MP3 ve ses dosyalarını başlangıç/bitiş saniyesine göre kesen arayüzsüz modül.

PySide6 bağımlılığı içermez; doğrudan birim testleriyle veya arka plan iş
parçacığından (`job_runner`) çağrılarak çalıştırılabilir (SES-01).
"""
from __future__ import annotations

from pathlib import Path

from lirik_studio.core.errors import ValidationError
from lirik_studio.core.ffmpeg_probe import probe_media
from lirik_studio.core.ffmpeg_runner import CancelCheck, ProgressCallback, run_ffmpeg_command

SUPPORTED_INPUT_AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".flac"}
SUPPORTED_OUTPUT_AUDIO_FORMATS = {"mp3", "wav"}


def validate_time_range(start_sec: float, end_sec: float, total_duration: float) -> tuple[float, float]:
    """Başlangıç ve bitiş saniyelerinin geçerli ve medya süresi içinde olduğunu doğrular."""
    if start_sec < 0:
        raise ValidationError("Başlangıç zamanı 0 saniyeden küçük olamaz.")
    if end_sec <= start_sec:
        raise ValidationError("Bitiş zamanı, başlangıç zamanından büyük olmalıdır.")
    if total_duration > 0 and start_sec >= total_duration:
        raise ValidationError(
            f"Başlangıç zamanı ({start_sec:.2f} sn), medya süresinden ({total_duration:.2f} sn) küçük olmalıdır."
        )
    clamped_end = min(end_sec, total_duration) if total_duration > 0 else end_sec
    if clamped_end - start_sec < 0.05:
        raise ValidationError("Seçilen kesim aralığı çok kısa (en az 0.05 saniye olmalıdır).")
    return round(start_sec, 3), round(clamped_end, 3)


def cut_audio(
    input_path: Path,
    output_path: Path,
    start_sec: float,
    end_sec: float,
    output_format: str | None = None,
    progress_callback: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
) -> Path:
    """Ses dosyasının `[start_sec, end_sec]` aralığını kesip `mp3` veya `wav` olarak kaydeder."""
    if not input_path.exists():
        raise ValidationError("Kesilecek ses dosyası bulunamadı.", detail=str(input_path))

    ext = input_path.suffix.lower()
    if ext not in SUPPORTED_INPUT_AUDIO_EXTS:
        raise ValidationError(
            "Desteklenmeyen ses dosyası uzantısı. (Desteklenenler: mp3, wav, m4a, flac)",
            detail=f"Uzantı: {ext}",
        )

    fmt = (output_format or output_path.suffix.lstrip(".") or "mp3").lower()
    if fmt not in SUPPORTED_OUTPUT_AUDIO_FORMATS:
        raise ValidationError(
            "Çıktı formatı yalnızca 'mp3' veya 'wav' olabilir.",
            detail=f"Format: {fmt}",
        )

    target_path = output_path.with_suffix(f".{fmt}")
    media_info = probe_media(input_path)
    valid_start, valid_end = validate_time_range(start_sec, end_sec, media_info.duration)
    clip_duration = valid_end - valid_start

    codec_args = (
        ["-c:a", "libmp3lame", "-q:a", "2"]
        if fmt == "mp3"
        else ["-c:a", "pcm_s16le"]
    )

    args = [
        "-ss", f"{valid_start:.3f}",
        "-to", f"{valid_end:.3f}",
        "-i", str(input_path),
        "-vn",
        *codec_args,
    ]
    run_ffmpeg_command(
        args=args,
        output_path=target_path,
        total_duration=clip_duration,
        progress_callback=progress_callback,
        cancel_check=cancel_check,
    )
    return target_path


def merge_audio_files(
    input_paths: list[Path],
    output_path: Path,
    output_format: str | None = None,
    progress_callback: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
) -> Path:
    """Birden fazla ses dosyasını verilen sırayla tek bir ses dosyasında birleştirir."""
    if len(input_paths) < 2:
        raise ValidationError("Birleştirmek için en az 2 ses dosyası seçmelisiniz.")

    total_duration = 0.0
    for path in input_paths:
        if not path.exists():
            raise ValidationError(f"Ses dosyası bulunamadı: {path.name}", detail=str(path))
        if path.suffix.lower() not in SUPPORTED_INPUT_AUDIO_EXTS:
            raise ValidationError(
                f"Desteklenmeyen ses dosyası: {path.name}",
                detail=f"Uzantı: {path.suffix}",
            )
        info = probe_media(path)
        total_duration += max(0.0, info.duration)

    fmt = (output_format or output_path.suffix.lstrip(".") or "mp3").lower()
    if fmt not in SUPPORTED_OUTPUT_AUDIO_FORMATS:
        raise ValidationError(
            "Çıktı formatı yalnızca 'mp3' veya 'wav' olabilir.",
            detail=f"Format: {fmt}",
        )

    target_path = output_path.with_suffix(f".{fmt}")
    input_args: list[str] = []
    filter_parts: list[str] = []
    concat_inputs: list[str] = []

    for idx, path in enumerate(input_paths):
        input_args.extend(["-i", str(path)])
        # Farklı örnekleme hızı veya kanal sayısına sahip sesleri ortak biçime normalize et
        filter_parts.append(
            f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,"
            f"asetpts=PTS-STARTPTS[a{idx}]"
        )
        concat_inputs.append(f"[a{idx}]")

    count = len(input_paths)
    filter_parts.append(f"{''.join(concat_inputs)}concat=n={count}:v=0:a=1[aout]")

    codec_args = (
        ["-c:a", "libmp3lame", "-q:a", "2"]
        if fmt == "mp3"
        else ["-c:a", "pcm_s16le"]
    )

    args = [
        *input_args,
        "-filter_complex", ";".join(filter_parts),
        "-map", "[aout]",
        "-vn",
        *codec_args,
    ]
    run_ffmpeg_command(
        args=args,
        output_path=target_path,
        total_duration=total_duration,
        progress_callback=progress_callback,
        cancel_check=cancel_check,
    )
    return target_path

