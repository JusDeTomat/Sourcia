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


def test_public_address_only_offers_the_console(admin, monkeypatch):
    """Behind Tailscale Funnel the console answers the employees' apps; the shared documents stay inside."""
    monkeypatch.setattr(get_settings(), "allowed_hosts", "mac.tail1.ts.net")
    monkeypatch.setattr(get_settings(), "public_host", "mac.tail1.ts.net")
    public = {"Host": "mac.tail1.ts.net"}
    assert admin.get("/api/health", headers=public).status_code == 200
    assert admin.get("/api/app", headers=public).status_code == 200
    assert admin.get("/api/admin/policy", headers=public).status_code in (403, 404)  # console: its own link
    assert admin.get("/api/documents", headers=public).status_code == 404
    assert admin.get("/api/open?token=test-token", headers=public, follow_redirects=False).status_code == 404
    assert admin.get("/api/documents").status_code == 200  # from the company network: as before


def test_protective_headers_and_size(admin):
    r = admin.get("/api/health")
    assert r.headers["x-frame-options"] == "DENY" and "frame-ancestors 'none'" in r.headers["content-security-policy"]
    big = b"x" * (3 * 1024 * 1024)
    assert admin.put("/api/settings", content=big, headers=H | {"Content-Type": "application/json"}).status_code == 413
