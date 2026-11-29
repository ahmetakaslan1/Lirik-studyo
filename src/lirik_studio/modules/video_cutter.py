"""Video kesme, belirli saniyede ikiye bölme ve aralıkları atıp birleştirme modülü.

PySide6 bağımlılığı içermez (02_MIMARI.md bölüm 2). Hassas kesim (yeniden kodlama)
ve hızlı kesim (`-c copy`) seçeneklerini destekler (VID-01, VID-02, VID-03).
"""
from __future__ import annotations

from pathlib import Path

from lirik_studio.core.app_config import load_app_config
from lirik_studio.core.encoder_detection import get_video_encoder_args
from lirik_studio.core.errors import ValidationError
from lirik_studio.core.ffmpeg_probe import probe_media
from lirik_studio.core.ffmpeg_runner import CancelCheck, ProgressCallback, run_ffmpeg_command
from lirik_studio.modules.audio_cutter import validate_time_range


def _get_encoding_args(fast_copy: bool, has_audio: bool) -> list[str]:
    if fast_copy:
        return ["-c", "copy", "-movflags", "+faststart"]
    try:
        cfg = load_app_config()
        prefer_nvenc = cfg.ffmpeg.prefer_nvenc
        crf = cfg.ffmpeg.video_crf
    except Exception:  # noqa: BLE001
        prefer_nvenc = True
        crf = 18

    video_args = get_video_encoder_args(prefer_nvenc=prefer_nvenc, crf=crf)
    audio_args = ["-c:a", "aac", "-b:a", "192k"] if has_audio else ["-an"]
    return [*video_args, *audio_args, "-movflags", "+faststart"]


def cut_video_range(
    input_path: Path,
    output_path: Path,
    start_sec: float,
    end_sec: float,
    fast_copy: bool = False,
    progress_callback: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
) -> Path:
    """Videonun `[start_sec, end_sec]` aralığını kesip kaydeder (VID-01)."""
    if not input_path.exists():
        raise ValidationError("Kesilecek video dosyası bulunamadı.", detail=str(input_path))

    info = probe_media(input_path)
    valid_start, valid_end = validate_time_range(start_sec, end_sec, info.duration)
    clip_duration = valid_end - valid_start
    has_audio = info.audio_codec is not None

    if fast_copy:
        # Hızlı kopyalamada -ss girdiden önce verilir; anahtar kareye yuvarlanabilir
        args = [
            "-ss", f"{valid_start:.3f}",
            "-to", f"{valid_end:.3f}",
            "-i", str(input_path),
            *_get_encoding_args(fast_copy=True, has_audio=has_audio),
        ]
    else:
        # Hassas kesimde -i sonrasında veya yeniden kodlamayla tam kare kesimi yapılır
        args = [
            "-ss", f"{valid_start:.3f}",
            "-to", f"{valid_end:.3f}",
            "-i", str(input_path),
            *_get_encoding_args(fast_copy=False, has_audio=has_audio),
        ]

    run_ffmpeg_command(
        args=args,
        output_path=output_path,
        total_duration=clip_duration,
        progress_callback=progress_callback,
        cancel_check=cancel_check,
    )
    return output_path


def split_video_at(
    input_path: Path,
    part1_output_path: Path,
    part2_output_path: Path,
    split_sec: float,
    fast_copy: bool = False,
    progress_callback: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
) -> tuple[Path, Path]:
    """Videoyu `split_sec` saniyesinden iki ayrı dosyaya böler (VID-02)."""
    if not input_path.exists():
        raise ValidationError("Bölünecek video dosyası bulunamadı.", detail=str(input_path))

    info = probe_media(input_path)
    if info.duration <= 0.1:
        raise ValidationError("Video süresi ikiye bölmek için çok kısa.")
    if split_sec <= 0.05 or split_sec >= info.duration - 0.05:
        raise ValidationError(
            f"Bölme noktası 0.05 sn ile {info.duration - 0.05:.2f} sn arasında olmalıdır."
        )

    def _p1_progress(pct: int) -> None:
        if progress_callback is not None:
            progress_callback(int(pct * 0.5))

    def _p2_progress(pct: int) -> None:
        if progress_callback is not None:
            progress_callback(50 + int(pct * 0.5))

    cut_video_range(
        input_path=input_path,
        output_path=part1_output_path,
        start_sec=0.0,
        end_sec=split_sec,
        fast_copy=fast_copy,
        progress_callback=_p1_progress,
        cancel_check=cancel_check,
    )
    cut_video_range(
        input_path=input_path,
        output_path=part2_output_path,
        start_sec=split_sec,
        end_sec=info.duration,
        fast_copy=fast_copy,
        progress_callback=_p2_progress,
        cancel_check=cancel_check,
    )
    return part1_output_path, part2_output_path


