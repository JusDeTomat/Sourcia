"""Server mode (Docker, NAS): the interface runs in a browser on another computer."""

from app.config import get_settings
from app.security import Guesses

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


def test_wrong_attempts_are_limited(client):
    for _ in range(Guesses.MAX):
        assert client.get("/api/open?token=wrong", follow_redirects=False).status_code == 401
    # Even the right link is refused for a while: guessing cannot go on.
    assert client.get("/api/open?token=test-token", follow_redirects=False).status_code == 429


def test_protective_headers_and_size(admin):
    r = admin.get("/api/health")
    assert r.headers["x-frame-options"] == "DENY" and "frame-ancestors 'none'" in r.headers["content-security-policy"]
    big = b"x" * (3 * 1024 * 1024)
    assert admin.put("/api/settings", content=big, headers=H | {"Content-Type": "application/json"}).status_code == 413
    # Sent in parts, without Content-Length: still counted.
    parts = (b"x" * 1024 for _ in range(3 * 1024))
    assert (
        admin.put("/api/settings", content=parts, headers=H | {"Content-Type": "application/json"}).status_code == 413
    )
    assert admin.get("/api/settings").status_code == 200  # an ordinary request goes through
