"""Company console: a desktop app enrolls, receives the imposed settings, reports, and can be revoked.

One test client plays both parts: the console (server mode, administrator link) and the desktop app, whose
calls to the console are routed to the same client.
"""

import subprocess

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
    assert managed.public_state() == {"managed": False, "provisioning": None}
    s.server = True
    assert company.delete(f"/api/admin/devices/{device['id']}", headers=H).json() == {"ok": True}


def test_console_is_for_the_administrator_only(company, monkeypatch):
    company.cookies.delete("sourcia_admin")
    assert company.get("/api/admin/devices").status_code == 403
    assert company.get("/api/app").json()["admin"] is False
    monkeypatch.setattr(get_settings(), "server", False)
    assert company.post("/api/fleet/enroll", json={"code": "x", "name": "y"}, headers=H).status_code == 404


def test_company_accounts(company):
    """IT sets up the deployment and distributes the configuration file; employees create their account in
    the software with their company e-mail, and get the company settings at once."""
    s = get_settings()
    policy = {
        "enabled": True,
        "lock": True,
        "company_name": "Durand Industries",
        "language": "",
        "llm_base_url": "",
        "llm_model": "",
        "embedding_model": "",
        "llm_api_key": None,
    }
    company.put("/api/admin/policy", json=policy, headers=H)
    d = company.put(
        "/api/admin/deployment", json={"console_url": "http://console.example", "domains": ["@Durand.fr"]}, headers=H
    ).json()
    assert d["domains"] == ["durand.fr"] and d["has_key"] and "key" not in d
    file = company.get("/api/admin/deployment/file")
    assert "attachment" in file.headers["content-disposition"]

    # On an employee's computer: the file is opened, an account is created.
    s.server = False
    state = company.post("/api/managed/provisioning", json={"content": file.text}, headers=H).json()
    assert state["provisioning"] == {
        "company": "Durand Industries",
        "console": "http://console.example",
        "domains": ["durand.fr"],
    }
    refused = company.post(
        "/api/managed/signup", json={"name": "Anne", "email": "anne@gmail.com", "password": "secret-123"}, headers=H
    )
    assert refused.status_code == 400 and "@durand.fr" in refused.json()["detail"]
    short = company.post(
        "/api/managed/signup", json={"name": "Anne", "email": "anne@durand.fr", "password": "abc"}, headers=H
    )
    assert short.status_code == 400
    state = company.post(
        "/api/managed/signup",
        json={"name": "Anne Martin", "email": "Anne@Durand.fr", "password": "secret-123"},
        headers=H,
    ).json()
    assert (
        state["managed"] and state["locked"] and state["account"] == {"name": "Anne Martin", "email": "anne@durand.fr"}
    )
    assert s.company_name == "Durand Industries" and company.get("/api/app").json()["onboarded"] is True

    # Another computer: signing in (a wrong password is refused).
    managed.leave()
    assert (
        company.post(
            "/api/managed/login", json={"email": "anne@durand.fr", "password": "wrong-pass"}, headers=H
        ).status_code
        == 400
    )
    assert company.post(
        "/api/managed/login", json={"email": "anne@durand.fr", "password": "secret-123"}, headers=H
    ).json()["managed"]

    # Anne leaves the company: her account is deactivated, her computers revoked.
    s.server = True
    account = company.get("/api/admin/accounts").json()[0]
    assert account["email"] == "anne@durand.fr" and len(account["devices"]) == 2
    company.post(f"/api/admin/accounts/{account['id']}/disable", headers=H)
    s.server = False
    assert managed.report()["revoked"]
    managed.leave()
    assert (
        company.post(
            "/api/managed/login", json={"email": "anne@durand.fr", "password": "secret-123"}, headers=H
        ).status_code
        == 400
    )
    (s.data_dir / managed.PROVISIONING).unlink()
    s.server = True


def _zip(entries: dict[str, tuple[bytes, int]]) -> bytes:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, (data, mode) in entries.items():
            info = zipfile.ZipInfo(name)
            info.external_attr = mode << 16
            z.writestr(info, data)
    return buf.getvalue()


