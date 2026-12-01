"""Cloud storage reached through rclone (https://rclone.org): Google Drive, OneDrive, Dropbox, Box, S3, WebDAV…

Sourcia never talks to the provider itself: rclone signs in (in the browser, with the provider's own page) and
keeps the credentials in its own configuration, so Sourcia never sees a password. A followed cloud folder is
copied one way and read-only into data_dir/cloud/<id>, and that copy is synced like a folder of the computer.
Nothing is ever written to the cloud.
"""

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .config import get_settings
from .i18n import t
from .ingest.extract import SUPPORTED
from .ingest.files import NOISE_FILES, SECRET_FILES, SKIP_DIRS

log = logging.getLogger("sourcia.remote")

# Services that sign in through the browser: they can be connected from Sourcia in one click.
CONNECTABLE = {"drive": "Google Drive", "onedrive": "OneDrive", "dropbox": "Dropbox", "box": "Box", "pcloud": "pCloud"}
# Names shown for the other rclone services (configured with `rclone config`).
LABELS = CONNECTABLE | {
    "s3": "S3",
    "webdav": "WebDAV",
    "sftp": "SFTP",
    "ftp": "FTP",
    "smb": "SMB",
    "mega": "MEGA",
    "koofr": "Koofr",
    "protondrive": "Proton Drive",
    "sharefile": "ShareFile",
    "azureblob": "Azure Blob",
    "azurefiles": "Azure Files",
    "b2": "Backblaze B2",
    "swift": "Swift",
    "seafile": "Seafile",
    "yandex": "Yandex Disk",
    "zoho": "Zoho WorkDrive",
    "alias": "Alias",
    "local": "Local",
}
# Sourcia only reads: ask for read-only access where the provider offers it.
CONNECT_OPTIONS = {"drive": ["scope", "drive.readonly"]}
PULL_INTERVAL = 15 * 60  # seconds between two copies of a cloud folder
CONNECT_TIMEOUT = 5 * 60  # time left to sign in in the browser


def binary() -> str | None:
    """rclone's path. An app started from the Finder does not get the shell's PATH: look where installers put it."""
    found = shutil.which("rclone")
    if found:
        return found
    candidates = [
        "/opt/homebrew/bin/rclone",
        "/usr/local/bin/rclone",
        "/usr/bin/rclone",
        str(Path.home() / "bin" / "rclone"),
    ]
    if os.name == "nt":
        local = Path(os.environ.get("LOCALAPPDATA", ""))
        candidates += [
            str(local / "Microsoft" / "WinGet" / "Links" / "rclone.exe"),
            r"C:\Program Files\rclone\rclone.exe",
        ]
    return next((c for c in candidates if Path(c).is_file()), None)


def _run(*args: str, timeout: float = 60) -> subprocess.CompletedProcess:
    exe = binary()
    if not exe:
        raise RemoteError("rclone_missing")
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    return subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout, **flags)


class RemoteError(Exception):
    """`code` is an i18n key; `detail` the end of rclone's message, if any."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code, self.detail = code, detail


def _last_error(stderr: str) -> str:
    lines = [line.split("ERROR : ", 1)[-1].split("CRITICAL: ", 1)[-1].strip() for line in stderr.splitlines()]
    lines = [line for line in lines if line and "NOTICE" not in line]
    return (lines[-1] if lines else "")[:300]


# --- Accounts configured in rclone ---------------------------------------------------------------------


def remotes() -> list[dict]:
    """The remotes of rclone's configuration (shared with the user's own rclone)."""
    r = _run("listremotes", "--long")
    if r.returncode:
        raise RemoteError("rclone_failed", _last_error(r.stderr))
    out = []
    for line in r.stdout.splitlines():
        name, _, kind = line.partition(":")
        if name.strip():
            kind = kind.strip()
            out.append({"name": name.strip(), "type": kind, "label": LABELS.get(kind, kind)})
    return out


def _accounts_file() -> Path:
    return get_settings().data_dir / "cloud-accounts.json"


def _accounts() -> dict[str, list[str]]:
    """Accounts connected from Sourcia ("created") and accounts of the user's rclone hidden from Sourcia."""
    try:
        data = json.loads(_accounts_file().read_text())
    except (OSError, ValueError):
        data = {}
    return {"created": data.get("created", []), "hidden": data.get("hidden", [])}


def _save_accounts(data: dict[str, list[str]]) -> None:
    _accounts_file().write_text(json.dumps(data, indent=2))


def accounts() -> list[dict]:
    """The accounts shown in Sourcia, with `own` when Sourcia connected it (and may remove it from rclone)."""
    data = _accounts()
    return [r | {"own": r["name"] in data["created"]} for r in remotes() if r["name"] not in data["hidden"]]


def followed_by(name: str) -> list[Path]:
    """Local copies of the folders followed in an account."""
    return [mirrors_dir() / mirror_id for mirror_id, e in _load().items() if e["remote"] == name]


