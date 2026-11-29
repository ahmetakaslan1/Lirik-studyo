"""Stüdyo proje veri sınıfları ve `project.json` (schema_version: 1) modeli (02_MIMARI.md bölüm 7).

Görsel/video katmanı, müzik katmanı, altyazı katmanı ve dinamik altyazı stillerini
tutar; ayrıca "Süreleri şarkıya oranla" (STU-05) hesaplamasını yapar.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from lirik_studio.formats.ass import SubtitleStyle

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm"}
PRESET_PREFIX = "preset://"
PROCEDURAL_PRESETS: dict[str, dict[str, str]] = {
    "preset://aurora_night": {
        "title": "🌌 Gece Işıltısı (Koyu Mavi & Mor)",
        "c0": "0x0B1120",
        "c1": "0x1E3A8A",
        "c2": "0x6D28D9",
        "type": "spiral",
        "speed": "0.018",
    },
    "preset://sunset_warm": {
        "title": "🔥 Gün Batımı Akışı (Amber & Bordo)",
        "c0": "0x1F1020",
        "c1": "0x9A3412",
        "c2": "0xE11D48",
        "type": "radial",
        "speed": "0.016",
    },
    "preset://ocean_wave": {
        "title": "🌊 Sakin Okyanus Dalgası (Turkuaz)",
        "c0": "0x042F2E",
        "c1": "0x0369A1",
        "c2": "0x0D9488",
        "type": "circular",
        "speed": "0.015",
    },
    "preset://cosmic_nebula": {
        "title": "✨ Kozmik Nebula (Zümrüt & Lacivert)",
        "c0": "0x090D16",
        "c1": "0x065F46",
        "c2": "0x4338CA",
        "type": "linear",
        "speed": "0.020",
    },
    "preset://minimal_solid": {
        "title": "⬛ Sade Arka Plan Rengi (Düz Tuval)",
        "c0": "0x000000",
        "c1": "0x000000",
        "c2": "0x000000",
        "type": "solid",
        "speed": "0",
    },
}
RESOLUTION_PRESETS: dict[str, tuple[int, int]] = {
    "720p": (1280, 720),
    "1080p": (1920, 1080),
    "4K": (3840, 2160),
}


@dataclass
class ProjectSettings:
    resolution: list[int] = field(default_factory=lambda: [1920, 1080])
    fps: int = 30
    background_color: str = "#000000"
    fill_mode: str = "contain"  # "contain" (Tam Sığdır) | "cover" (Kenarsız Doldur / Kırp)


@dataclass
class AssetItem:
    id: str
    type: str  # "image" | "video" | "audio" | "subtitle"
    path: str


@dataclass
class TransitionSpec:
    type: str = "fade"
    duration: float = 1.0


@dataclass
class VisualClip:
    id: str
    asset_id: str
    duration: float = 5.0
    trim_in: float = 0.0
    zoom: bool = False
    muted: bool = True
    transition_out: TransitionSpec | None = field(default_factory=lambda: TransitionSpec("fade", 1.0))


@dataclass
class AudioClip:
    id: str
    asset_id: str
    start: float = 0.0
    trim_in: float = 0.0
    duration: float | None = None
    volume: float = 1.0
    fade_in: float = 0.0
    fade_out: float = 0.0


@dataclass
class SubtitleClip:
    id: str
    asset_id: str
    style_id: str = "default"
    offset: float = 0.0


@dataclass
class ProjectTracks:
    visual: list[VisualClip] = field(default_factory=list)
    audio: list[AudioClip] = field(default_factory=list)
    subtitle: list[SubtitleClip] = field(default_factory=list)


@dataclass
class StudioProject:
    """`project.json` kök veri modeli (schema_version: 1)."""

    schema_version: int = 1
    name: str = "Yeni Proje"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    settings: ProjectSettings = field(default_factory=ProjectSettings)
    assets: list[AssetItem] = field(default_factory=list)
    tracks: ProjectTracks = field(default_factory=ProjectTracks)
    subtitle_styles: list[SubtitleStyle] = field(default_factory=lambda: [SubtitleStyle()])

    def get_asset(self, asset_id: str) -> AssetItem | None:
        for item in self.assets:
            if item.id == asset_id:
                return item
        return None

    def _next_id(self, prefix: str, existing_ids: set[str]) -> str:
        idx = 1
        while f"{prefix}{idx}" in existing_ids:
            idx += 1
        return f"{prefix}{idx}"

    def _get_or_create_asset(self, file_path: Path | str, asset_type: str) -> AssetItem:
        raw_str = str(file_path)
        if asset_type == "preset" or raw_str.startswith(PRESET_PREFIX):
            norm_path = raw_str
            asset_type = "preset"
        else:
            norm_path = Path(file_path).resolve().as_posix()
        for existing in self.assets:
            if existing.path == norm_path and existing.type == asset_type:
                return existing
        new_id = self._next_id("a", {a.id for a in self.assets})
        asset = AssetItem(id=new_id, type=asset_type, path=norm_path)
        self.assets.append(asset)
        return asset

    def add_visual_clip(
        self,
        file_path: Path | str,
        duration: float = 5.0,
        trim_in: float = 0.0,
        zoom: bool = False,
        muted: bool = True,
        transition_type: str = "fade",
        transition_duration: float = 1.0,
        insert_index: int | None = None,
    ) -> VisualClip:
        """Görsel, video veya hazır hareketli sahneyi varlıklara ve görsel katmanına ekler (STU-01)."""
        raw_str = str(file_path)
        if raw_str.startswith(PRESET_PREFIX):
            asset_type = "preset"
            asset = self._get_or_create_asset(raw_str, "preset")
        else:
            p = Path(file_path)
            ext = p.suffix.lower()
            asset_type = "video" if ext in VIDEO_EXTENSIONS else "image"
            asset = self._get_or_create_asset(p, asset_type)
        clip_id = self._next_id("v", {c.id for c in self.tracks.visual})
        trans = (
            TransitionSpec(type=transition_type, duration=max(0.0, transition_duration))
            if transition_type and transition_type != "none" and transition_duration > 0
            else None
        )
        clip = VisualClip(
            id=clip_id,
            asset_id=asset.id,
            duration=round(max(0.5, duration), 2),
            trim_in=round(max(0.0, trim_in), 2),
            zoom=bool(zoom and asset_type == "image"),
            muted=bool(muted),
            transition_out=trans,
        )
        if insert_index is not None and 0 <= insert_index <= len(self.tracks.visual):
            self.tracks.visual.insert(insert_index, clip)
        else:
            self.tracks.visual.append(clip)
        return clip

    def set_audio_track(
        self,
        file_path: Path,
        trim_in: float = 0.0,
        duration: float | None = None,
        volume: float = 1.0,
    ) -> AudioClip:
        """Müzik katmanındaki tek müzik dosyasını ayarlar (STU-02)."""
        asset = self._get_or_create_asset(file_path, "audio")
        clip = AudioClip(
            id="m1",
            asset_id=asset.id,
            start=0.0,
            trim_in=round(max(0.0, trim_in), 2),
            duration=round(duration, 2) if duration is not None else None,
            volume=round(max(0.0, volume), 2),
        )
        self.tracks.audio = [clip]
        return clip

    def set_subtitle_track(
        self,
        file_path: Path,
        offset: float = 0.0,
        style: SubtitleStyle | None = None,
    ) -> SubtitleClip:
        """Altyazı katmanındaki altyazı dosyasını ve stilini ayarlar (STU-03)."""
        asset = self._get_or_create_asset(file_path, "subtitle")
        if style is not None:
            self.subtitle_styles = [style]
        elif not self.subtitle_styles:
            self.subtitle_styles = [SubtitleStyle()]
        clip = SubtitleClip(
            id="s1",
            asset_id=asset.id,
            style_id=self.subtitle_styles[0].id,
            offset=round(offset, 2),
        )
        self.tracks.subtitle = [clip]
        return clip

    def total_visual_duration(self) -> float:
        """Geçiş örtüşmelerini düşerek görsel katmanının net toplam süresini hesaplar."""
        if not self.tracks.visual:
            return 0.0
        total = sum(c.duration for c in self.tracks.visual)
        for idx in range(len(self.tracks.visual) - 1):
            clip = self.tracks.visual[idx]
            next_clip = self.tracks.visual[idx + 1]
            if clip.transition_out and clip.transition_out.type != "none" and clip.transition_out.duration > 0:
                eff_t = min(clip.transition_out.duration, clip.duration * 0.45, next_clip.duration * 0.45)
                total -= eff_t
        return round(max(0.0, total), 2)

    def distribute_visual_durations_to_target(self, target_duration: float) -> None:
        """Görsel kliplerin sürelerini toplam net süre `target_duration` olacak biçimde dağıtır (STU-05)."""
        if not self.tracks.visual or target_duration <= 0.5:
            return
        count = len(self.tracks.visual)
        # Komşu klipler arası geçişlerde kısalan toplam süreyi telafi et
        transition_loss = 0.0
        for idx in range(count - 1):
            tr = self.tracks.visual[idx].transition_out
            if tr and tr.type != "none" and tr.duration > 0:
                transition_loss += tr.duration

        gross_needed = target_duration + transition_loss
        per_clip = round(max(1.0, gross_needed / count), 2)
        for clip in self.tracks.visual:
            clip.duration = per_clip

        # Son klibin süresini yuvarlama farkı kalmayacak biçimde ince ayarla
        diff = round(target_duration - self.total_visual_duration(), 2)
        if abs(diff) > 0.01:
            self.tracks.visual[-1].duration = round(max(1.0, self.tracks.visual[-1].duration + diff), 2)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> StudioProject:
        settings_raw = data.get("settings") or {}
        settings = ProjectSettings(
            resolution=list(settings_raw.get("resolution", [1920, 1080])),
            fps=int(settings_raw.get("fps", 30)),
            background_color=str(settings_raw.get("background_color", "#000000")),
            fill_mode=str(settings_raw.get("fill_mode", "contain")),
        )
        assets = [
            AssetItem(id=str(a["id"]), type=str(a["type"]), path=str(a["path"]))
            for a in (data.get("assets") or [])
        ]
        tracks_raw = data.get("tracks") or {}
        visual_clips: list[VisualClip] = []
        for vc in tracks_raw.get("visual") or []:
            tr_raw = vc.get("transition_out")
            tr = (
                TransitionSpec(type=str(tr_raw.get("type", "fade")), duration=float(tr_raw.get("duration", 1.0)))
                if isinstance(tr_raw, dict)
                else None
            )
            visual_clips.append(
                VisualClip(
                    id=str(vc["id"]),
                    asset_id=str(vc["asset_id"]),
                    duration=float(vc.get("duration", 5.0)),
                    trim_in=float(vc.get("trim_in", 0.0)),
                    zoom=bool(vc.get("zoom", False)),
                    muted=bool(vc.get("muted", True)),
                    transition_out=tr,
                )
            )
        audio_clips = [
            AudioClip(
                id=str(ac["id"]),
                asset_id=str(ac["asset_id"]),
                start=float(ac.get("start", 0.0)),
                trim_in=float(ac.get("trim_in", 0.0)),
                duration=float(ac["duration"]) if ac.get("duration") is not None else None,
                volume=float(ac.get("volume", 1.0)),
                fade_in=float(ac.get("fade_in", 0.0)),
                fade_out=float(ac.get("fade_out", 0.0)),
            )
            for ac in (tracks_raw.get("audio") or [])
        ]
        sub_clips = [
            SubtitleClip(
                id=str(sc["id"]),
                asset_id=str(sc["asset_id"]),
                style_id=str(sc.get("style_id", "default")),
                offset=float(sc.get("offset", 0.0)),
            )
            for sc in (tracks_raw.get("subtitle") or [])
        ]
        styles = [SubtitleStyle.from_dict(st) for st in (data.get("subtitle_styles") or [])] or [SubtitleStyle()]

        return cls(
            schema_version=int(data.get("schema_version", 1)),
            name=str(data.get("name", "Örnek Proje")),
            created_at=str(data.get("created_at", datetime.now().isoformat(timespec="seconds"))),
            settings=settings,
            assets=assets,
            tracks=ProjectTracks(visual=visual_clips, audio=audio_clips, subtitle=sub_clips),
            subtitle_styles=styles,
        )
