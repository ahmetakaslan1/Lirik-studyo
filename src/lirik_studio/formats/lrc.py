"""LRC (Lyric) altyazı/şarkı sözü okuma ve yazma modülü (ALT-01).

LRC dosyaları normalde yalnızca başlangıç zamanı (`[dd:ss.xx]`) tutar. Kayıpsız
gidiş-dönüş (SRT/VTT <-> LRC) için satır sonunda özel bitiş zamanı yoksa bir
sonraki satırın başlangıcı bitiş kabul edilir; yazarken bitiş bilgisi boş bir
zaman etiketi veya yorumla korunur.
"""
from __future__ import annotations

from pathlib import Path
import re

from lirik_studio.core.errors import ValidationError
from lirik_studio.formats.srt import SubtitleLine

LRC_LINE_RE = re.compile(r"^\[(\d{1,3}):(\d{2})(?:[.,](\d{1,3}))?\](.*)$")
LRC_END_TAG_RE = re.compile(r"^(.*?)\s*<end:(\d{1,3}):(\d{2})\.(\d{3})>\s*$")


def _format_lrc_time(seconds: float) -> str:
    ms_total = max(0, round(float(seconds) * 1000))
    minutes, rem = divmod(ms_total, 60_000)
    secs, ms = divmod(rem, 1000)
    # 3 haneli milisaniye kullanarak 10 ms içinde kayıpsız dönüşüm sağla
    return f"{minutes:02d}:{secs:02d}.{ms:03d}"


def _lrc_parts_to_sec(m_str: str, s_str: str, frac_str: str | None) -> float:
    mins = int(m_str)
    secs = int(s_str)
    if not frac_str:
        ms = 0
    elif len(frac_str) == 1:
        ms = int(frac_str) * 100
    elif len(frac_str) == 2:
        ms = int(frac_str) * 10
    else:
        ms = int(frac_str[:3])
    return round(mins * 60.0 + secs + ms / 1000.0, 3)


def parse_lrc(content: str, default_last_duration: float = 3.0) -> list[SubtitleLine]:
    """LRC metnini ayrıştırıp `SubtitleLine` listesi döndürür."""
    cleaned = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    raw_entries: list[tuple[float, float | None, str]] = []

    for raw_line in cleaned.split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        match = LRC_LINE_RE.match(line)
        if not match:
            continue
        start_sec = _lrc_parts_to_sec(match.group(1), match.group(2), match.group(3))
        body = match.group(4).strip()

        explicit_end: float | None = None
        end_match = LRC_END_TAG_RE.match(body)
        if end_match:
            body = end_match.group(1).strip()
            explicit_end = _lrc_parts_to_sec(end_match.group(2), end_match.group(3), end_match.group(4))

        if body:
            raw_entries.append((start_sec, explicit_end, body))
        elif raw_entries and raw_entries[-1][1] is None:
            # Boş zaman satırı bir önceki satırın bitiş zamanını ifade eder
            prev_s, _, prev_txt = raw_entries[-1]
            raw_entries[-1] = (prev_s, start_sec, prev_txt)

    result: list[SubtitleLine] = []
    for idx, (start_sec, exp_end, text) in enumerate(raw_entries):
        if exp_end is not None and exp_end >= start_sec:
            end_sec = exp_end
        elif idx + 1 < len(raw_entries):
            end_sec = max(start_sec + 0.1, raw_entries[idx + 1][0])
        else:
            end_sec = round(start_sec + default_last_duration, 3)
        result.append(SubtitleLine(start=start_sec, end=end_sec, text=text))

    return result


def dump_lrc(lines: list[SubtitleLine]) -> str:
    """`SubtitleLine` listesini LRC metnine çevirir."""
    out: list[str] = []
    for idx, item in enumerate(lines):
        start_tag = _format_lrc_time(item.start)
        single_line_text = item.text.replace("\n", " / ")
        out.append(f"[{start_tag}]{single_line_text}")
        # Bitiş zamanı bir sonraki satırın başlangıcından farklıysa boş bitiş etiketi yaz
        next_start = lines[idx + 1].start if idx + 1 < len(lines) else None
        if next_start is None or abs(item.end - next_start) > 0.005:
            out.append(f"[{_format_lrc_time(item.end)}]")
    return "\n".join(out) + ("\n" if out else "")


def read_lrc_file(path: Path) -> list[SubtitleLine]:
    if not path.exists():
        raise ValidationError("LRC altyazı dosyası bulunamadı.", detail=str(path))
    return parse_lrc(path.read_text(encoding="utf-8-sig"))


def write_lrc_file(path: Path, lines: list[SubtitleLine]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_lrc(lines), encoding="utf-8")
    return path
