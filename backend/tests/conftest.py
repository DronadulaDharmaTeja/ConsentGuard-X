import pytest

from app.services import audit


@pytest.fixture(autouse=True)
def isolate_checkpoints(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "ROOT", tmp_path / "checkpoints")

