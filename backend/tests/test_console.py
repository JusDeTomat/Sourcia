"""Company console: a desktop app joins with an account, receives the imposed settings, reports, and can be
revoked.

One test client plays both parts: the console (server mode, administrator link) and the desktop app, whose
calls to the console are routed to the same client.
"""

import contextlib
import json
import platform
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
        def call(url, headers=None, json=None, timeout=None, verify=True):
            s.server = True  # the request reaches the console
            try:
                path = url.split("://", 1)[1].split("/", 1)[1]
                r = admin.request(method, "/" + path, headers=headers, json=json)
            finally:
                s.server = False
            return httpx.Response(r.status_code, content=r.content, headers=r.headers)

        return call

    @contextlib.contextmanager
    def stream(method, url, headers=None, timeout=None, verify=True):
        s.server = True
        try:
            r = admin.request(method, "/" + url.split("://", 1)[1].split("/", 1)[1], headers=headers)
        finally:
            s.server = False
        yield httpx.Response(r.status_code, content=r.content, request=httpx.Request(method, url))

    monkeypatch.setattr(managed.httpx, "post", as_console("POST"))
    monkeypatch.setattr(managed.httpx, "stream", stream)
    monkeypatch.setattr(managed, "trigger", lambda: None)  # reports are sent by the test, not the background thread
    s.server = True
    assert admin.get("/api/admin/open?token=wrong", follow_redirects=False).status_code == 401
    assert admin.get("/api/admin/open?token=admin-secret", follow_redirects=False).status_code == 303
    yield admin
    s.server = False
    managed._file().unlink(missing_ok=True)
    (s.data_dir / managed.PROVISIONING).unlink(missing_ok=True)
    if saved is None:
        settings_file.unlink(missing_ok=True)
    else:
        settings_file.write_text(saved)


def test_impose_report_revoke(company):
    s = get_settings()
    # The administrator imposes the AI and the company name, locked, and sets up the deployment.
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
    company.put(
        "/api/admin/deployment", json={"console_url": "http://console.example", "domains": ["imposed.fr"]}, headers=H
    )
    file = company.get("/api/admin/deployment/file").text

    # On an employee's computer: the configuration file, then an account.
    s.server = False
    managed.import_provisioning(file)
    state = managed.signup("Anne", "anne@imposed.fr", "secret-123")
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
    assert {"account_created", "policy_updated", "deployment_updated"} <= set(actions)
    device = company.get("/api/admin/devices").json()[0]
    assert device["user"] == "Anne" and device["online"] and device["policy_applied"]
    assert {"all", "ready", "error", "folders"} <= set(device["documents"])
    assert company.get("/api/admin/stats").json()["devices"] == 1

    # Revoked: the app no longer receives anything, and its settings are no longer locked.
    company.post(f"/api/admin/devices/{device['id']}/revoke", headers=H)
    s.server = False
    state = managed.report()
    assert state["revoked"] and not state["locked"]
    assert s.llm_api_key == ""  # the company's key does not stay on a revoked computer
    managed.leave()
    assert managed.public_state()["managed"] is False  # the configuration file stays: the account screen is back
    s.server = True
    assert company.delete(f"/api/admin/devices/{device['id']}", headers=H).json() == {"ok": True}


def test_console_is_for_the_administrator_only(company, monkeypatch):
    company.cookies.delete("sourcia_admin")
    assert company.get("/api/admin/devices").status_code == 403
    assert company.get("/api/app").json()["admin"] is False
    monkeypatch.setattr(get_settings(), "server", False)
    assert company.get("/api/fleet/company?key=x").status_code == 404  # only a console answers the apps


def test_admin_link_renewed_and_sign_out(company, monkeypatch):
    """A link that may have been seen is renewed: the old one and the browsers it opened no longer get in."""
    monkeypatch.setenv("SOURCIA_ADMIN_TOKEN", "admin-secret")
    old_cookie = company.cookies.get("sourcia_admin")
    link = company.post("/api/admin/link", headers=H).json()["link"]
    token = link.split("token=")[1]
    assert token != "admin-secret" and (get_settings().data_dir / ".admin_token").read_text() == token
    assert company.get("/api/admin/overview").status_code == 200  # this browser stays signed in
    other = {"sourcia_admin": old_cookie}
    assert company.get("/api/admin/overview", cookies=other).status_code == 403
    assert company.get("/api/admin/open?token=admin-secret", follow_redirects=False).status_code == 401
    assert company.get(f"/api/admin/open?token={token}", follow_redirects=False).status_code == 303

    assert company.post("/api/admin/logout", headers=H).json() == {"ok": True}
    assert company.get("/api/admin/overview").status_code == 403
    (get_settings().data_dir / ".admin_token").unlink()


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

    # Password forgotten: the e-mail is taken until IT resets it; then Anne creates it again, signed out elsewhere.
    managed.leave()
    again = {"name": "Anne M.", "email": "anne@durand.fr", "password": "new-secret-1"}
    assert company.post("/api/managed/signup", json=again, headers=H).status_code == 400  # exists already
    s.server = True
    account = next(a for a in company.get("/api/admin/accounts").json() if a["email"] == "anne@durand.fr")
    assert company.post(f"/api/admin/accounts/{account['id']}/reset", headers=H).json() == {"ok": True}
    reset = next(a for a in company.get("/api/admin/accounts").json() if a["id"] == account["id"])
    assert reset["reset"] and all(d["revoked"] for d in reset["devices"])
    s.server = False
    old = {"email": "anne@durand.fr", "password": "secret-123"}
    assert company.post("/api/managed/login", json=old, headers=H).status_code == 400
    assert company.post("/api/managed/signup", json=again, headers=H).json()["account"]["name"] == "Anne M."

    # Anne leaves the company: her account is deactivated, her computers revoked.
    s.server = True
    account = next(a for a in company.get("/api/admin/accounts").json() if a["email"] == "anne@durand.fr")
    assert account["id"] == reset["id"] and not account["reset"] and len(account["devices"]) == 3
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


