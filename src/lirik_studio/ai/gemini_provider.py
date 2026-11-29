"""Google Gemini API (`google-genai`) tabanlı söz zamanlama sağlayıcısı.

Kurallar (02_MIMARI.md bölüm 3.3 ve KARARLAR.md madde 16):
- Anahtar yalnızca `.env` dosyasındaki `GEMINI_API_KEY`'den okunur.
- Ses dosyası yüklenirken Türkçe/Kürtçe dosya adı hatasını önlemek için ASCII adlı
  geçici kopya kullanılır ve çağrı sonunda sunucudan silinir.
- Model sözleri yeniden yazmaz; yalnızca `{"i", "start", "end"}` JSON listesi döndürür.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile
import time

from dotenv import dotenv_values
from google import genai
from google.genai import types

from lirik_studio.ai.base import LyricLine, TranscribedLyricsResult
from lirik_studio.ai.usage_log import log_ai_usage
from lirik_studio.core.app_config import AppConfig, load_app_config
from lirik_studio.core.errors import ConfigError, UserFacingError, ValidationError
from lirik_studio.core.ffmpeg_probe import probe_media
from lirik_studio.core.paths import BUNDLE_ROOT, ENV_PATH

_PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
_BUNDLE_PROMPTS_DIR = BUNDLE_ROOT / "src" / "lirik_studio" / "ai" / "prompts"
PROMPT_TEMPLATE_PATH = (
    _PROMPTS_DIR / "align_lyrics.md"
    if (_PROMPTS_DIR / "align_lyrics.md").exists()
    else _BUNDLE_PROMPTS_DIR / "align_lyrics.md"
)
TRANSCRIBE_PROMPT_PATH = (
    _PROMPTS_DIR / "transcribe_lyrics.md"
    if (_PROMPTS_DIR / "transcribe_lyrics.md").exists()
    else _BUNDLE_PROMPTS_DIR / "transcribe_lyrics.md"
)

TIME_FORMAT_DESCRIPTIONS = {
    "seconds": "saniye cinsinden ondalık sayı olarak (ör. 12.40)",
    "mmss": '"DD:SS.ss" biçiminde metin olarak (ör. "00:12.40"; dakika:saniye)',
}


def parse_ai_timestamp(raw_val: float | int | str | None) -> float | None:
    """Modelin döndürdüğü saniye (`12.4`) veya `DD:SS.ss` (`01:12.40`) değerini saniyeye çevirir."""
    if raw_val is None:
        return None
    if isinstance(raw_val, (int, float)):
        return round(float(raw_val), 2)
    text = str(raw_val).strip().replace(",", ".")
    if not text or text.lower() == "null":
        return None
    parts = text.split(":")
    try:
        if len(parts) == 1:
            return round(float(parts[0]), 2)
        if len(parts) == 2:
            return round(int(parts[0]) * 60.0 + float(parts[1]), 2)
        if len(parts) == 3:
            return round(int(parts[0]) * 3600.0 + int(parts[1]) * 60.0 + float(parts[2]), 2)
    except ValueError:
        return None
    return None


def _build_response_schema(timestamp_format: str) -> dict:
    time_type = (
        {"type": ["number", "null"]}
        if timestamp_format == "seconds"
        else {"type": ["string", "null"]}
    )
    return {
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "i": {"type": "integer"},
                "start": time_type,
                "end": time_type,
            },
            "required": ["i", "start", "end"],
        },
    }


def _build_transcribe_schema(timestamp_format: str) -> dict:
    time_type = (
        {"type": "number"}
        if timestamp_format == "seconds"
        else {"type": "string"}
    )
    return {
        "type": "object",
        "properties": {
            "mood_summary": {"type": "string"},
            "suggested_bg_color": {"type": "string"},
            "suggested_text_color": {"type": "string"},
            "lines": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "start": time_type,
                        "end": time_type,
                        "text": {"type": "string"},
                    },
                    "required": ["start", "end", "text"],
                },
            },
        },
        "required": ["lines"],
    }


def read_api_key_optional(env_path: Path | None = None) -> str:
    """`.env` dosyasındaki `GEMINI_API_KEY` değerini döndürür; yoksa boş dizge döndürür."""
    target = env_path or ENV_PATH
    if not target.exists():
        return ""
    key = (dotenv_values(target).get("GEMINI_API_KEY") or "").strip()
    return "" if key == "buraya_yazilir" else key


def save_api_key_to_env(api_key: str, env_path: Path | None = None) -> None:
    """API anahtarını yalnızca yerel `.env` dosyasına yazar (Git'e veya loga girmez)."""
    target = env_path or ENV_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    cleaned_key = api_key.strip()
    existing_lines: list[str] = []
    if target.exists():
        for raw_line in target.read_text(encoding="utf-8").splitlines():
            if not raw_line.strip().startswith("GEMINI_API_KEY="):
                existing_lines.append(raw_line)
    if cleaned_key:
        existing_lines.append(f"GEMINI_API_KEY={cleaned_key}")
    target.write_text("\n".join(existing_lines) + ("\n" if existing_lines else ""), encoding="utf-8")


def _read_api_key(env_path: Path | None = None) -> str:
    key = read_api_key_optional(env_path)
    if not key:
        raise ConfigError(
            "Geçerli bir GEMINI_API_KEY bulunamadı. "
            "Lütfen üst çubuktaki '⚙ Yapay Zeka Ayarları' penceresinden veya .env dosyasından anahtarınızı girin."
        )
    return key


class GeminiProvider:
    """Gemini API ile ses-söz hizalama ve model listeleme sağlayıcısı."""

    def __init__(self, config: AppConfig | None = None, env_path: Path | None = None) -> None:
        self._config = config or load_app_config()
        self._env_path = env_path or ENV_PATH

    def _create_client(self) -> genai.Client:
        api_key = _read_api_key(self._env_path)
        return genai.Client(api_key=api_key)

    def test_connection(self) -> str:
        """API anahtarını ve model erişimini ücretsiz model listeleme çağrısıyla sınar (AI-03)."""
        models = self.list_models()
        active_model = self._config.ai.model
        found = any(m == active_model or m.endswith(f"/{active_model}") for m in models)
        status = "erişilebilir" if found else "listede görülmedi (farklı bir model seçebilirsiniz)"
        return f"Bağlantı başarılı! ({len(models)} model bulundu; '{active_model}' {status})"

    def list_models(self) -> list[str]:
        """Anahtarın `generateContent` için kullanabildiği Gemini modellerini döndürür (AI-03)."""
        try:
            client = self._create_client()
            names: list[str] = []
            for model in client.models.list():
                actions = list(getattr(model, "supported_actions", None) or [])
                if "generateContent" in actions and model.name:
                    short_name = model.name.removeprefix("models/")
                    names.append(short_name)
            return sorted(set(names))
        except UserFacingError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise UserFacingError(
                "Gemini API bağlantısı kurulamadı. İnternet bağlantınızı ve .env anahtarınızı kontrol edin.",
                detail=type(exc).__name__,
            ) from exc

    def _validate_and_upload_audio(self, client: genai.Client, audio_path: Path):
        if not audio_path.exists():
            raise ValidationError("Şarkı ses dosyası bulunamadı.", detail=str(audio_path))
        info = probe_media(audio_path)
        max_sec = self._config.ai.max_audio_minutes * 60.0
        if info.duration > max_sec:
            raise ValidationError(
                f"Ses dosyası çok uzun ({info.duration / 60.0:.1f} dk). "
                f"En fazla {self._config.ai.max_audio_minutes} dakikalık şarkılar desteklenir."
            )
        with tempfile.TemporaryDirectory(prefix="lirik_ai_up_") as tmp:
            safe_audio = Path(tmp) / f"audio{audio_path.suffix.lower() or '.mp3'}"
            shutil.copy2(audio_path, safe_audio)
            return client.files.upload(file=str(safe_audio))

    def align_lyrics(
        self,
        audio_path: Path,
        lines: list[str],
        language_hint: str | None = None,
    ) -> list[LyricLine]:
        """Şarkı sesini ve numaralı söz satırlarını Gemini'ye gönderip zamanlanmış liste döndürür."""
        if not lines:
            raise ValidationError("Zamanlanacak söz satırı bulunamadı.")
        if not PROMPT_TEMPLATE_PATH.exists():
            raise ConfigError("Zamanlama prompt şablonu (align_lyrics.md) bulunamadı.")

        time_fmt = self._config.ai.timestamp_format
        template = PROMPT_TEMPLATE_PATH.read_text(encoding="utf-8")
        numbered_lines = "\n".join(f"{idx}: {text}" for idx, text in enumerate(lines))
        prompt = (
            template.replace("{{TIME_FORMAT_DESCRIPTION}}", TIME_FORMAT_DESCRIPTIONS[time_fmt])
            .replace("{{LANGUAGE_HINT}}", language_hint or "belirtilmedi")
            .replace("{{LYRIC_LINES}}", numbered_lines)
        )

        client = self._create_client()
        uploaded = self._validate_and_upload_audio(client, audio_path)

        started = time.time()
        try:
            response = client.models.generate_content(
                model=self._config.ai.model,
                contents=[uploaded, prompt],
                config=types.GenerateContentConfig(
                    temperature=self._config.ai.temperature,
                    response_mime_type="application/json",
                    response_json_schema=_build_response_schema(time_fmt),
                ),
            )
            elapsed = time.time() - started
            usage = response.usage_metadata
            log_ai_usage(
                model=self._config.ai.model,
                purpose="align_lyrics",
                prompt_tokens=getattr(usage, "prompt_token_count", None),
                output_tokens=getattr(usage, "candidates_token_count", None),
                duration_s=elapsed,
            )
            raw_items: list[dict] = json.loads(response.text)
        except UserFacingError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise UserFacingError(
                "Yapay zeka ile söz zamanlama sırasında hata oluştu. Ayrıntılar logs/app.log dosyasında.",
                detail=str(exc),
            ) from exc
        finally:
            try:
                client.files.delete(name=uploaded.name)
            except Exception:  # noqa: BLE001
                pass

        by_index: dict[int, tuple[float | None, float | None]] = {}
        for item in raw_items:
            idx = int(item.get("i", -1))
            by_index[idx] = (
                parse_ai_timestamp(item.get("start")),
                parse_ai_timestamp(item.get("end")),
            )

        result: list[LyricLine] = []
        for idx, original_text in enumerate(lines):
            start_val, end_val = by_index.get(idx, (None, None))
            result.append(
                LyricLine(
                    index=idx,
                    text=original_text,
                    start=start_val,
                    end=end_val,
                )
            )
        return result

    def transcribe_lyrics(
        self,
        audio_path: Path,
        language_hint: str | None = None,
    ) -> TranscribedLyricsResult:
        """Yalnızca şarkı sesini dinleyip taslak sözleri, zamanları ve isteğe bağlı tema önerisini çıkarır."""
        if not TRANSCRIBE_PROMPT_PATH.exists():
            raise ConfigError("Sesten söz çıkarma prompt şablonu (transcribe_lyrics.md) bulunamadı.")

        time_fmt = self._config.ai.timestamp_format
        template = TRANSCRIBE_PROMPT_PATH.read_text(encoding="utf-8")
        prompt = (
            template.replace("{{TIME_FORMAT_DESCRIPTION}}", TIME_FORMAT_DESCRIPTIONS[time_fmt])
            .replace("{{LANGUAGE_HINT}}", language_hint or "belirtilmedi")
        )

        client = self._create_client()
        uploaded = self._validate_and_upload_audio(client, audio_path)

        started = time.time()
        try:
            response = client.models.generate_content(
                model=self._config.ai.model,
                contents=[uploaded, prompt],
                config=types.GenerateContentConfig(
                    temperature=self._config.ai.temperature,
                    response_mime_type="application/json",
                    response_json_schema=_build_transcribe_schema(time_fmt),
                ),
            )
            elapsed = time.time() - started
            usage = response.usage_metadata
            log_ai_usage(
                model=self._config.ai.model,
                purpose="transcribe_lyrics",
                prompt_tokens=getattr(usage, "prompt_token_count", None),
                output_tokens=getattr(usage, "candidates_token_count", None),
                duration_s=elapsed,
            )
            payload: dict = json.loads(response.text)
        except UserFacingError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise UserFacingError(
                "Sesten söz tahmini sırasında hata oluştu. Ayrıntılar logs/app.log dosyasında.",
                detail=str(exc),
            ) from exc
        finally:
            try:
                client.files.delete(name=uploaded.name)
            except Exception:  # noqa: BLE001
                pass

        parsed_lines: list[LyricLine] = []
        for item in payload.get("lines") or []:
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            parsed_lines.append(
                LyricLine(
                    index=len(parsed_lines),
                    text=text,
                    start=parse_ai_timestamp(item.get("start")),
                    end=parse_ai_timestamp(item.get("end")),
                )
            )

        bg_raw = str(payload.get("suggested_bg_color") or "").strip()
        fg_raw = str(payload.get("suggested_text_color") or "").strip()
        return TranscribedLyricsResult(
            lines=parsed_lines,
            mood_summary=str(payload.get("mood_summary") or "").strip(),
            suggested_bg_color=bg_raw if bg_raw.startswith("#") and len(bg_raw) == 7 else None,
            suggested_text_color=fg_raw if fg_raw.startswith("#") and len(fg_raw) == 7 else None,
        )
