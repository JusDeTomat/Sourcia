"""Server mode (Docker, NAS): the interface runs in a browser on another computer."""

from app.config import get_settings

from .conftest import H


def test_hosts(admin, monkeypatch):
    assert admin.get("/api/health", headers={"Host": "nas.local:8000"}).status_code == 403
    monkeypatch.setattr(get_settings(), "allowed_hosts", "NAS.local, 192.168.1.20")
    assert admin.get("/api/health", headers={"Host": "nas.local:8000"}).status_code == 200
    assert admin.get("/api/health", headers={"Host": "192.168.1.20"}).status_code == 200
    assert admin.get("/api/health", headers={"Host": "evil.example"}).status_code == 403


def test_browser_instead_of_desktop(admin, monkeypatch):
    files = {"files": ("server-delivery.txt", b"Delivery takes 5 working days.", "text/plain")}
    admin.post("/api/documents/upload", files=files, data={"paths": "server-delivery.txt"}, headers=H)
    doc = next(d for d in admin.get("/api/documents").json()["documents"] if d["name"] == "server-delivery.txt")
    monkeypatch.setattr(get_settings(), "server", True)
    assert admin.get("/api/app").json()["server"] is True
    r = admin.get(f"/api/documents/{doc['id']}/file")
    assert r.content == b"Delivery takes 5 working days." and "attachment" in r.headers["content-disposition"]
    # Opening an application or Finder would happen on the server, not in front of the user.
    assert admin.post(f"/api/documents/{doc['id']}/open", headers=H).status_code == 400
    assert admin.post("/api/app/reveal-data", headers=H).status_code == 400
    assert admin.post("/api/remote/connect", json={"type": "drive"}, headers=H).status_code == 400