def compute_kept_segments(
    total_duration: float,
    remove_ranges: list[tuple[float, float]],
) -> list[tuple[float, float]]:
    """Atılacak aralıkları toplam süreden çıkararak geriye kalan (tutulacak) aralıkları hesaplar."""
    if total_duration <= 0:
        raise ValidationError("Video süresi geçersiz.")
    if not remove_ranges:
        raise ValidationError("Atılacak en az bir zaman aralığı belirtmelisiniz.")

    normalized: list[tuple[float, float]] = []
    for start, end in remove_ranges:
        if start < 0 or end <= start:
            raise ValidationError(f"Geçersiz aralık: {start:.2f} - {end:.2f} sn.")
        clamped_s = max(0.0, min(start, total_duration))
        clamped_e = max(0.0, min(end, total_duration))
        if clamped_e - clamped_s >= 0.01:
            normalized.append((clamped_s, clamped_e))

    if not normalized:
        raise ValidationError("Atılacak aralıklar video süresi dışında kaldı.")

    normalized.sort(key=lambda item: item[0])
    merged_removes: list[tuple[float, float]] = [normalized[0]]
    for current_s, current_e in normalized[1:]:
        last_s, last_e = merged_removes[-1]
        if current_s <= last_e + 0.01:
            merged_removes[-1] = (last_s, max(last_e, current_e))
        else:
            merged_removes.append((current_s, current_e))

    kept: list[tuple[float, float]] = []
    cursor = 0.0
    for rem_s, rem_e in merged_removes:
        if rem_s - cursor >= 0.05:
            kept.append((round(cursor, 3), round(rem_s, 3)))
        cursor = max(cursor, rem_e)
    if total_duration - cursor >= 0.05:
        kept.append((round(cursor, 3), round(total_duration, 3)))

    if not kept:
        raise ValidationError(
            "Seçilen aralıklar tüm videoyu kapsıyor; geriye birleştirilecek kısım kalmadı."
        )
    return kept


def remove_ranges_and_merge(
    input_path: Path,
    output_path: Path,
    remove_ranges: list[tuple[float, float]],
    progress_callback: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
) -> Path:
    """Seçilen aralıkları videodan atar ve kalan kısımları tek dosyada birleştirir (VID-03)."""
    if not input_path.exists():
        raise ValidationError("İşlenecek video dosyası bulunamadı.", detail=str(input_path))

    info = probe_media(input_path)
    kept_segments = compute_kept_segments(info.duration, remove_ranges)
    total_kept_duration = sum(end - start for start, end in kept_segments)

    if len(kept_segments) == 1:
        start, end = kept_segments[0]
        return cut_video_range(
            input_path=input_path,
            output_path=output_path,
            start_sec=start,
            end_sec=end,
            fast_copy=False,
            progress_callback=progress_callback,
            cancel_check=cancel_check,
        )

    has_audio = info.audio_codec is not None
    filter_parts: list[str] = []
    concat_inputs: list[str] = []

    for idx, (seg_start, seg_end) in enumerate(kept_segments):
        filter_parts.append(
            f"[0:v]trim=start={seg_start:.3f}:end={seg_end:.3f},setpts=PTS-STARTPTS[v{idx}]"
        )
        concat_inputs.append(f"[v{idx}]")
        if has_audio:
            filter_parts.append(
                f"[0:a]atrim=start={seg_start:.3f}:end={seg_end:.3f},asetpts=PTS-STARTPTS[a{idx}]"
            )
            concat_inputs.append(f"[a{idx}]")

    count = len(kept_segments)
    if has_audio:
        filter_parts.append(
            f"{''.join(concat_inputs)}concat=n={count}:v=1:a=1[vout][aout]"
        )
        map_args = ["-map", "[vout]", "-map", "[aout]"]
    else:
        filter_parts.append(
            f"{''.join(concat_inputs)}concat=n={count}:v=1:a=0[vout]"
        )
        map_args = ["-map", "[vout]"]

    args = [
        "-i", str(input_path),
        "-filter_complex", ";".join(filter_parts),
        *map_args,
        *_get_encoding_args(fast_copy=False, has_audio=has_audio),
    ]

    run_ffmpeg_command(
        args=args,
        output_path=output_path,
        total_duration=total_kept_duration,
        progress_callback=progress_callback,
        cancel_check=cancel_check,
    )
    return output_path


