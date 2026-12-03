"""Installers hosted by the company console, given to the employees already configured.

The IT department uploads the software once per system (a ZIP of Sourcia.app, of the Windows folder…). The
install page (/install/<code>) offers it to the employees: each download is the same ZIP with the company's
configuration file (sourcia-entreprise.json) added next to the app, so that the software opens on the account
screen with nothing else to do.
"""

import hashlib
import hmac
import io
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from . import console
from .config import get_settings

SYSTEMS = {"macos": "macOS", "windows": "Windows", "linux": "Linux"}
MAX_SIZE = 1024 * 1024 * 1024  # 1 GB


def _dir() -> Path:
    path = get_settings().data_dir / "installers"
    path.mkdir(exist_ok=True)
    return path


def path_of(system: str) -> Path:
    return _dir() / f"sourcia-{system}.zip"


def available() -> dict:
    """{system: {size, uploaded_at, name}} for the installers uploaded."""
    out = {}
    for system in SYSTEMS:
        path = path_of(system)
        if path.exists():
            meta_file = path.with_suffix(".json")
            meta = json.loads(meta_file.read_text()) if meta_file.exists() else {}
            out[system] = {
                "size": path.stat().st_size,
                "uploaded_at": meta.get("uploaded_at"),
                "name": meta.get("name", path.name),
            }
    return out


def partial_path(system: str) -> Path:
    return path_of(system).with_suffix(".part")


def finish(system: str, name: str) -> dict:
    """Keeps an uploaded installer once it is entirely written (a ZIP, checked)."""
    partial = partial_path(system)
    if not zipfile.is_zipfile(partial):
        partial.unlink(missing_ok=True)
        raise ValueError("installer_not_zip")
    partial.replace(path_of(system))
    path_of(system).with_suffix(".json").write_text(
        json.dumps({"name": name, "uploaded_at": datetime.now(UTC).isoformat()})
    )
    return available()[system]


def remove(system: str) -> None:
    path_of(system).unlink(missing_ok=True)
    path_of(system).with_suffix(".json").unlink(missing_ok=True)


def install_code() -> str | None:
    """The code of the install link: derived from the deployment key, so renewing the key changes the link."""
    key = console.deployment(with_key=True).get("key")
    if not key:
        return None
    return hmac.new(key.encode(), b"install", hashlib.sha256).hexdigest()[:20]


def code_ok(code: str) -> bool:
    expected = install_code()
    return bool(expected) and hmac.compare_digest(code, expected)


def configuration() -> bytes:
    d = console.deployment(with_key=True)
    return json.dumps(
        {
            "sourcia": 1,
            "company": console.policy()["company_name"],
            "console": d["console_url"],
            "key": d["key"],
            "domains": d["domains"],
        },
        indent=2,
        ensure_ascii=False,
    ).encode()


def configured_zip(system: str):
    """The uploaded ZIP with the configuration file added next to the app (entries copied as they are:
    permissions and symbolic links of the macOS app are kept)."""
    config = configuration()
    buffer = io.BytesIO()
    with zipfile.ZipFile(path_of(system)) as source, zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as out:
        names = [n for n in source.namelist() if not n.startswith("__MACOSX")]
        top = {n.split("/", 1)[0] for n in names}
        # macOS: next to Sourcia.app (a file inside the app would break its signature). Windows and Linux: in the
        # app's folder, next to the program, when the ZIP holds that folder.
        folder = next(iter(top)) if len(top) == 1 and not next(iter(top)).endswith(".app") and len(names) > 1 else ""
        base = f"{folder}/" if folder else ""
        for info in source.infolist():
            if info.filename.startswith("__MACOSX") or info.filename.endswith("sourcia-entreprise.json"):
                continue
            out.writestr(info, source.read(info.filename))
        entry = zipfile.ZipInfo(base + "sourcia-entreprise.json", date_time=datetime.now().timetuple()[:6])
        entry.external_attr = 0o644 << 16
        out.writestr(entry, config, compress_type=zipfile.ZIP_DEFLATED)
    buffer.seek(0)
    return buffer