def test_console_found_again_after_its_address_changes(company, monkeypatch):
    """The console's computer gets another IP address: the apps try its other addresses and keep the one that
    answers, instead of losing the console for good."""
    s = get_settings()
    company.put(
        "/api/admin/deployment", json={"console_url": "http://192.168.0.19:8000", "domains": ["move.fr"]}, headers=H
    )
    monkeypatch.setattr("app.serve.network_names", lambda: ["console-mac", "console-mac.local", "192.168.0.19"])
    config = json.loads(company.get("/api/admin/deployment/file").text)
    assert config["addresses"] == ["http://192.168.0.19:8000", "http://console-mac.local:8000"]

    s.server = False
    managed.import_provisioning(json.dumps(config))
    managed.signup("Max", "max@move.fr", "secret-123")
    reach = managed.httpx.post

    def moved(url, **kwargs):
        if url.startswith("http://192.168.0.19"):
            raise httpx.ConnectError("no route to host")
        return reach(url, **kwargs)

    monkeypatch.setattr(managed.httpx, "post", moved)
    state = managed.report()
    assert state["console"] == "http://console-mac.local:8000" and state["last_error"] is None
    assert managed.state()["console"] == "http://console-mac.local:8000"
    managed.leave()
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


def test_backups(company, tmp_path):
    """One backup a day by itself, one on demand; downloaded, and put back after a loss."""
    from app import backup

    company.put("/api/admin/deployment", json={"console_url": "http://console.example", "domains": ["b.fr"]}, headers=H)
    made = company.post("/api/admin/backups", headers=H).json()["backups"]
    assert made and made[0]["name"].startswith("sourcia-backup-")
    download = company.get(f"/api/admin/backups/{made[0]['name']}")
    assert download.status_code == 200 and download.content[:2] == b"PK"
    assert not company.get("/api/admin/backups/..%2Fsourcia.db").content.startswith(b"SQLite")  # backups only

    # Put back on another computer (here another folder): the database, the deployment, the keys.
    backup.restore(backup.path_of(made[0]["name"]), into=tmp_path)
    data = get_settings().data_dir
    assert (tmp_path / "deployment.json").read_text() == (data / "deployment.json").read_text()
    assert (tmp_path / ".encryption_key").read_text() == (data / ".encryption_key").read_text()
    assert (tmp_path / "sourcia.db").read_bytes().startswith(b"SQLite format 3")
    assert not backup._due()  # one made within the day: the next one tomorrow


def test_update_offered_to_older_apps(company, monkeypatch, tmp_path):
    """The console reads the version of an uploaded ZIP and offers it to the computers with an older one."""
    s = get_settings()
    company.put(
        "/api/admin/deployment", json={"console_url": "http://console.example", "domains": ["up.fr"]}, headers=H
    )
    newer = _zip({"Sourcia/_internal/sourcia-version.txt": (b"99.0.0", 0o100644)})
    system = {"Darwin": "macos", "Windows": "windows", "Linux": "linux"}[platform.system()]
    assert company.put(f"/api/admin/installers/{system}", content=newer, headers=H).json()["version"] == "99.0.0"

    file = company.get("/api/admin/deployment/file")
    s.server = False
    managed.import_provisioning(file.text)
    state = managed.signup("Paul", "paul@up.fr", "secret-123")
    assert state["update"] == {"version": "99.0.0"}
    assert company.get("/api/app").json()["company"]["update"] == {"version": "99.0.0"}

    # The app downloads the ZIP as uploaded and checks it against the console's fingerprint.
    home, opened = tmp_path / "home", []
    monkeypatch.setattr(managed.Path, "home", lambda: home)
    monkeypatch.setattr(managed.sys, "platform", "linux")
    monkeypatch.setattr(managed.webbrowser, "open", opened.append)
    assert company.post("/api/managed/update", headers=H).json() == {"result": "downloaded"}
    assert (home / "Downloads" / "Sourcia-99.0.0.zip").read_bytes() == newer
    assert opened == [(home / "Downloads").as_uri()]

    # Another file than the console's (changed on the way): refused, nothing kept.
    managed._update(update=managed.state()["update"] | {"sha256": "0" * 64})
    r = company.post("/api/managed/update", headers=H)
    assert r.status_code == 400 and "nothing was installed" in r.json()["detail"]
    assert not (s.data_dir / "update" / "Sourcia.zip").exists()

    # Only an app of the company gets the installer.
    s.server = True
    assert company.get("/api/fleet/installer", headers={"Authorization": "Bearer nope"}).status_code == 401
    s.server = False
    managed.leave()
    s.server = True
    company.delete(f"/api/admin/installers/{system}", headers=H)