def merge_video_files(
    input_paths: list[Path],
    output_path: Path,
    progress_callback: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
) -> Path:
    """Birden fazla video dosyasını verilen sırayla tek MP4 dosyasında birleştirir."""
    if len(input_paths) < 2:
        raise ValidationError("Birleştirmek için en az 2 video dosyası seçmelisiniz.")

    infos = []
    total_duration = 0.0
    for path in input_paths:
        if not path.exists():
            raise ValidationError(f"Video dosyası bulunamadı: {path.name}", detail=str(path))
        info = probe_media(path)
        if info.duration <= 0:
            raise ValidationError(f"Video süresi okunamadı: {path.name}")
        infos.append(info)
        total_duration += info.duration

    # İlk videonun çözünürlüğünü (yoksa 1920x1080) ve 30 fps'i hedef al
    target_w = infos[0].width or 1920
    target_h = infos[0].height or 1080
    # Çift sayı (yuv420p uyumu) garantisi
    target_w += target_w % 2
    target_h += target_h % 2
    target_fps = 30

    any_audio = any(inf.audio_codec is not None for inf in infos)
    input_args: list[str] = []
    filter_parts: list[str] = []
    concat_inputs: list[str] = []

    for idx, (path, info) in enumerate(zip(input_paths, infos)):
        input_args.extend(["-i", str(path)])
        filter_parts.append(
            f"[{idx}:v]scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
            f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:color=black,"
            f"setsar=1,fps={target_fps},format=yuv420p,setpts=PTS-STARTPTS[v{idx}]"
        )
        concat_inputs.append(f"[v{idx}]")

        if any_audio:
            if info.audio_codec is not None:
                filter_parts.append(
                    f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,"
                    f"asetpts=PTS-STARTPTS[a{idx}]"
                )
            else:
                # Sessiz klip varsa senkron bozulmasın diye süresi kadar sessiz kanal üret
                filter_parts.append(
                    f"anullsrc=channel_layout=stereo:sample_rate=44100:d={info.duration:.3f}[a{idx}]"
                )
            concat_inputs.append(f"[a{idx}]")

    count = len(input_paths)
    if any_audio:
        filter_parts.append(f"{''.join(concat_inputs)}concat=n={count}:v=1:a=1[vout][aout]")
        map_args = ["-map", "[vout]", "-map", "[aout]"]
    else:
        filter_parts.append(f"{''.join(concat_inputs)}concat=n={count}:v=1:a=0[vout]")
        map_args = ["-map", "[vout]"]

    args = [
        *input_args,
        "-filter_complex", ";".join(filter_parts),
        *map_args,
        *_get_encoding_args(fast_copy=False, has_audio=any_audio),
    ]
    run_ffmpeg_command(
        args=args,
        output_path=output_path,
        total_duration=total_duration,
        progress_callback=progress_callback,
        cancel_check=cancel_check,
    )
    return output_path

