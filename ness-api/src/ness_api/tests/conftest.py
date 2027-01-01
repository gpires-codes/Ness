import pytest

from ness_api.actions import files, folders


@pytest.fixture
def home(monkeypatch, tmp_path):
    """Uma pasta de usuário de mentira. As pastas proibidas de verdade incluem a
    temporária, onde os testes rodam."""
    home = tmp_path / "ana"
    (home / "Downloads").mkdir(parents=True)
    (home / "Documents").mkdir()
    monkeypatch.setattr(folders, "home", lambda: home)
    monkeypatch.setattr(files, "home", lambda: home)
    monkeypatch.setattr(
        folders, "known_folder", lambda name: home / folders._FOLDERS[name][1]
    )
    for name in ("APPDATA", "LOCALAPPDATA", "NESS_DATA_DIR"):
        monkeypatch.delenv(name, raising=False)
    return home