def test_install_link(company):
    """IT uploads the software once; employees download it already configured from one link."""
    import io
    import json as jsonlib
    import zipfile

    company.put(
        "/api/admin/deployment", json={"console_url": "http://console.example", "domains": ["durand.fr"]}, headers=H
    )
    mac = _zip(
        {
            "Sourcia.app/Contents/MacOS/Sourcia": (b"binary", 0o100755),
            "Sourcia.app/Contents/Frameworks/static": (b"../Resources/static", 0o120755),  # a symbolic link
        }
    )
    win = _zip({"Sourcia/Sourcia.exe": (b"exe", 0o100644), "Sourcia/_internal/x.dll": (b"dll", 0o100644)})
    assert (
        company.put("/api/admin/installers/macos", content=mac, headers=H | {"X-File-Name": "Sourcia.zip"}).status_code
        == 200
    )
    assert company.put("/api/admin/installers/windows", content=win, headers=H).status_code == 200
    assert company.put("/api/admin/installers/linux", content=b"not a zip", headers=H).status_code == 400

    info = company.get("/api/admin/installers").json()
    assert set(info["available"]) == {"macos", "windows"}
    link = info["install_url"].removeprefix("http://console.example")
    page = company.get(link)
    assert page.status_code == 200 and f"{link}/macos" in page.text and f"{link}/linux" not in page.text
    assert company.get("/install/wrong-code").status_code == 404

    # On a Mac: one Terminal command, which macOS lets open the app (no browser download mark).
    command = f"curl -fsSL http://127.0.0.1:8765{link}/macos.sh | sh"
    assert command in page.text
    script = company.get(f"{link}/macos.sh")
    assert script.status_code == 200 and f"'http://127.0.0.1:8765{link}/macos'" in script.text
    assert subprocess.run(["sh", "-n"], input=script.text, text=True).returncode == 0  # valid shell
    assert company.get("/install/wrong-code/macos.sh").status_code == 404

    with zipfile.ZipFile(io.BytesIO(company.get(f"{link}/macos").content)) as z:
        config = jsonlib.loads(z.read("sourcia-entreprise.json"))  # next to Sourcia.app
        assert config["console"] == "http://console.example" and config["key"] and config["domains"] == ["durand.fr"]
        assert z.getinfo("Sourcia.app/Contents/MacOS/Sourcia").external_attr >> 16 == 0o100755
        assert z.getinfo("Sourcia.app/Contents/Frameworks/static").external_attr >> 16 == 0o120755
    with zipfile.ZipFile(io.BytesIO(company.get(f"{link}/windows").content)) as z:
        assert "Sourcia/sourcia-entreprise.json" in z.namelist()  # next to Sourcia.exe

    # A new key (a file leaked): the old link stops working.
    company.post("/api/admin/deployment/key", headers=H)
    assert company.get(link).status_code == 404
    for system in ("macos", "windows"):
        company.delete(f"/api/admin/installers/{system}", headers=H)


def test_public_address_is_given_back(company):
    """A console started with a public address hands it out while it runs, then the local one again."""
    from app import console

    console.save_deployment("http://localhost:8000", ["durand.fr"])
    assert console.use_public_address("https://mac.tail1.ts.net") == "http://localhost:8000"
    assert console.use_public_address("https://mac.tail1.ts.net") is None  # started again: nothing to change
    assert console.deployment()["console_url"] == "https://mac.tail1.ts.net"
    assert console.leave_public_address() == "http://localhost:8000"
    assert console.leave_public_address() is None
    assert console.deployment()["console_url"] == "http://localhost:8000"

    # An address the administrator sets meanwhile is theirs: kept when the public address goes.
    console.use_public_address("https://mac.tail1.ts.net")
    console.save_deployment("http://console.durand.fr", ["durand.fr"])
    assert console.leave_public_address() is None
    assert console.deployment()["console_url"] == "http://console.durand.fr"