def disconnect(name: str) -> None:
    """Removes an account from Sourcia. An account connected from Sourcia is also removed from rclone's
    configuration; an account of the user's own rclone is only hidden (other tools may use it)."""
    _remote(name)
    data = _accounts()
    if name in data["created"]:
        r = _run("config", "delete", name)
        if r.returncode:
            raise RemoteError("rclone_failed", _last_error(r.stderr))
        data["created"].remove(name)
    elif name not in data["hidden"]:
        data["hidden"].append(name)
    _save_accounts(data)
    log.info("Disconnected %s", name)


def hidden() -> list[str]:
    """Accounts of the user's rclone hidden from Sourcia, that still exist."""
    names = {r["name"] for r in remotes()}
    return [n for n in _accounts()["hidden"] if n in names]


def show(name: str) -> None:
    data = _accounts()
    data["hidden"] = [n for n in data["hidden"] if n != name]
    _save_accounts(data)


def _remote(name: str) -> dict:
    found = next((r for r in remotes() if r["name"] == name), None)
    if not found:
        raise RemoteError("remote_not_found")
    return found


def _spec(name: str, path: str) -> str:
    return f"{name}:{path.strip('/')}"


def list_dirs(name: str, path: str = "") -> list[str]:
    """Folders directly inside `path` of a remote."""
    _remote(name)
    r = _run("lsjson", "--dirs-only", "--no-modtime", "--no-mimetype", _spec(name, path), timeout=90)
    if r.returncode:
        raise RemoteError("rclone_failed", _last_error(r.stderr))
    names = [d["Name"] for d in json.loads(r.stdout or "[]") if not d["Name"].startswith(".")]
    return sorted(names, key=str.lower)


@dataclass
class ConnectJob:
    kind: str
    name: str
    state: str = "running"  # running, done, error
    url: str = ""  # sign-in page, in case the browser did not open by itself
    error: str = ""


_job: ConnectJob | None = None
_job_lock = threading.Lock()


def connect_job() -> dict | None:
    return None if _job is None else _job.__dict__.copy()


def _free_name(kind: str) -> str:
    base = {"drive": "gdrive"}.get(kind, kind)
    taken = {r["name"] for r in remotes()}
    n, name = 1, base
    while name in taken:
        n += 1
        name = f"{base}{n}"
    return name


