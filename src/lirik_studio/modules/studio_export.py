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

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from lirik_studio.core.app_config import load_app_config
from lirik_studio.core.encoder_detection import get_video_encoder_args, is_nvenc_available
from lirik_studio.core.errors import ValidationError
from lirik_studio.core.ffmpeg_probe import probe_media
from lirik_studio.core.ffmpeg_runner import CancelCheck, ProgressCallback, run_ffmpeg_command
from lirik_studio.core.paths import FONTS_DIR, TEMP_DIR, ensure_runtime_dirs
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

            fill_mode = getattr(project.settings, "fill_mode", "contain")
            if fill_mode == "cover":
                base_norm = (
                    f"[{idx}:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
                    f"crop={width}:{height},setsar=1"
                )
            else:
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

    video_enc = _studio_video_encoder_args(is_preview)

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


STUDIO_CACHE_DIR = TEMP_DIR / "studio_cache"
MAX_STUDIO_CACHE_FILES = 4


def clear_studio_render_cache() -> None:
    """Oturum içi akıllı stüdyo önbelleğini temizler (uygulama kapanışında disk alanı tutmaz)."""
    if STUDIO_CACHE_DIR.exists():
        shutil.rmtree(STUDIO_CACHE_DIR, ignore_errors=True)


def _prune_studio_cache() -> None:
    if not STUDIO_CACHE_DIR.exists():
        return
    files = sorted(
        (p for p in STUDIO_CACHE_DIR.glob("base_*.mp4") if p.is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for stale in files[MAX_STUDIO_CACHE_FILES:]:
        try:
            stale.unlink(missing_ok=True)
        except OSError:
            pass


def _file_sig(path_str: str) -> str:
    if path_str.startswith(PRESET_PREFIX):
        return path_str
    p = Path(path_str)
    if not p.exists():
        return f"missing:{path_str}"
    st = p.stat()
    return f"{p.resolve().as_posix()}|{st.st_mtime_ns}|{st.st_size}"


def compute_studio_base_signature(
    project: StudioProject,
    width: int,
    height: int,
    fps: int,
    max_duration: float | None,
    is_preview: bool,
) -> str:
    """Altyazı stili ve metni hariç görsel+geçiş+müzik temel katmanı için benzersiz önbellek imzası üretir."""
    visual_items = []
    for clip in project.tracks.visual:
        asset = project.get_asset(clip.asset_id)
        a_sig = _file_sig(asset.path) if asset else clip.asset_id
        tr = clip.transition_out
        visual_items.append(
            {
                "asset": a_sig,
                "dur": round(float(clip.duration), 3),
                "trim": round(float(clip.trim_in), 3),
                "zoom": bool(clip.zoom),
                "muted": bool(getattr(clip, "muted", True)),
                "tr_type": tr.type if tr else "none",
                "tr_dur": round(float(tr.duration), 3) if tr else 0.0,
            }
        )
    audio_items = []
    for ac in project.tracks.audio:
        asset = project.get_asset(ac.asset_id)
        audio_items.append(
            {
                "asset": _file_sig(asset.path) if asset else ac.asset_id,
                "trim": round(float(ac.trim_in), 3),
                "dur": round(float(ac.duration), 3) if ac.duration else None,
                "vol": round(float(ac.volume), 3),
            }
        )
    payload = {
        "mode": "prev" if is_preview else "exp",
        "w": int(width),
        "h": int(height),
        "fps": int(fps),
        "bg": project.settings.background_color,
        "fill": getattr(project.settings, "fill_mode", "contain"),
        "max_d": round(float(max_duration), 3) if max_duration is not None else None,
        "empty_target_dur": (
            round(max(get_project_audio_duration(project), _get_project_subtitle_duration(project), 1.0), 3)
            if not project.tracks.visual
            else 0.0
        ),
        "visual": visual_items,
        "audio": audio_items,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


def _studio_video_encoder_args(is_preview: bool) -> list[str]:
    try:
        cfg = load_app_config()
        prefer_nvenc = cfg.ffmpeg.prefer_nvenc
        crf = cfg.ffmpeg.video_crf
    except Exception:  # noqa: BLE001
        prefer_nvenc = True
        crf = 18
    if is_preview:
        if prefer_nvenc and is_nvenc_available():
            return [
                "-c:v", "h264_nvenc",
                "-preset", "p1",
                "-rc", "vbr",
                "-cq", "26",
                "-b:v", "0",
                "-pix_fmt", "yuv420p",
            ]
        return ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p"]
    return get_video_encoder_args(prefer_nvenc=prefer_nvenc, crf=crf)


def _render_studio_with_stage_cache(
    project: StudioProject,
    output_path: Path,
    width: int,
    height: int,
    fps: int,
    max_duration: float | None,
    extra_fonts: list[Path] | None,
    is_preview: bool,
    progress_callback: ProgressCallback | None,
    cancel_check: CancelCheck | None,
) -> Path:
    """Altyazı dışındaki görsel+geçiş+müzik temelini oturum içinde önbellekler.

    Böylece yalnızca altyazı, font, renk veya konum değiştiğinde video/resim/müzik katmanı
    baştan işlenmez; yalnızca önbellekteki temel video üzerine güncel altyazı hızlıca basılır.
    """
    ensure_runtime_dirs()
    STUDIO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    sig = compute_studio_base_signature(project, width, height, fps, max_duration, is_preview)
    base_cache_path = STUDIO_CACHE_DIR / f"base_{sig}.mp4"

    with tempfile.TemporaryDirectory(prefix="lirik_studio_stage_") as tmp:
        work = Path(tmp)
        has_ass = _prepare_studio_ass_workdir(work, project, width, height, extra_fonts)
        stage1_needed = not (base_cache_path.exists() and base_cache_path.stat().st_size > 0)

        if stage1_needed:
            base_args, total_dur = build_studio_ffmpeg_args(
                project=project,
                width=width,
                height=height,
                fps=fps,
                max_duration=max_duration,
                has_ass_in_workdir=False,
                is_preview=is_preview,
            )

            def _stage1_cb(pct: int) -> None:
                if progress_callback is not None:
                    scaled = int(round(pct * 0.75)) if has_ass else pct
                    progress_callback(scaled)

            run_ffmpeg_command(
                args=base_args,
                output_path=base_cache_path.resolve(),
                total_duration=total_dur,
                progress_callback=_stage1_cb,
                cancel_check=cancel_check,
                cwd=work,
            )
            _prune_studio_cache()
        else:
            total_dur = max(
                project.total_visual_duration(),
                get_project_audio_duration(project),
                _get_project_subtitle_duration(project) if not project.tracks.visual else 0.0,
                1.0,
            )
            if max_duration is not None:
                total_dur = min(total_dur, max_duration)

        if has_ass:
            vid_enc = _studio_video_encoder_args(is_preview)
            has_audio = False
            try:
                has_audio = bool(probe_media(base_cache_path).audio_codec)
            except Exception:  # noqa: BLE001
                has_audio = False
            audio_args = ["-c:a", "copy"] if has_audio else ["-an"]

            def _stage2_cb(pct: int) -> None:
                if progress_callback is not None:
                    scaled = min(100, 75 + int(round(pct * 0.25))) if stage1_needed else pct
                    progress_callback(scaled)

            run_ffmpeg_command(
                args=[
                    "-i", str(base_cache_path.resolve()),
                    "-vf", "ass=sub.ass:fontsdir=fonts",
                    *vid_enc,
                    *audio_args,
                    "-movflags", "+faststart",
                ],
                output_path=output_path.resolve(),
                total_duration=total_dur,
                progress_callback=_stage2_cb,
                cancel_check=cancel_check,
                cwd=work,
            )
        else:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(base_cache_path, output_path)
            if progress_callback is not None:
                progress_callback(100)

    return output_path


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
    return _render_studio_with_stage_cache(
        project=project,
        output_path=output_path,
        width=width,
        height=height,
        fps=fps,
        max_duration=None,
        extra_fonts=extra_fonts,
        is_preview=False,
        progress_callback=progress_callback,
        cancel_check=cancel_check,
    )


PREVIEW_RESOLUTIONS: dict[int, tuple[int, int]] = {
    360: (640, 360),
    480: (854, 480),
    720: (1280, 720),
}


def render_studio_preview(
    project: StudioProject,
    output_path: Path,
    max_preview_seconds: float | None = None,
    extra_fonts: list[Path] | None = None,
    progress_callback: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
    preview_height: int = 360,
) -> Path:
    """Stüdyo projesinden hızlı önizleme (varsayılan `640x360`, isteğe bağlı `480p/720p`) üretir.

    `max_preview_seconds=None` verildiğinde videonun tamamını (baştan sona) üretir;
    sayı verildiğinde (örn. 10.0) yalnızca o süre kadar hızlı önizleme üretir.
    """
    width, height = PREVIEW_RESOLUTIONS.get(int(preview_height), (640, 360))
    fps = int(project.settings.fps or 30)
    return _render_studio_with_stage_cache(
        project=project,
        output_path=output_path,
        width=width,
        height=height,
        fps=fps,
        max_duration=max_preview_seconds,
        extra_fonts=extra_fonts,
        is_preview=True,
        progress_callback=progress_callback,
        cancel_check=cancel_check,
    )
