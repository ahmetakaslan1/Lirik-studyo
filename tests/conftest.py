"""Test oturumları boyunca gerçek kullanıcı son projeler listesinin (`workspace/projects/recent_projects.json`) kirlenmesini önler."""
from __future__ import annotations

from pathlib import Path
import pytest

from lirik_studio.project import storage


@pytest.fixture(autouse=True)
def _isolate_recent_projects_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    isolated = tmp_path / "_test_recent_projects.json"
    monkeypatch.setattr(storage, "RECENT_PROJECTS_FILE", isolated)
