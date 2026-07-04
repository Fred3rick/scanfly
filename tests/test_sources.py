import app.config.settings as settings_mod
from app.config.settings import Settings
from app.sources.discovery import list_sources


def test_list_sources_includes_synthetic():
    srcs = list_sources()
    assert any(d.kind == "synthetic" for d in srcs)
    assert all(d.key for d in srcs)  # ogni sorgente ha una chiave stabile


def test_source_names_persist(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_mod, "_config_dir", lambda: tmp_path)
    s = Settings()
    s.source_names["UID-123"] = "Mirrorless via capture card"
    s.last_source_key = "UID-123"
    s.save()

    loaded = Settings.load()
    assert loaded.source_names.get("UID-123") == "Mirrorless via capture card"
    assert loaded.last_source_key == "UID-123"