def connect(kind: str) -> dict:
    """Creates a remote of `kind`: rclone opens the provider's sign-in page in the browser and waits for it."""
    global _job
    if kind not in CONNECTABLE:
        raise RemoteError("remote_not_connectable")
    exe = binary()
    if not exe:
        raise RemoteError("rclone_missing")
    with _job_lock:
        if _job and _job.state == "running":
            raise RemoteError("remote_connect_running")
        _job = job = ConnectJob(kind, _free_name(kind))

    def run() -> None:
        output: list[str] = []
        proc = subprocess.Popen(
            [exe, "config", "create", job.name, kind, *CONNECT_OPTIONS.get(kind, [])],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        timer = threading.Timer(CONNECT_TIMEOUT, proc.kill)  # sign-in never finished in the browser
        timer.start()
        for line in proc.stdout:
            output.append(line)
            if m := re.search(r"(http://127\.0\.0\.1:\d+/auth\?state=\S+)", line):
                job.url = m.group(1)
        proc.wait()
        timed_out = not timer.is_alive()
        timer.cancel()
        try:
            created = proc.returncode == 0 and any(r["name"] == job.name for r in remotes())
        except RemoteError:
            created = False
        if created:
            data = _accounts()
            data["created"].append(job.name)
            data["hidden"] = [n for n in data["hidden"] if n != job.name]
            _save_accounts(data)
            job.state = "done"
            log.info("Connected %s as %s", kind, job.name)
            return
        detail = _last_error("".join(output))
        job.error = t("remote_connect_timeout") if timed_out else t("remote_connect_failed", error=detail or "?")
        job.state = "error"
        # A half-made remote (sign-in cancelled) would be listed as an account that does not work.
        _run("config", "delete", job.name)

    threading.Thread(target=run, name="sourcia-rclone-connect", daemon=True).start()
    return connect_job()


# --- Followed cloud folders (local copies) ---------------------------------------------------------------


def _store() -> Path:
    return get_settings().data_dir / "cloud.json"


def mirrors_dir() -> Path:
    return get_settings().data_dir / "cloud"


def _load() -> dict[str, dict]:
    try:
        return json.loads(_store().read_text())
    except (OSError, ValueError):
        return {}


_store_lock = threading.Lock()


def _save(entries: dict[str, dict]) -> None:
    tmp = _store().with_suffix(".tmp")
    tmp.write_text(json.dumps(entries, indent=2, ensure_ascii=False))
    tmp.replace(_store())


def _update(mirror_id: str, **fields) -> None:
    with _store_lock:
        entries = _load()
        if mirror_id in entries:
            entries[mirror_id].update(fields)
            _save(entries)


def _slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()[:60] or "cloud"


def add(name: str, path: str) -> tuple[Path, bool]:
    """Follows `path` of the remote `name`: the local folder that will hold its copy, and whether it is new."""
    remote = _remote(name)
    path = path.strip("/")
    with _store_lock:
        entries = _load()
        for mirror_id, e in entries.items():
            if e["remote"] == name and e["path"] == path:
                return mirrors_dir() / mirror_id, False
        base = _slug(f"{name} {path}")
        mirror_id, n = base, 1
        while mirror_id in entries or (mirrors_dir() / mirror_id).exists():
            n += 1
            mirror_id = f"{base}-{n}"
        entries[mirror_id] = {"remote": name, "path": path, "type": remote["type"], "last_pull": None, "error": None}
        (mirrors_dir() / mirror_id).mkdir(parents=True)
        _save(entries)
    return mirrors_dir() / mirror_id, True


def _id_of(folder: Path) -> str | None:
    folder = folder.resolve()
    root = mirrors_dir().resolve()
    return folder.name if folder.parent == root and folder.name in _load() else None


def info(folder: Path) -> dict | None:
    """What the interface shows for a folder that is a cloud copy (None for a folder of the computer)."""
    mirror_id = _id_of(folder)
    if not mirror_id:
        return None
    e = _load()[mirror_id]
    label = LABELS.get(e["type"], e["type"])
    return {
        "remote": e["remote"],
        "path": e["path"],
        "label": label,
        "name": e["path"].rsplit("/", 1)[-1] if e["path"] else f"{label} ({e['remote']})",
        "pulling": mirror_id in _pulling,
        "last_pull": e["last_pull"],
        "error": e["error"],
    }


def ready(folder: Path) -> bool:
    """A cloud copy is scanned once it has been copied entirely, never while rclone is writing into it."""
    mirror_id = _id_of(folder)
    return mirror_id is None or (mirror_id not in _pulling and _load()[mirror_id]["last_pull"] is not None)


def forget(folder: Path) -> None:
    """Stops following a cloud folder: deletes its local copy (the cloud itself is untouched)."""
    mirror_id = _id_of(folder)
    if not mirror_id:
        return
    with _store_lock:
        entries = _load()
        entries.pop(mirror_id, None)
        _save(entries)
    target = mirrors_dir() / mirror_id
    if target.resolve().parent == mirrors_dir().resolve():
        shutil.rmtree(target, ignore_errors=True)


def _filters() -> list[str]:
    """Only the files Sourcia reads are copied: supported formats, no noise, no secrets, no hidden files."""
    rules = ["- .*", "- .*/**", *(f"- {d}/**" for d in SKIP_DIRS), *(f"- {p}" for p in (*SECRET_FILES, *NOISE_FILES))]
    rules += [f"+ *.{{{','.join(sorted(SUPPORTED))}}}", "- *"]
    return [arg for rule in rules for arg in ("--filter", rule)]


_pulling: set[str] = set()


def pull(mirror_id: str) -> bool:
    """Copies the cloud folder into its local copy (one way: the cloud is only read)."""
    e = _load().get(mirror_id)
    target = mirrors_dir() / mirror_id
    if not e or not target.is_dir():
        return False
    _pulling.add(mirror_id)
    try:
        r = _run(
            "sync",
            _spec(e["remote"], e["path"]),
            str(target),
            *_filters(),
            "--ignore-case",
            "--delete-excluded",
            "--max-size",
            f"{get_settings().max_file_mb}M",
            "--retries",
            "2",
            "--drive-export-formats",
            "docx,xlsx,pptx",  # Google Docs, Sheets and Slides are read as Office files
            timeout=6 * 3600,
        )
        error = _last_error(r.stderr) if r.returncode else None
    except (OSError, subprocess.TimeoutExpired, RemoteError) as exc:
        error = getattr(exc, "detail", "") or str(exc)
    finally:
        _pulling.discard(mirror_id)
    if error:
        log.warning("Cloud copy of %s:%s failed: %s", e["remote"], e["path"], error)
        _update(mirror_id, error=error)
        return False
    _update(mirror_id, error=None, last_pull=datetime.now(UTC).isoformat())
    return True


def _due(e: dict) -> bool:
    if not e["last_pull"]:
        return True
    return (datetime.now(UTC) - datetime.fromisoformat(e["last_pull"])).total_seconds() >= PULL_INTERVAL


_wake = threading.Event()
_stop = threading.Event()
_force = threading.Event()


def trigger(force: bool = False) -> None:
    """Copies the cloud folders that are due (all of them with `force`)."""
    if force:
        _force.set()
    _wake.set()


def _loop() -> None:
    from . import sync

    while not _stop.is_set():
        force = _force.is_set()
        _force.clear()
        if binary():
            for mirror_id, e in _load().items():
                if _stop.is_set():
                    break
                if (force or _due(e)) and pull(mirror_id):
                    sync.scan_path(mirrors_dir() / mirror_id)
        _wake.wait(timeout=60)
        _wake.clear()


def start() -> None:
    _stop.clear()
    threading.Thread(target=_loop, name="sourcia-rclone", daemon=True).start()


def stop() -> None:
    _stop.set()
    _wake.set()


def install_hint() -> str:
    if sys.platform == "darwin":
        return "brew install rclone"
    if os.name == "nt":
        return "winget install Rclone.Rclone"
    return "sudo apt install rclone"
