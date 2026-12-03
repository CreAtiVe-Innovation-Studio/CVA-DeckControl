"""Hot-Reload der profiles.yaml im Daemon (ohne echte Geraete)."""
import os
import time

import yaml

from streamdeck_driver import daemon

BASE = {"deckone": {"active_profile": "a", "profiles": {"a": {"pages": [{"name": "P", "keys": {}}]}, "b": {"pages": [{"name": "Q", "keys": {}}]}}},
        "elgato": {"pages": {"modi": {"keys": {}}}}}


def make(tmp_path, monkeypatch, config):
    path = tmp_path / "profiles.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    monkeypatch.setattr(daemon, "CONFIG_PATH", path)
    return daemon.UnifiedDaemon(config), path


def bump(path):
    t = time.time() + 5
    os.utime(path, (t, t))


def test_changed_file_is_applied_after_one_quiet_poll(tmp_path, monkeypatch):
    d, path = make(tmp_path, monkeypatch, BASE)
    new = {**BASE, "deckone": {**BASE["deckone"], "profiles": {**BASE["deckone"]["profiles"], "c": {"pages": [{"name": "R", "keys": {}}]}}}}
    path.write_text(yaml.safe_dump(new), encoding="utf-8")
    bump(path)
    d.poll_config()          # Aenderung bemerkt
    assert "c" not in d.deckone.config["profiles"]
    d.poll_config()          # unveraendert -> uebernehmen
    assert "c" in d.deckone.config["profiles"]


def test_broken_file_keeps_old_config(tmp_path, monkeypatch):
    d, path = make(tmp_path, monkeypatch, BASE)
    path.write_text("deckone: [unclosed", encoding="utf-8")
    bump(path)
    d.poll_config()
    d.poll_config()
    assert set(d.deckone.config["profiles"]) == {"a", "b"}


def test_removed_active_profile_falls_back(tmp_path, monkeypatch):
    d, path = make(tmp_path, monkeypatch, BASE)
    d.deckone.active_profile = "b"
    new = {**BASE, "deckone": {"active_profile": "a", "profiles": {"a": BASE["deckone"]["profiles"]["a"]}}}
    path.write_text(yaml.safe_dump(new), encoding="utf-8")
    assert d.reload_config()
    assert d.deckone.active_profile == "a"
