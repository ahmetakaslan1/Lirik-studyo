"""Stil (`SubtitleStyle`) ve satırlardan (`SubtitleLine`) ASS altyazı dosyası üretir.

Faz 0 Deney 2 bulgularına göre (02_MIMARI.md bölüm 5):
- `box_enabled=True` olduğunda `BorderStyle=3` kullanılır; `OutlineColour` ve `BackColour`
  kutu rengi ve saydamlığıyla (`&HAABBGGRR`) verilir.
- Konumlar: `bottom` -> 2, `middle` -> 5, `top` -> 8.
- Yumuşak giriş-çıkış: `{\\fad(fade_in_ms,fade_out_ms)}`.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from lirik_studio.formats.srt import SubtitleLine

POSITION_TO_ALIGNMENT = {
    "bottom": 2,
    "middle": 5,
    "top": 8,
}


@dataclass
class SubtitleStyle:
    """Dinamik (arayüzden değiştirilebilir) altyazı stil modeli (02_MIMARI.md bölüm 5 ve 7)."""

    id: str = "default"
    font_family: str = "Noto Sans"
    font_size: int = 48
    primary_color: str = "#FFFFFF"
    outline_color: str = "#000000"
    outline_width: int = 2
    shadow: int = 0
    box_enabled: bool = False
    box_color: str = "#00000080"  # #RRGGBBAA (AA=FF tam opak, AA=80 %50 yarı saydam)
    position: str = "bottom"      # "bottom" | "middle" | "top"
    margin_v: int = 60
    fade_in_ms: int = 200
    fade_out_ms: int = 200

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> SubtitleStyle:
        return cls(
            id=str(data.get("id", "default")),
            font_family=str(data.get("font_family", "Noto Sans")),
            font_size=int(data.get("font_size", 48)),
            primary_color=str(data.get("primary_color", "#FFFFFF")),
            outline_color=str(data.get("outline_color", "#000000")),
            outline_width=int(data.get("outline_width", 2)),
            shadow=int(data.get("shadow", 0)),
            box_enabled=bool(data.get("box_enabled", False)),
            box_color=str(data.get("box_color", "#00000080")),
            position=str(data.get("position", "bottom")),
            margin_v=int(data.get("margin_v", 60)),
            fade_in_ms=int(data.get("fade_in_ms", 200)),
            fade_out_ms=int(data.get("fade_out_ms", 200)),
        )


def hex_to_ass_color(hex_color: str, default_opacity_pct: int | None = None) -> str:
    """`#RRGGBB` veya `#RRGGBBAA` rengini ASS `&HAABBGGRR` biçimine çevirir.

    Not: Standart `#RRGGBBAA` içinde `AA=FF` tam opaktır; ASS'de ise `00` tam opak,
    `FF` tam saydamdır. Bu fonksiyon dönüşümü otomatik yapar.
    """
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) == 6:
        r_hex, g_hex, b_hex = cleaned[0:2], cleaned[2:4], cleaned[4:6]
        if default_opacity_pct is not None:
            ass_alpha = round((100 - max(0, min(100, default_opacity_pct))) / 100.0 * 255)
        else:
            ass_alpha = 0
    elif len(cleaned) == 8:
        r_hex, g_hex, b_hex, a_hex = cleaned[0:2], cleaned[2:4], cleaned[4:6], cleaned[6:8]
        rgba_alpha = int(a_hex, 16)
        if default_opacity_pct is not None:
            ass_alpha = round((100 - max(0, min(100, default_opacity_pct))) / 100.0 * 255)
        else:
            ass_alpha = 255 - rgba_alpha
    else:
        return "&H00FFFFFF"

    return f"&H{ass_alpha:02X}{b_hex.upper()}{g_hex.upper()}{r_hex.upper()}"


def make_box_color_hex(rgb_hex: str, opacity_percent: int) -> str:
    """`#RRGGBB` rengi ve `0..100` opaklık yüzdesinden `#RRGGBBAA` üretir."""
    base = rgb_hex.strip().lstrip("#")[:6].ljust(6, "0").upper()
    alpha = round(max(0, min(100, opacity_percent)) / 100.0 * 255)
    return f"#{base}{alpha:02X}"


def extract_box_rgb_and_opacity(box_color_hex: str) -> tuple[str, int]:
    """`#RRGGBBAA` dizgesinden `(#RRGGBB, opacity_percent)` döndürür."""
    cleaned = box_color_hex.strip().lstrip("#")
    if len(cleaned) >= 8:
        rgb = f"#{cleaned[:6].upper()}"
        alpha = int(cleaned[6:8], 16)
        return rgb, round(alpha / 255.0 * 100)
    if len(cleaned) == 6:
        return f"#{cleaned.upper()}", 50
    return "#000000", 50


def format_ass_timestamp(seconds: float) -> str:
    """Saniyeyi ASS `S:DD:SN.ss` (santisaaniye) biçimine çevirir."""
    cs_total = max(0, round(float(seconds) * 100))
    hours, rem = divmod(cs_total, 360_000)
    minutes, rem = divmod(rem, 6_000)
    secs, cs = divmod(rem, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{cs:02d}"


def compute_ass_play_res(video_width: int, video_height: int) -> tuple[int, int]:
    """Önizleme (360p), 720p, 1080p ve 4K çıktılarda yazı boyutunun birebir aynı oranda
    görünmesi için ASS sanal çözünürlüğünü her zaman 1080p yükseklik referansına normalize eder.
    """
    w = max(1, int(video_width or 1920))
    h = max(1, int(video_height or 1080))
    play_h = 1080
    play_w = max(2, int(round(play_h * (w / h))))
    return play_w, play_h


def generate_ass_content(
    lines: list[SubtitleLine],
    style: SubtitleStyle,
    play_res_x: int = 1920,
    play_res_y: int = 1080,
) -> str:
    """Verilen satırlar ve stilden tam `.ass` dosya içeriği üretir."""
    primary_ass = hex_to_ass_color(style.primary_color)
    alignment = POSITION_TO_ALIGNMENT.get(style.position, 2)

    if style.box_enabled:
        border_style = 3
        box_ass = hex_to_ass_color(style.box_color)
        outline_ass = box_ass
        back_ass = box_ass
        outline_val = max(8, style.outline_width * 3)
        shadow_val = 0
    else:
        border_style = 1
        outline_ass = hex_to_ass_color(style.outline_color)
        back_ass = "&H80000000"
        outline_val = max(0, style.outline_width)
        shadow_val = max(0, style.shadow)

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {play_res_x}\n"
        f"PlayResY: {play_res_y}\n"
        "WrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{style.font_family},{style.font_size},{primary_ass},&H000000FF,"
        f"{outline_ass},{back_ass},0,0,0,0,100,100,0,0,{border_style},{outline_val},"
        f"{shadow_val},{alignment},40,40,{style.margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    fade_prefix = ""
    if style.fade_in_ms > 0 or style.fade_out_ms > 0:
        fade_prefix = f"{{\\fad({max(0, style.fade_in_ms)},{max(0, style.fade_out_ms)})}}"

    events: list[str] = [header.rstrip("\n")]
    for item in lines:
        start_t = format_ass_timestamp(item.start)
        end_t = format_ass_timestamp(max(item.start + 0.05, item.end))
        escaped_text = item.text.replace("\n", r"\N")
        events.append(f"Dialogue: 0,{start_t},{end_t},Default,,0,0,0,,{fade_prefix}{escaped_text}")

    return "\n".join(events) + "\n"


def write_ass_file(
    path: Path,
    lines: list[SubtitleLine],
    style: SubtitleStyle,
    play_res_x: int = 1920,
    play_res_y: int = 1080,
) -> Path:
    """UTF-8 BOM ile `.ass` dosyasını diske yazar."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        generate_ass_content(lines, style, play_res_x=play_res_x, play_res_y=play_res_y),
        encoding="utf-8-sig",
    )
    return path
