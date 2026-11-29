"""Sözleri saniyeye oturtma, doğrulama, manuel kaydırma ve dışa aktarma modülü (SOZ-01..08).

PySide6 bağımlılığı içermez (02_MIMARI.md bölüm 2).
- Modelden dönen zamanları doğrular; sorunlu satırları otomatik değiştirmek yerine
  `issue` alanıyla işaretler (02_MIMARI.md bölüm 3.3 madde 4-5).
- Manuel düzeltme (±0.1 / ±0.5 sn, şu anki anı başlangıç yapma, seçili satırdan
  itibaren toplu kaydırma) ve SRT/LRC/VTT dışa aktarma işlemlerini yürütür.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from lirik_studio.ai.base import AIProvider, LyricLine, TranscribedLyricsResult
from lirik_studio.ai.registry import get_ai_provider
from lirik_studio.core.errors import ValidationError
from lirik_studio.core.ffmpeg_probe import probe_media
from lirik_studio.formats.lyrics_txt import ParsedLyricEntry, extract_alignable_lines
from lirik_studio.formats.srt import SubtitleLine
from lirik_studio.modules.subtitles import save_subtitle_file


def validate_aligned_lines(lines: list[LyricLine], audio_duration: float) -> list[LyricLine]:
    """Zamanlanmış söz satırlarındaki belirsizlik, sıra veya süre aşımı sorunlarını işaretler."""
    prev_start = -1.0
    tolerance = 0.5

    for item in lines:
        issues: list[str] = []
        if item.start is None or item.end is None:
            issues.append("Zamanı belirsiz")
        else:
            if item.start < 0 or item.end < 0:
                issues.append("Negatif zaman")
            if item.end <= item.start:
                issues.append("Bitiş başlangıçtan küçük/eşit")
            if item.start + 0.05 < prev_start:
                issues.append("Sıra hatası (önceki satırdan erken)")
            if audio_duration > 0 and (item.start > audio_duration + tolerance or item.end > audio_duration + tolerance):
                issues.append("Şarkı süresini aşıyor")
            prev_start = max(prev_start, item.start)

        item.issue = ", ".join(issues)

    return lines


def align_lyrics_workflow(
    audio_path: Path,
    entries: list[ParsedLyricEntry],
    language_hint: str | None = None,
    provider: AIProvider | None = None,
) -> list[LyricLine]:
    """Etiket olmayan satırları yapay zekaya gönderir ve dönen zamanları doğrulayarak döndürür."""
    alignable = extract_alignable_lines(entries)
    if not alignable:
        raise ValidationError("Söz dosyasında zamanlanacak (etiket olmayan) satır bulunamadı.")

    info = probe_media(audio_path)
    active_provider = provider or get_ai_provider()
    aligned = active_provider.align_lyrics(audio_path, alignable, language_hint=language_hint)
    return validate_aligned_lines(aligned, info.duration)


def transcribe_lyrics_workflow(
    audio_path: Path,
    language_hint: str | None = None,
    provider: AIProvider | None = None,
    two_pass_timing: bool = False,
    progress_callback: Callable[[int], None] | None = None,
) -> TranscribedLyricsResult:
    """Yalnızca ses dosyasından AI taslak sözlerini, zamanlarını ve tema önerisini üretip doğrular.

    `two_pass_timing=True` seçilirse:
    1) İlk çağrıda sesten ham söz metni ve tema önerisi çıkarılır.
    2) İkinci çağrıda çıkarılan sözler `align_lyrics` ile yalnız zamanlamaya odaklanılarak tekrar hizalanır.
    """
    info = probe_media(audio_path)
    active_provider = provider or get_ai_provider()
    if progress_callback:
        progress_callback(12)
    result = active_provider.transcribe_lyrics(audio_path, language_hint=language_hint)
    cleaned: list[LyricLine] = []
    for item in result.lines:
        txt = item.text.strip()
        if not txt:
            continue
        cleaned.append(
            LyricLine(
                index=len(cleaned),
                text=txt,
                start=item.start,
                end=item.end,
            )
        )
    if not cleaned:
        raise ValidationError(
            "Yapay zeka bu ses kaydında net söz tespit edemedi. "
            "Söz .txt dosyası yükleyerek zamanlama yapmayı deneyebilirsiniz."
        )
    if two_pass_timing:
        if progress_callback:
            progress_callback(55)
        alignable_texts = [item.text for item in cleaned]
        re_aligned = active_provider.align_lyrics(
            audio_path,
            alignable_texts,
            language_hint=language_hint,
        )
        if re_aligned:
            cleaned = re_aligned
    result.lines = validate_aligned_lines(cleaned, info.duration)
    return result


def save_lyrics_txt_file(lines: list[LyricLine], output_path: Path) -> Path:
    """Düzenlenmiş söz satırlarını düz `.txt` olarak kaydeder."""
    target = output_path if output_path.suffix.lower() == ".txt" else output_path.with_suffix(".txt")
    target.parent.mkdir(parents=True, exist_ok=True)
    content = "\n".join(item.text.strip() for item in lines if item.text.strip()) + "\n"
    target.write_text(content, encoding="utf-8")
    return target


def shift_single_line(
    lines: list[LyricLine],
    line_index: int,
    delta_sec: float,
    audio_duration: float = 0.0,
) -> None:
    """Tek bir söz satırının başlangıç ve bitişini `delta_sec` kadar kaydırır (SOZ-06)."""
    if not (0 <= line_index < len(lines)):
        return
    item = lines[line_index]
    base_start = item.start if item.start is not None else 0.0
    base_end = item.end if item.end is not None else base_start + 2.0
    dur = max(0.2, base_end - base_start)
    new_start = round(max(0.0, base_start + delta_sec), 2)
    new_end = round(new_start + dur, 2)
    item.start = new_start
    item.end = new_end
    validate_aligned_lines(lines, audio_duration)


def set_line_start_from_player(
    lines: list[LyricLine],
    line_index: int,
    current_sec: float,
    audio_duration: float = 0.0,
) -> None:
    """Seçili satırın başlangıcını oynatıcının o anki saniyesine ayarlar (SOZ-06)."""
    if not (0 <= line_index < len(lines)):
        return
    item = lines[line_index]
    new_start = round(max(0.0, current_sec), 2)
    if item.start is not None and item.end is not None and item.end > item.start:
        dur = item.end - item.start
    else:
        dur = 2.5
    item.start = new_start
    item.end = round(new_start + dur, 2)
    validate_aligned_lines(lines, audio_duration)


def set_line_end_from_player(
    lines: list[LyricLine],
    line_index: int,
    current_sec: float,
    audio_duration: float = 0.0,
) -> None:
    """Seçili satırın bitişini oynatıcının o anki saniyesine ayarlar."""
    if not (0 <= line_index < len(lines)):
        return
    item = lines[line_index]
    if item.start is None:
        item.start = round(max(0.0, current_sec - 2.0), 2)
    item.end = round(max(item.start + 0.1, current_sec), 2)
    validate_aligned_lines(lines, audio_duration)


def shift_lines_from_index(
    lines: list[LyricLine],
    start_index: int,
    delta_sec: float,
    audio_duration: float = 0.0,
) -> None:
    """`start_index` satırından son satıra kadar tüm satırları `delta_sec` kadar toplu kaydırır (SOZ-06)."""
    if not (0 <= start_index < len(lines)):
        return
    for item in lines[start_index:]:
        if item.start is not None:
            item.start = round(max(0.0, item.start + delta_sec), 2)
        if item.end is not None:
            base_s = item.start if item.start is not None else 0.0
            item.end = round(max(base_s + 0.1, item.end + delta_sec), 2)
    validate_aligned_lines(lines, audio_duration)


def find_active_lyric_index(lines: list[LyricLine], position_sec: float) -> int:
    """Oynatıcının o anki saniyesine denk gelen aktif söz satırının dizinini döndürür (SOZ-05)."""
    for idx, item in enumerate(lines):
        if item.start is not None and item.end is not None:
            if item.start <= position_sec <= item.end:
                return idx
    return -1


def aligned_to_subtitle_lines(lines: list[LyricLine]) -> list[SubtitleLine]:
    """Zamanı belli olan (`start` ve `end` dolu) söz satırlarını `SubtitleLine` listesine çevirir."""
    out: list[SubtitleLine] = []
    for item in lines:
        if item.start is None or item.end is None:
            continue
        out.append(
            SubtitleLine(
                start=round(item.start, 3),
                end=round(max(item.start + 0.1, item.end), 3),
                text=item.text,
            )
        )
    return out


def export_aligned_lyrics(
    lines: list[LyricLine],
    output_path: Path,
    output_format: str | None = None,
) -> Path:
    """Zamanlanmış sözleri `.srt`, `.lrc` veya `.vtt` olarak diske kaydeder (SOZ-07)."""
    sub_lines = aligned_to_subtitle_lines(lines)
    if not sub_lines:
        raise ValidationError("Dışa aktarılacak zamanlanmış satır bulunamadı.")
    return save_subtitle_file(output_path, sub_lines, fmt=output_format)
