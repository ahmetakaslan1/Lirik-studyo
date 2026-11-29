"""Çok Kanallı Stüdyo projesinden tek `filter_complex` komutu üretip dışa aktaran modül (STU-01..08).

Kurallar (02_MIMARI.md bölüm 6 ve kullanıcı kararları):
- PySide6 bağımlılığı içermez.
- Tüm görsel/video klipler `scale` + `pad` (seçilebilir arka plan rengi) + `setsar=1` + `fps` + `format=yuv420p`
  ile normalize edilir. Görsellerde isteğe bağlı `zoompan` yavaş yakınlaştırma (STU-08) desteklenir.
- Klipler `xfade` zinciriyle birleştirilir; videoların kendi sesleri çıktıya karışmaz.
- Toplam süre **en uzun katmana (`max(görsel_süresi, müzik_süresi)`)** göre belirlenir:
  müzik görsellerden uzunsa, görseller bittikten sonra müziğin sonuna kadar seçili arka plan
  rengi (varsayılan siyah) devam eder; böylece müzik ve altyazı yarıda kesilmez.
- Önizleme hem **tam video (baştan sona)** hem de **10 sn hızlı test** modunu destekler.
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
from lirik_studio.formats.srt import SubtitleLine
from lirik_studio.modules.subtitles import load_subtitle_file
from lirik_studio.project.models import (
    PRESET_PREFIX,
    PROCEDURAL_PRESETS,
    AssetItem,
    StudioProject,
    VisualClip,
)


def _ffmpeg_pad_color(hex_color: str) -> str:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) >= 6:
        return f"0x{cleaned[:6].upper()}"
    return "0x000000"


def _video_has_audio_stream(file_path: Path) -> bool:
    try:
        return bool(probe_media(file_path).audio_codec)
    except Exception:  # noqa: BLE001
        return False


def _get_project_subtitle_duration(project: StudioProject) -> float:
    if not project.tracks.subtitle:
        return 0.0
    sub_clip = project.tracks.subtitle[0]
    sub_asset = project.get_asset(sub_clip.asset_id)
    if sub_asset is None or not Path(sub_asset.path).exists():
        return 0.0
    try:
        lines = load_subtitle_file(Path(sub_asset.path))
    except Exception:  # noqa: BLE001
        return 0.0
    if not lines:
        return 0.0
    return round(max(0.0, max(ln.end + sub_clip.offset for ln in lines)), 3)


def _build_preset_lavfi_expr(preset_key: str, width: int, height: int, fps: int, dur: float, bg_hex: str) -> str:
    spec = PROCEDURAL_PRESETS.get(preset_key)
    if spec is None or spec.get("type") == "solid":
        return f"color=c={bg_hex}:s={width}x{height}:r={fps}:d={dur:.3f}"
    return (
        f"gradients=s={width}x{height}:r={fps}:d={dur:.3f}:"
        f"c0={spec['c0']}:c1={spec['c1']}:c2={spec['c2']}:"
        f"nb_colors=3:speed={spec['speed']}:type={spec['type']}"
    )


def _resolve_clip_assets(project: StudioProject) -> list[tuple[VisualClip, AssetItem]]:
    if not project.tracks.visual:
        return []
    resolved: list[tuple[VisualClip, AssetItem]] = []
    for clip in project.tracks.visual:
        asset = project.get_asset(clip.asset_id)
        if asset is None:
            raise ValidationError(f"Klip varlığı bulunamadı: {clip.asset_id}")
        if asset.type == "preset" or asset.path.startswith(PRESET_PREFIX):
            resolved.append((clip, asset))
            continue
        p = Path(asset.path)
        if not p.exists():
            raise ValidationError(f"Klip dosyası diskte bulunamadı: {p.name}", detail=str(p))
        resolved.append((clip, asset))
    return resolved


def get_project_audio_duration(project: StudioProject) -> float:
    """Projedeki müzik katmanının kırpma sonrası net süresini döndürür (müzik yoksa 0.0)."""
    if not project.tracks.audio:
        return 0.0
    audio_clip = project.tracks.audio[0]
    audio_asset = project.get_asset(audio_clip.asset_id)
    if audio_asset is None:
        return 0.0
    audio_path = Path(audio_asset.path)
    if not audio_path.exists():
        return 0.0
    try:
        raw_dur = probe_media(audio_path).duration
    except Exception:  # noqa: BLE001
        return 0.0
    effective = max(0.0, raw_dur - max(0.0, audio_clip.trim_in))
    if audio_clip.duration is not None and audio_clip.duration > 0:
        effective = min(effective, audio_clip.duration)
    return round(effective, 3)


def build_studio_ffmpeg_args(
    project: StudioProject,
    width: int,
    height: int,
    fps: int,
    max_duration: float | None = None,
    has_ass_in_workdir: bool = False,
    is_preview: bool = False,
) -> tuple[list[str], float]:
    """Proje modelinden FFmpeg argüman listesini ve beklenen çıktı süresini üretir."""
    clip_pairs = _resolve_clip_assets(project)
    bg_hex = _ffmpeg_pad_color(project.settings.background_color)
    music_net_dur = get_project_audio_duration(project)
    sub_net_dur = _get_project_subtitle_duration(project)

    if not clip_pairs and music_net_dur <= 0 and sub_net_dur <= 0:
        raise ValidationError(
            "Stüdyo sahnesi boş; en az bir görsel, video, müzik veya altyazı eklemelisiniz."
        )

    input_args: list[str] = []
    filter_parts: list[str] = []
    active_pairs: list[tuple[VisualClip, AssetItem, float]] = []

    if not clip_pairs:
        # Görsel/video olmadan yalnızca müzik ve/veya altyazı varsa seçili arka plan renginde temiz tuval üret
        target_full_dur = max(music_net_dur, sub_net_dur, 1.0)
        if max_duration is not None:
            target_full_dur = min(target_full_dur, max_duration)
        final_duration = round(max(1.0, target_full_dur), 3)
        filter_parts.append(
            f"color=c={bg_hex}:s={width}x{height}:r={fps}:d={final_duration:.3f},"
            f"setsar=1,format=yuv420p,setpts=PTS-STARTPTS[vbase]"
        )
        prev_label = "vbase"
    else:
        # Klipleri hazırla (max_duration sınır varsa yalnızca o süreye yetecek klipleri al)
        accum = 0.0
        for clip, asset in clip_pairs:
            dur = max(0.5, float(clip.duration))
            if max_duration is not None and accum >= max_duration + 2.0:
                break
            active_pairs.append((clip, asset, dur))
            accum += dur

        for idx, (clip, asset, dur) in enumerate(active_pairs):
            if asset.type == "preset" or asset.path.startswith(PRESET_PREFIX):
                lavfi_expr = _build_preset_lavfi_expr(asset.path, width, height, fps, dur, bg_hex)
                input_args.extend(["-f", "lavfi", "-i", lavfi_expr])
                filter_parts.append(f"[{idx}:v]setsar=1,format=yuv420p,setpts=PTS-STARTPTS[v{idx}]")
                continue

            file_str = str(Path(asset.path).resolve())
            if asset.type == "image":
                input_args.extend(["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", file_str])
            else:
                if clip.trim_in > 0:
                    input_args.extend(["-ss", f"{clip.trim_in:.3f}"])
                input_args.extend(["-t", f"{dur:.3f}", "-i", file_str])

            base_norm = (
                f"[{idx}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color={bg_hex},setsar=1"
            )
            if asset.type == "image" and clip.zoom:
                filter_parts.append(
                    f"{base_norm},"
                    f"zoompan=z='min(zoom+0.0007,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                    f"d=1:s={width}x{height}:fps={fps},setsar=1,format=yuv420p,setpts=PTS-STARTPTS[v{idx}]"
                )
            else:
                filter_parts.append(
                    f"{base_norm},fps={fps},format=yuv420p,setpts=PTS-STARTPTS[v{idx}]"
                )

        # Klipleri xfade veya concat zinciriyle birleştir
        prev_label = "v0"
        visual_net_duration = active_pairs[0][2]

        for idx in range(1, len(active_pairs)):
            prev_clip, _, prev_dur = active_pairs[idx - 1]
            _, _, cur_dur = active_pairs[idx]
            tr = prev_clip.transition_out
            out_label = f"vx{idx}"

            if tr and tr.type and tr.type != "none" and tr.duration > 0:
                eff_tr_dur = round(min(tr.duration, prev_dur * 0.45, cur_dur * 0.45), 3)
                offset = round(max(0.05, visual_net_duration - eff_tr_dur), 3)
                filter_parts.append(
                    f"[{prev_label}][v{idx}]xfade=transition={tr.type}:"
                    f"duration={eff_tr_dur:.3f}:offset={offset:.3f}[{out_label}]"
                )
                visual_net_duration = round(visual_net_duration + cur_dur - eff_tr_dur, 3)
            else:
                filter_parts.append(f"[{prev_label}][v{idx}]concat=n=2:v=1:a=0[{out_label}]")
                visual_net_duration = round(visual_net_duration + cur_dur, 3)

            prev_label = out_label

        # Müzik süresi görsellerden uzunsa, görseller bittikten sonra arka plan rengiyle (siyah) uzat
        target_full_dur = max(visual_net_duration, music_net_dur)
        if max_duration is not None:
            target_full_dur = min(target_full_dur, max_duration)

        if target_full_dur > visual_net_duration + 0.08:
            gap_dur = round(target_full_dur - visual_net_duration, 3)
            filter_parts.append(
                f"color=c={bg_hex}:s={width}x{height}:r={fps}:d={gap_dur:.3f},"
                f"setsar=1,format=yuv420p,setpts=PTS-STARTPTS[vbgpad]"
            )
            filter_parts.append(f"[{prev_label}][vbgpad]concat=n=2:v=1:a=0[vpadded]")
            prev_label = "vpadded"

        final_duration = round(target_full_dur, 3)

    # Altyazı varsa görüntü zincirinin en sonuna ass filtresi ekle
    if has_ass_in_workdir:
        filter_parts.append(f"[{prev_label}]ass=sub.ass:fontsdir=fonts[vfinal]")
        video_map = "[vfinal]"
    else:
        video_map = f"[{prev_label}]"

    # Ses yönetimi:
    # 1) Klipler içinde sesi açık (muted=False) ve ses akışı bulunan video klip var mı kontrol et
    clip_has_active_audio: list[bool] = []
    for clip, asset, _dur in active_pairs:
        has_aud = (
            asset.type == "video"
            and not getattr(clip, "muted", True)
            and _video_has_audio_stream(Path(asset.path))
        )
        clip_has_active_audio.append(has_aud)

    any_unmuted_video = any(clip_has_active_audio)
    clip_audio_label: str | None = None

    if any_unmuted_video:
        for idx, (_clip, _asset, dur) in enumerate(active_pairs):
            if clip_has_active_audio[idx]:
                filter_parts.append(
                    f"[{idx}:a]apad=whole_dur={dur:.3f},atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,"
                    f"aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[ca{idx}]"
                )
            else:
                filter_parts.append(
                    f"anullsrc=channel_layout=stereo:sample_rate=44100:d={dur:.3f},"
                    f"aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[ca{idx}]"
                )

        prev_a_label = "ca0"
        for idx in range(1, len(active_pairs)):
            prev_clip, _, prev_dur = active_pairs[idx - 1]
            _, _, cur_dur = active_pairs[idx]
            tr = prev_clip.transition_out
            out_a_label = f"cax{idx}"
            if tr and tr.type and tr.type != "none" and tr.duration > 0:
                eff_tr_dur = round(min(tr.duration, prev_dur * 0.45, cur_dur * 0.45), 3)
                filter_parts.append(
                    f"[{prev_a_label}][ca{idx}]acrossfade=d={eff_tr_dur:.3f}:c1=tri:c2=tri[{out_a_label}]"
                )
            else:
                filter_parts.append(f"[{prev_a_label}][ca{idx}]concat=n=2:v=0:a=1[{out_a_label}]")
            prev_a_label = out_a_label

        clip_audio_label = prev_a_label

    # 2) Müzik katmanı varsa hazırla, açıksa video sesiyle miksle
    music_audio_label: str | None = None
    if project.tracks.audio:
        audio_clip = project.tracks.audio[0]
        audio_asset = project.get_asset(audio_clip.asset_id)
        if audio_asset and Path(audio_asset.path).exists():
            audio_idx = len(active_pairs)
            input_args.extend(["-i", str(Path(audio_asset.path).resolve())])
            trim_start = max(0.0, audio_clip.trim_in)
            clip_max_dur = (
                min(final_duration, audio_clip.duration)
                if audio_clip.duration and audio_clip.duration > 0
                else final_duration
            )
            vol = max(0.0, audio_clip.volume)
            filter_parts.append(
                f"[{audio_idx}:a]atrim=start={trim_start:.3f}:duration={clip_max_dur:.3f},"
                f"asetpts=PTS-STARTPTS,volume={vol:.2f}[amusic]"
            )
            music_audio_label = "amusic"

    audio_map_args: list[str] = ["-an"]
    if clip_audio_label and music_audio_label:
        filter_parts.append(
            f"[{clip_audio_label}][{music_audio_label}]"
            f"amix=inputs=2:duration=longest:dropout_transition=0:normalize=0[aout]"
        )
        audio_map_args = ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
    elif clip_audio_label:
        audio_map_args = ["-map", f"[{clip_audio_label}]", "-c:a", "aac", "-b:a", "192k"]
    elif music_audio_label:
        audio_map_args = ["-map", f"[{music_audio_label}]", "-c:a", "aac", "-b:a", "192k"]

    if is_preview:
        video_enc = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p"]
    else:
        try:
            cfg = load_app_config()
            prefer_nvenc = cfg.ffmpeg.prefer_nvenc
            crf = cfg.ffmpeg.video_crf
        except Exception:  # noqa: BLE001
            prefer_nvenc = True
            crf = 18
        video_enc = get_video_encoder_args(prefer_nvenc=prefer_nvenc, crf=crf)

    args = [
        *input_args,
        "-filter_complex", ";".join(filter_parts),
        "-map", video_map,
        *video_enc,
        *audio_map_args,
        "-movflags", "+faststart",
        "-t", f"{final_duration:.3f}",
    ]
    return args, final_duration


def _prepare_studio_ass_workdir(
    work_dir: Path,
    project: StudioProject,
    width: int,
    height: int,
    extra_fonts: list[Path] | None = None,
) -> bool:
    if not project.tracks.subtitle:
        return False
    sub_clip = project.tracks.subtitle[0]
    sub_asset = project.get_asset(sub_clip.asset_id)
    if sub_asset is None or not Path(sub_asset.path).exists():
        return False

    raw_lines = load_subtitle_file(Path(sub_asset.path))
    if not raw_lines:
        return False

    shifted = [
        SubtitleLine(
            start=max(0.0, round(ln.start + sub_clip.offset, 3)),
            end=max(0.05, round(ln.end + sub_clip.offset, 3)),
            text=ln.text,
        )
        for ln in raw_lines
        if ln.end + sub_clip.offset > 0
    ]
    if not shifted:
        return False

    style = project.subtitle_styles[0] if project.subtitle_styles else SubtitleStyle()
    fonts_dir = work_dir / "fonts"
    fonts_dir.mkdir(parents=True, exist_ok=True)
    if FONTS_DIR.exists():
        for fp in FONTS_DIR.glob("*.[to]tf"):
            shutil.copy2(fp, fonts_dir / fp.name)
    for extra in extra_fonts or []:
        if extra.exists() and extra.suffix.lower() in {".ttf", ".otf"}:
            shutil.copy2(extra, fonts_dir / extra.name)

    # Ön izleme (640x360), 720p, 1080p ve 4K çıktılarında yazı tipi boyutunun orantısal olarak
    # birebir aynı görünmesi için sanal ASS çözünürlüğünü 1080p tabanlı sabitle.
    canonical_res_y = 1080
    canonical_res_x = max(640, int(round(canonical_res_y * width / max(1, height))))
    write_ass_file(
        work_dir / "sub.ass",
        shifted,
        style,
        play_res_x=canonical_res_x,
        play_res_y=canonical_res_y,
    )
    return True


def export_studio_project(
    project: StudioProject,
    output_path: Path,
    resolution_override: tuple[int, int] | None = None,
    extra_fonts: list[Path] | None = None,
    progress_callback: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
) -> Path:
    """Stüdyo projesini filigransız tam video olarak dışa aktarır (STU-07)."""
    res = resolution_override or (project.settings.resolution[0], project.settings.resolution[1])
    width, height = int(res[0]), int(res[1])
    fps = int(project.settings.fps or 30)

    with tempfile.TemporaryDirectory(prefix="lirik_studio_exp_") as tmp:
        work = Path(tmp)
        has_ass = _prepare_studio_ass_workdir(work, project, width, height, extra_fonts)
        args, total_dur = build_studio_ffmpeg_args(
            project=project,
            width=width,
            height=height,
            fps=fps,
            max_duration=None,
            has_ass_in_workdir=has_ass,
            is_preview=False,
        )
        run_ffmpeg_command(
            args=args,
            output_path=output_path.resolve(),
            total_duration=total_dur,
            progress_callback=progress_callback,
            cancel_check=cancel_check,
            cwd=work,
        )
    return output_path


def render_studio_preview(
    project: StudioProject,
    output_path: Path,
    max_preview_seconds: float | None = None,
    extra_fonts: list[Path] | None = None,
    progress_callback: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
) -> Path:
    """Stüdyo projesinden 640x360 çözünürlüklü hızlı önizleme üretir.

    `max_preview_seconds=None` verildiğinde videonun tamamını (baştan sona) üretir;
    sayı verildiğinde (örn. 10.0) yalnızca o süre kadar hızlı önizleme üretir.
    """
    width, height = 640, 360
    fps = int(project.settings.fps or 30)

    with tempfile.TemporaryDirectory(prefix="lirik_studio_prev_") as tmp:
        work = Path(tmp)
        has_ass = _prepare_studio_ass_workdir(work, project, width, height, extra_fonts)
        args, total_dur = build_studio_ffmpeg_args(
            project=project,
            width=width,
            height=height,
            fps=fps,
            max_duration=max_preview_seconds,
            has_ass_in_workdir=has_ass,
            is_preview=True,
        )
        run_ffmpeg_command(
            args=args,
            output_path=output_path.resolve(),
            total_duration=total_dur,
            progress_callback=progress_callback,
            cancel_check=cancel_check,
            cwd=work,
        )
    return output_path
