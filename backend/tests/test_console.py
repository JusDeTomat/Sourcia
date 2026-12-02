"""Company console: a desktop app enrolls, receives the imposed settings, reports, and can be revoked.

One test client plays both parts: the console (server mode, administrator link) and the desktop app, whose
calls to the console are routed to the same client.
"""

import httpx
import pytest

from app import managed
from app.config import get_settings

from .conftest import H


@pytest.fixture
def company(admin, monkeypatch):
    s = get_settings()
    for key in (
        "server",
        "admin_token",
        "company_name",
        "language",
        "llm_base_url",
        "llm_model",
        "embedding_model",
        "llm_api_key",
    ):
        monkeypatch.setattr(s, key, getattr(s, key))
    settings_file = s.data_dir / "settings.json"
    saved = settings_file.read_text() if settings_file.exists() else None
    s.admin_token = "admin-secret"

    def as_console(method):
        def call(url, headers=None, json=None, timeout=None):
            s.server = True  # the request reaches the console
            try:
                path = url.split("://", 1)[1].split("/", 1)[1]
                r = admin.request(method, "/" + path, headers=headers, json=json)
            finally:
                s.server = False
            return httpx.Response(r.status_code, content=r.content, headers=r.headers)

        return call

    monkeypatch.setattr(managed.httpx, "post", as_console("POST"))
    monkeypatch.setattr(managed, "trigger", lambda: None)  # reports are sent by the test, not the background thread
    s.server = True
    assert admin.get("/api/admin/open?token=wrong", follow_redirects=False).status_code == 401
    assert admin.get("/api/admin/open?token=admin-secret", follow_redirects=False).status_code == 303
    yield admin
    s.server = False
    managed._file().unlink(missing_ok=True)
    if saved is None:
        settings_file.unlink(missing_ok=True)
    else:
        settings_file.write_text(saved)


def test_enroll_impose_report_revoke(company):
    s = get_settings()
    # The administrator imposes the AI and the company name, locked, and creates a code.
    policy = {
        "enabled": True,
        "lock": True,
        "company_name": "Durand Industries",
        "language": "",
        "llm_base_url": "http://localhost:11434/v1",
        "llm_model": "qwen2.5:7b",
        "embedding_model": "",
        "llm_api_key": "imposed-key",
    }
    p = company.put("/api/admin/policy", json=policy, headers=H).json()
    assert p["lock"] and p["has_api_key"] and "llm_api_key" not in p
    code = company.post("/api/admin/codes", json={"label": "Sales team", "days": 7}, headers=H).json()["code"]

    # On an employee's computer.
    s.server = False
    with pytest.raises(managed.ManagedError):
        managed.enroll("console.example", "AAAA-BBBB-CCCC", "Anne")
    state = managed.enroll("console.example", code, "Anne")
    assert state["managed"] and state["locked"] and not state["revoked"]
    assert (s.company_name, s.llm_model, s.llm_api_key) == ("Durand Industries", "qwen2.5:7b", "imposed-key")
    assert company.get("/api/settings").json()["locked"] is True
    form = company.get("/api/settings").json() | {"llm_model": "another-model", "llm_api_key": None}
    assert company.put("/api/settings", json=form, headers=H).status_code == 403

    state = managed.report()
    assert state["last_error"] is None and state["last_report"]

    # Back on the console: the app is listed, with its documents, and counts in the company statistics.
    s.server = True
    home = company.get("/api/admin/overview").json()
    assert home["devices"]["active"] == 1 and home["devices"]["online"] == 1 and home["policy"]["lock"]
    detail = company.get(f"/api/admin/devices/{home['recent'][0]['id']}").json()
    assert detail["user"] == "Anne" and len(detail["stats"]["timeline"]) == 30
    assert len(company.get("/api/admin/stats").json()["timeline"]) == 30
    actions = [e["action"] for e in company.get("/api/admin/journal").json()]
    assert {"device_enrolled", "policy_updated", "enrollment_code_created"} <= set(actions)
    device = company.get("/api/admin/devices").json()[0]
    assert device["user"] == "Anne" and device["online"] and device["policy_applied"]
    assert {"all", "ready", "error", "folders"} <= set(device["documents"])
    assert company.get("/api/admin/stats").json()["devices"] == 1
    assert company.get("/api/admin/codes").json()[0]["uses"] == 1

    # Revoked: the app no longer receives anything, and its settings are no longer locked.
    company.post(f"/api/admin/devices/{device['id']}/revoke", headers=H)
    s.server = False
    state = managed.report()
    assert state["revoked"] and not state["locked"]
    assert s.llm_api_key == ""  # the company's key does not stay on a revoked computer
    managed.leave()
    assert managed.public_state() == {"managed": False}
    s.server = True
    assert company.delete(f"/api/admin/devices/{device['id']}", headers=H).json() == {"ok": True}


def test_console_is_for_the_administrator_only(company, monkeypatch):
    company.cookies.delete("sourcia_admin")
    assert company.get("/api/admin/devices").status_code == 403
    assert company.get("/api/app").json()["admin"] is False
    monkeypatch.setattr(get_settings(), "server", False)
    assert company.post("/api/fleet/enroll", json={"code": "x", "name": "y"}, headers=H).status_code == 404