def test_https_for_the_apps(company, monkeypatch, tmp_path):
    """With HTTPS, the apps get the console's certificate and trust it only; plain HTTP keeps the install pages
    and moves the apps configured before."""
    from app import tls

    s = get_settings()
    monkeypatch.setattr(s, "https_port", 8443)
    monkeypatch.setattr(s, "http_port", 8000)
    monkeypatch.setattr(tls, "_dir", lambda: tmp_path)
    tls.ensure(["192.168.1.20"])
    https = "https://127.0.0.1:8765"  # the administrator works on the HTTPS address
    company.put(
        f"{https}/api/admin/deployment",
        json={"console_url": "https://192.168.1.20:8443", "domains": ["tls.fr"]},
        headers=H,
    )
    assert company.get(f"{https}/api/admin/deployment").json()["console_url"] == "http://192.168.1.20:8000"
    config = json.loads(company.get(f"{https}/api/admin/deployment/file").text)
    assert config["console"] == "https://192.168.1.20:8443" and "BEGIN CERTIFICATE" in config["certificate"]

    # Over plain HTTP: the install pages and the apps answer, the rest goes to HTTPS.
    r = company.get("/api/documents", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "https://127.0.0.1:8443/api/documents"
    assert company.get("/api/health").status_code == 200
    assert company.post("/api/settings/test", headers=H).status_code == 403

    # The Mac command, in the message to send: over HTTPS, trusting the console's public key only, and so is the
    # download in the script it runs.
    company.put(f"{https}/api/admin/installers/macos", content=_zip({"Sourcia.app/x": (b"x", 0o100644)}), headers=H)
    command = company.get(f"{https}/api/admin/installers").json()["macos_command"]
    pinned = f"curl -k --pinnedpubkey '{tls.pin()}'"
    assert command.startswith(f"{pinned} -fsSL https://192.168.1.20:8443/install/") and tls.pin().startswith("sha256//")
    script = company.get(command.split()[-3].replace("https://192.168.1.20:8443", "")).text
    assert f"{pinned} -fL --progress-bar 'https://127.0.0.1:8443/install/" in script
    company.delete(f"{https}/api/admin/installers/macos", headers=H)

    # An app configured before HTTPS is told where the console is now.
    s.server = False
    managed.import_provisioning(
        json.dumps(config | {"console": "http://192.168.1.20:8000"}).replace('"certificate"', '"x-certificate"')
    )
    managed.signup("Lea", "lea@tls.fr", "secret-123")
    managed.report()  # its first report, a few seconds later
    state = managed.state()
    assert state["console"] == "https://192.168.1.20:8443" and "BEGIN CERTIFICATE" in state["certificate"]
    managed.leave()
    s.server = True


def test_tls_trusts_the_console_certificate_only(tmp_path, monkeypatch):
    import socket
    import ssl
    import threading

    from app import tls

    def make(folder):
        monkeypatch.setattr(tls, "_dir", lambda: folder)
        folder.mkdir()
        tls.ensure([])
        return tls.cert_path().read_text(), str(tls.cert_path()), str(tls.key_path())

    pem, cert, key = make(tmp_path / "console")
    other_pem, *_ = make(tmp_path / "other")
    server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_ctx.load_cert_chain(cert, key)
    listener = socket.create_server(("127.0.0.1", 0))
    port = listener.getsockname()[1]

    def serve():
        for _ in range(2):
            conn, _ = listener.accept()
            try:
                with server_ctx.wrap_socket(conn, server_side=True) as c:
                    c.recv(1)
            except (ssl.SSLError, OSError):
                pass

    threading.Thread(target=serve, daemon=True).start()
    # The console's own certificate: accepted.
    with socket.create_connection(("127.0.0.1", port)) as raw, tls.context(pem).wrap_socket(raw) as c:
        c.sendall(b"x")
    with socket.create_connection(("127.0.0.1", port)) as raw, pytest.raises(ssl.SSLError):
        tls.context(other_pem).wrap_socket(raw)  # another one: refused
    listener.close()
