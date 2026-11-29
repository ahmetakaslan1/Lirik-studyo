"""`project.json` proje dosyalarını kaydetme, yükleme, eksik dosya kontrolü ve son projeler (PRJ-01, PRJ-02)."""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path

from lirik_studio.core.errors import ValidationError
from lirik_studio.core.paths import PROJECTS_DIR, ensure_runtime_dirs
from lirik_studio.project.models import StudioProject

RECENT_PROJECTS_FILE = PROJECTS_DIR / "recent_projects.json"
MAX_RECENT_PROJECTS = 15


def save_project(project: StudioProject, file_path: Path) -> Path:
    """Projeyi JSON olarak kaydeder ve son projeler listesini günceller (PRJ-01, PRJ-02)."""
    ensure_runtime_dirs()
    target = file_path if file_path.suffix.lower() == ".json" else file_path.with_suffix(".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    record_recent_project(project.name, target)
    return target


def load_project(file_path: Path) -> tuple[StudioProject, list[Path]]:
    """`project.json` dosyasını okur ve diskte bulunamayan eksik varlık yollarını birlikte döndürür."""
    if not file_path.exists():
        raise ValidationError("Proje dosyası bulunamadı.", detail=str(file_path))
    try:
        raw = json.loads(file_path.read_text(encoding="utf-8-sig"))
        project = StudioProject.from_dict(raw)
    except Exception as exc:  # noqa: BLE001
        raise ValidationError(
            "Proje dosyası bozuk veya geçersiz bir şemaya sahip.",
            detail=str(exc),
        ) from exc

    missing_files: list[Path] = []
    for asset in project.assets:
        if asset.type == "preset" or asset.path.startswith("preset://"):
            continue
        asset_path = Path(asset.path)
        if not asset_path.exists():
            missing_files.append(asset_path)

    record_recent_project(project.name, file_path)
    return project, missing_files


def get_recent_projects() -> list[dict[str, str]]:
    """Son açılan/kaydedilen projelerin listesini (`name`, `path`, `updated_at`) döndürür (PRJ-02)."""
    ensure_runtime_dirs()
    if not RECENT_PROJECTS_FILE.exists():
        return []
    try:
        items = json.loads(RECENT_PROJECTS_FILE.read_text(encoding="utf-8"))
        if not isinstance(items, list):
            return []
        return [
            item
            for item in items
            if isinstance(item, dict) and "path" in item and Path(item["path"]).exists()
        ]
    except Exception:  # noqa: BLE001
        return []


def record_recent_project(name: str, file_path: Path) -> None:
    """Verilen projeyi son projeler listesinin en üstüne ekler."""
    ensure_runtime_dirs()
    resolved_str = str(file_path.resolve())
    existing = [item for item in get_recent_projects() if item.get("path") != resolved_str]
    existing.insert(
        0,
        {
            "name": name or file_path.stem,
            "path": resolved_str,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        },
    )
    RECENT_PROJECTS_FILE.write_text(
        json.dumps(existing[:MAX_RECENT_PROJECTS], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def remove_recent_project(file_path: str | Path) -> None:
    """Belirtilen proje yolunu son projeler listesinden kaldırır."""
    ensure_runtime_dirs()
    target_norm = str(Path(file_path))
    try:
        target_res = str(Path(file_path).resolve())
    except OSError:
        target_res = target_norm
    existing = [
        item
        for item in get_recent_projects()
        if item.get("path") not in (target_norm, target_res)
    ]
    RECENT_PROJECTS_FILE.write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def clear_recent_projects() -> None:
    """Son projeler listesindeki tüm kayıtları temizler."""
    ensure_runtime_dirs()
    RECENT_PROJECTS_FILE.write_text("[]\n", encoding="utf-8")
