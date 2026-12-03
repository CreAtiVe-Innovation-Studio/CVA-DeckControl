from pathlib import Path

import yaml

from streamdeck_driver import config_check


def deck(*pages, extra=None):
    cfg = {"deckone": {"active_profile": "a", "profiles": {"a": {"pages": list(pages)}}}}
    cfg.update(extra or {})
    return cfg


def key(action, icon=None, name="K"):
    return {"name": name, "action": action, "icon": icon or {"type": "generated"}}


def codes(cfg):
    return {i["code"] for i in config_check.validate(cfg)}


def test_valid_minimal_config_has_no_errors():
    cfg = deck({"name": "P", "keys": {0: key({"type": "website", "url": "https://example.com"}),
                                      1: key({"type": "hotkey", "keys": "ctrl+shift+m"})}})
    assert not [i for i in config_check.validate(cfg) if i["level"] == "error"]


def test_unknown_action_and_missing_field_and_bad_index():
    cfg = deck({"name": "P", "keys": {0: key({"type": "hotkeyy"}), 1: key({"type": "website"}), 99: key({"type": "page_next"})}})
    assert {"action-unknown", "field-missing", "key-index"} <= codes(cfg)


def test_bad_hotkey_and_missing_profile_target():
    cfg = deck({"name": "P", "keys": {0: key({"type": "hotkey", "keys": "ctrl+bogus"}), 1: key({"type": "switch_profile", "profile": "nope"})}})
    assert {"hotkey-invalid", "profile-missing"} <= codes(cfg)


def test_legacy_vkeycode_hotkey_is_accepted():
    cfg = deck({"name": "P", "keys": {0: key({"type": "hotkey", "vkeycode": 179})}})
    assert "field-missing" not in codes(cfg)


def test_multi_page_without_navigation_warns():
    p1 = {"name": "1", "keys": {0: key({"type": "page_next"})}}
    p2 = {"name": "2", "keys": {0: key({"type": "website", "url": "https://x.y"})}}
    assert "page-no-nav" in codes(deck(p1, p2))


def test_layout_references_are_checked():
    cfg = deck({"name": "P", "keys": {0: key({"type": "layout_focus", "app": "ghost", "layout": "l"})}},
               extra={"window_layouts": {"l": {"apps": {"mission": {"match": {"process": ["x"]}}}}}})
    assert "layout-app-missing" in codes(cfg)


def test_example_profile_has_no_errors():
    example = Path(__file__).resolve().parent.parent / "config" / "profiles.example.yaml"
    cfg = yaml.safe_load(example.read_text(encoding="utf-8-sig"))
    assert [i for i in config_check.validate(cfg) if i["level"] == "error"] == []


def test_recipe_catalog_is_valid():
    import json
    catalog = json.loads((Path(__file__).resolve().parent.parent / "gui" / "recipes.json").read_text(encoding="utf-8"))
    for recipe in catalog["recipes"]:
        cfg = deck({"name": "P", "keys": {0: recipe["key"]}}, extra={"window_layouts": {}})
        bad = [i for i in config_check.validate(cfg) if i["level"] == "error"]
        assert not bad, (recipe["id"], bad)


def test_indicator_needs_a_check_command():
    ok = key({"type": "page_next"}); ok["indicator"] = {"check": "true"}
    bad = key({"type": "page_next"}); bad["indicator"] = {}
    assert "indicator-invalid" not in codes(deck({"name": "P", "keys": {0: ok}}))
    assert "indicator-invalid" in codes(deck({"name": "P", "keys": {0: bad}}))
