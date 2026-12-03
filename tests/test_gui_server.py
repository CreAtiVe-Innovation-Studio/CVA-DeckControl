"""Einstellungs-GUI-Server: Zugriffsschutz, Speichern mit Backup, Vorschau, Upload."""
import base64
import http.client
import io
import json
import threading
from http.server import ThreadingHTTPServer

import pytest
import yaml
from PIL import Image

from gui import server

CONFIG = {
    "deckone": {"active_profile": "a", "profiles": {"a": {"pages": [{"name": "P", "keys": {
        0: {"name": "Web", "action": {"type": "website", "url": "https://example.com"}, "icon": {"type": "generated"}}}}]}}},
    "elgato": {"pages": {"modi": {"keys": {}}}},
}


@pytest.fixture()
def gui(tmp_path, monkeypatch):
    cfg = tmp_path / "config" / "profiles.yaml"
    cfg.parent.mkdir()
    cfg.write_text(yaml.safe_dump(CONFIG), encoding="utf-8")
    monkeypatch.setattr(server, "CONFIG_PATH", cfg)
    monkeypatch.setattr(server, "BACKUP_DIR", cfg.parent / "backups")
    monkeypatch.setattr(server, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(server, "ASSET_DIR", tmp_path / "assets")
    monkeypatch.setattr(server, "CUSTOM_ICON_DIR", tmp_path / "assets" / "custom-icons")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd.server_address[1], cfg
    httpd.shutdown()


def call(port, method, path, body=None, token=True, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    if token:
        hdrs["X-CVA-Token"] = server.SESSION_TOKEN
    conn.request(method, path, json.dumps(body) if body is not None else None, hdrs)
    resp = conn.getresponse()
    data = resp.read()
    return resp.status, data


def test_writes_need_the_session_token(gui):
    port, _ = gui
    status, _ = call(port, "POST", "/api/validate", {"config": CONFIG}, token=False)
    assert status == 403


def test_foreign_origin_and_host_are_rejected(gui):
    port, _ = gui
    assert call(port, "POST", "/api/validate", {"config": CONFIG}, headers={"Origin": "https://evil.example"})[0] == 403
    assert call(port, "GET", "/api/state", headers={"Host": "evil.example"})[0] == 403
    assert call(port, "GET", "/api/state")[0] == 200


def test_index_page_contains_the_token_placeholder_replaced(gui):
    port, _ = gui
    _, html = call(port, "GET", "/")
    assert server.SESSION_TOKEN.encode() in html and b"__CVA_TOKEN__" not in html


def test_save_creates_backup_and_roundtrips_int_keys(gui):
    port, cfg = gui
    new = json.loads(json.dumps(CONFIG))
    new["deckone"]["profiles"]["a"]["pages"][0]["keys"] = {"0": CONFIG["deckone"]["profiles"]["a"]["pages"][0]["keys"][0],
                                                           "3": {"name": "X", "action": {"type": "hotkey", "keys": "ctrl+m"}}}
    status, data = call(port, "POST", "/api/config", {"config": new})
    result = json.loads(data)
    assert status == 200 and result["backup"] and not [i for i in result["issues"] if i["level"] == "error"]
    saved = yaml.safe_load(cfg.read_text(encoding="utf-8"))
    assert set(saved["deckone"]["profiles"]["a"]["pages"][0]["keys"]) == {0, 3}
    _, listing = call(port, "GET", "/api/backups")
    assert json.loads(listing)["backups"]
    status, _ = call(port, "POST", "/api/restore", {"name": result["backup"]})
    assert status == 200
    restored = yaml.safe_load(cfg.read_text(encoding="utf-8"))
    assert set(restored["deckone"]["profiles"]["a"]["pages"][0]["keys"]) == {0}


def test_restore_rejects_path_traversal(gui):
    port, _ = gui
    assert call(port, "POST", "/api/restore", {"name": "../profiles.yaml"})[0] == 404


def test_validate_reports_problems(gui):
    port, _ = gui
    bad = json.loads(json.dumps(CONFIG))
    bad["deckone"]["profiles"]["a"]["pages"][0]["keys"]["0"]["action"] = {"type": "nonsense"}
    _, data = call(port, "POST", "/api/validate", {"config": bad})
    assert any(i["code"] == "action-unknown" for i in json.loads(data)["issues"])


def test_preview_returns_png(gui):
    port, _ = gui
    status, data = call(port, "POST", "/api/preview", {"key": {"name": "Hi", "action": {"type": "website", "url": "https://x.y"}, "icon": {"type": "generated"}}, "size": 120})
    assert status == 200 and Image.open(io.BytesIO(data)).size == (120, 120)


def test_upload_icon_is_normalised_to_png_and_stays_in_assets(gui, tmp_path):
    port, _ = gui
    buf = io.BytesIO()
    Image.new("RGB", (900, 600), "red").save(buf, "JPEG")
    status, data = call(port, "POST", "/api/upload-icon", {"filename": "../../evil name.jpg", "data_base64": base64.b64encode(buf.getvalue()).decode()})
    result = json.loads(data)
    assert status == 200 and result["path"].startswith("assets/custom-icons/")
    img = Image.open(tmp_path / result["path"])
    assert max(img.size) == 512 and img.format == "PNG"
    assert call(port, "POST", "/api/upload-icon", {"filename": "x.png", "data_base64": base64.b64encode(b"not an image").decode()})[0] == 500


def test_asset_endpoint_only_serves_images_inside_project(gui, tmp_path):
    port, _ = gui
    (tmp_path / "assets").mkdir()
    Image.new("RGB", (4, 4)).save(tmp_path / "assets" / "ok.png")
    (tmp_path / "secret.txt").write_text("secret")
    assert call(port, "GET", "/api/asset?path=assets/ok.png")[0] == 200
    assert call(port, "GET", "/api/asset?path=secret.txt")[0] == 404
    assert call(port, "GET", "/api/asset?path=../../etc/passwd")[0] == 404
