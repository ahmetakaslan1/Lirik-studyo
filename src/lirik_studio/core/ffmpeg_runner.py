"""Tüm FFmpeg işlemlerini çalıştıran, ilerlemeyi izleyen ve iptal yöneten merkez modül.

Kurallar (02_MIMARI.md bölüm 4):
- `shell=True` kesinlikle kullanılmaz; komutlar liste olarak verilir.
- `-progress pipe:1` ile ilerleme yüzdesi hesaplanır.
- Çıktılar önce `workspace/temp/` altında üretilir, başarılı bitince hedefe taşınır.
- İptal veya hata durumunda yarım kalan geçici dosya silinir.
"""
from __future__ import annotations

import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path

from lirik_studio.core.errors import FFmpegExecutionError, OperationCancelledError
from lirik_studio.core.ffmpeg_probe import NO_WINDOW, ensure_ffmpeg_binaries
from lirik_studio.core.logging_setup import get_app_logger, get_ffmpeg_logger
from lirik_studio.core.paths import create_temp_file_path

ProgressCallback = Callable[[int], None]
CancelCheck = Callable[[], bool]


def _parse_progress_seconds(line: str) -> float | None:
    """FFmpeg `-progress` çıktısındaki `out_time_us`, `out_time_ms` veya `out_time` değerini saniyeye çevirir."""
    key, _, raw_val = line.strip().partition("=")
    if key in {"out_time_us", "out_time_ms"}:
        try:
            microseconds = int(raw_val)
            return max(0.0, microseconds / 1_000_000.0)
        except ValueError:
            return None
    if key == "out_time" and ":" in raw_val:
        try:
            parts = raw_val.strip().split(":")
            if len(parts) == 3:
                return max(0.0, int(parts[0]) * 3600.0 + int(parts[1]) * 60.0 + float(parts[2]))
        except ValueError:
            return None
    return None


def _explain_ffmpeg_error(stderr_tail: str) -> str:
    """Bilinen FFmpeg hata nedenlerini kullanıcıya açık Türkçe mesaja dönüştürür."""
    low = stderr_tail.lower()
    if "no such file or directory" in low:
        return "Kaynak veya hedef dosya diskte bulunamadı; dosya taşınmış ya da silinmiş olabilir."
    if "permission denied" in low or "being used by another process" in low:
        return "Dosyaya yazma izni yok veya hedef dosya başka bir programda açık."
    if "no space left on device" in low:
        return "Diskte yeterli boş alan kalmadığı için işlem tamamlanamadı."
    if "invalid data found" in low or "moov atom not found" in low or "could not find codec" in low:
        return "Seçilen medya dosyası bozuk veya desteklenmeyen bir biçimde."
    if "nvenc" in low or "cuda" in low:
        return "Donanım (NVENC) video kodlama başlatılamadı; ayarlarda veya sürücüde sorun olabilir."
    last_line = next((ln.strip() for ln in reversed(stderr_tail.splitlines()) if ln.strip()), "")
    if last_line:
        return f"Medya işleme başarısız oldu: {last_line}"
    return "Medya işleme başarısız oldu. Ayrıntılar günlük (logs/ffmpeg.log) dosyasına kaydedildi."


def _safe_remove(path: Path | None) -> None:
    if path is not None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def run_ffmpeg_command(
    args: list[str],
    output_path: Path | None = None,
    total_duration: float | None = None,
    progress_callback: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
    cwd: Path | None = None,
) -> Path | None:
    """FFmpeg komutunu güvenli biçimde çalıştırır.

    `args` listesi `ffmpeg` ikili adını içermez ve çıktı dosya yolunu içermez;
    `output_path` verildiyse önce `workspace/temp/` altına yazılır ve işlem
    başarıyla bittiğinde `output_path` konumuna taşınır.
    """
    ffmpeg_bin, _ = ensure_ffmpeg_binaries()
    ffmpeg_logger = get_ffmpeg_logger()
    app_logger = get_app_logger()

    temp_output: Path | None = None
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        temp_output = create_temp_file_path(suffix=output_path.suffix or ".mp4", prefix="ffout_")

    cmd: list[str] = [
        ffmpeg_bin,
        "-hide_banner",
        "-loglevel", "error",
        "-y",
        "-progress", "pipe:1",
        "-nostats",
        *args,
    ]
    if temp_output is not None:
        cmd.append(str(temp_output))

    ffmpeg_logger.info("KOMUT: %s (cwd=%s)", " ".join(cmd), cwd or "")

    process = subprocess.Popen(
        cmd,
        cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=NO_WINDOW,
    )

    stderr_lines: list[str] = []

    def _drain_stderr() -> None:
        if process.stderr is None:
            return
        for err_line in process.stderr:
            stderr_lines.append(err_line.rstrip("\r\n"))

    stderr_thread = threading.Thread(target=_drain_stderr, daemon=True)
    stderr_thread.start()

    if progress_callback is not None:
        progress_callback(0)

    try:
        if process.stdout is not None:
            for raw_line in process.stdout:
                if cancel_check is not None and cancel_check():
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                    _safe_remove(temp_output)
                    ffmpeg_logger.info("İPTAL EDİLDİ: %s", output_path or "")
                    raise OperationCancelledError("İşlem kullanıcı tarafından iptal edildi.")

                if total_duration and total_duration > 0 and progress_callback is not None:
                    current_sec = _parse_progress_seconds(raw_line)
                    if current_sec is not None:
                        pct = min(99, max(0, int((current_sec / total_duration) * 100)))
                        progress_callback(pct)

        # stdout kapandıktan sonra süreç bitene kadar iptal kontrolüyle bekle
        while process.poll() is None:
            if cancel_check is not None and cancel_check():
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                _safe_remove(temp_output)
                ffmpeg_logger.info("İPTAL EDİLDİ: %s", output_path or "")
                raise OperationCancelledError("İşlem kullanıcı tarafından iptal edildi.")
            time.sleep(0.05)

        stderr_thread.join(timeout=2)
    except OperationCancelledError:
        _safe_remove(temp_output)
        raise
    except Exception as exc:  # noqa: BLE001
        process.kill()
        _safe_remove(temp_output)
        app_logger.error("FFmpeg beklenmeyen hata: %s", exc)
        raise FFmpegExecutionError(
            "Medya işleme sırasında beklenmeyen bir hata oluştu.",
            detail=str(exc),
        ) from exc

    if process.returncode != 0:
        _safe_remove(temp_output)
        tail = "\n".join(stderr_lines[-20:])
        ffmpeg_logger.error("HATA (kod=%s): %s", process.returncode, tail)
        app_logger.error("FFmpeg hatası (kod=%s): %s", process.returncode, tail)
        raise FFmpegExecutionError(_explain_ffmpeg_error(tail), detail=tail)

    if temp_output is not None and output_path is not None:
        if output_path.exists():
            _safe_remove(output_path)
        shutil.move(str(temp_output), str(output_path))

    if progress_callback is not None:
        progress_callback(100)

    return output_path
