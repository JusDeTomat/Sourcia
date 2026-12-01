"""Cloud folders through rclone, with an `alias` remote standing in for a cloud drive."""

import time

import pytest

from app import remote

from .conftest import H

pytestmark = pytest.mark.skipif(remote.binary() is None, reason="rclone is not installed")


@pytest.fixture
def cloud_drive(tmp_path, monkeypatch):
    drive = tmp_path / "drive"
    (drive / "Sales" / "2026").mkdir(parents=True)
    (drive / "Sales" / "2026" / "prices.txt").write_text("The Atlas 200 pump costs 1,240 euros.")
    (drive / "Sales" / "offer.md").write_text("# Offer\nDelivery in 5 working days.")
    (drive / "Sales" / "setup.exe").write_bytes(b"MZ")  # unsupported: not copied
    (drive / "Sales" / ".env").write_text("TOKEN=secret")  # secret: never copied
    (drive / "Sales" / "node_modules").mkdir()
    (drive / "Sales" / "node_modules" / "readme.md").write_text("noise")
    (drive / "HR").mkdir()
    config = tmp_path / "rclone.conf"
    config.write_text(f"[team]\ntype = alias\nremote = {drive}\n")
    monkeypatch.setenv("RCLONE_CONFIG", str(config))
    return drive


def _wait(admin, folder_id, predicate):
    for _ in range(200):
        folder = next(f for f in admin.get("/api/folders").json() if f["id"] == folder_id)
        if predicate(folder):
            return folder
        time.sleep(0.05)
    raise AssertionError(folder)


def test_follow_a_cloud_folder(admin, cloud_drive):
    overview = admin.get("/api/remote").json()
    assert overview["installed"] and {"name": "team", "type": "alias", "label": "Alias"} in overview["remotes"]
    assert admin.get("/api/remote/dirs", params={"remote_name": "team"}).json()["dirs"] == ["HR", "Sales"]

    r = admin.post("/api/remote/folders", json={"remote": "team", "path": "Sales"}, headers=H)
    assert r.status_code == 200, r.text
    folder = _wait(admin, r.json()["id"], lambda f: not f["scanning"] and f["documents"] == 2)
    assert folder["name"] == "Sales" and folder["remote"]["remote"] == "team" and not folder["error"]

    mirror = remote.mirrors_dir() / next(iter(remote._load()))
    copied = sorted(p.relative_to(mirror).as_posix() for p in mirror.rglob("*") if p.is_file())
    assert copied == ["2026/prices.txt", "offer.md"]  # no program, no secret, no noise

    # A change in the cloud is picked up at the next copy; the copy never writes to the cloud.
    (cloud_drive / "Sales" / "offer.md").unlink()
    admin.post("/api/folders/sync", headers=H)
    _wait(admin, folder["id"], lambda f: f["documents"] == 1)
    assert (cloud_drive / "Sales" / "2026" / "prices.txt").exists()

    assert admin.delete(f"/api/folders/{folder['id']}", headers=H).status_code == 200
    assert not mirror.exists() and (cloud_drive / "Sales" / "2026" / "prices.txt").exists()
    assert remote._load() == {}


def test_unknown_remote(admin, cloud_drive):
    r = admin.post("/api/remote/folders", json={"remote": "nope", "path": ""}, headers=H)
    assert r.status_code == 400 and "rclone" in r.json()["detail"]


def test_rclone_missing(admin, monkeypatch):
    monkeypatch.setattr(remote, "binary", lambda: None)
    assert admin.get("/api/remote").json()["installed"] is False
    r = admin.post("/api/remote/connect", json={"type": "drive"}, headers=H)
    assert r.status_code == 400 and remote.install_hint() in r.json()["detail"]


def test_filters_follow_the_supported_formats():
    rules = remote._filters()
    assert "- .env" in rules and "- node_modules/**" in rules and rules[-2:] == ["--filter", "- *"]


def test_follow_twice(admin, cloud_drive):
    first = admin.post("/api/remote/folders", json={"remote": "team", "path": "HR"}, headers=H)
    again = admin.post("/api/remote/folders", json={"remote": "team", "path": "/HR/"}, headers=H)
    assert first.status_code == 200 and again.status_code == 409
    assert len(remote._load()) == 1  # the first copy is kept
    admin.delete(f"/api/folders/{first.json()['id']}", headers=H)


def test_connect_an_account(admin, cloud_drive, monkeypatch):
    """The sign-in runs `rclone config create` in the background; `alias` needs no browser, unlike Google Drive."""
    monkeypatch.setitem(remote.CONNECTABLE, "alias", "Alias")
    monkeypatch.setitem(remote.CONNECT_OPTIONS, "alias", ["remote", str(cloud_drive)])
    job = admin.post("/api/remote/connect", json={"type": "alias"}, headers=H).json()
    assert job["name"] == "alias" and job["state"] == "running"
    for _ in range(100):
        job = admin.get("/api/remote").json()["job"]
        if job["state"] != "running":
            break
        time.sleep(0.05)
    assert job["state"] == "done", job
    assert "alias" in {r["name"] for r in admin.get("/api/remote").json()["remotes"]}
    assert admin.post("/api/remote/connect", json={"type": "s3"}, headers=H).status_code == 400
