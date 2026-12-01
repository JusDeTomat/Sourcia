"""Cloud storage folders kept on the computer by the providers' own apps.

iCloud Drive, Google Drive, OneDrive, Dropbox and Box all mirror their files into a local folder. Sourcia finds
these folders and syncs them like any other folder: no account, no API key, and the files only travel through the
provider's app.

Files kept "online only" are handled per provider: iCloud Drive shows them as hidden `.name.icloud` placeholders,
which Sourcia asks iCloud to download (they are indexed at the next sync); the File Provider folders of the other
providers download a file as soon as it is read.
"""

import logging
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger("sourcia.cloud")

PROVIDERS = {
    "icloud": "iCloud Drive",
    "google": "Google Drive",
    "onedrive": "OneDrive",
    "dropbox": "Dropbox",
    "box": "Box",
}

ICLOUD_PLACEHOLDER = re.compile(r"^\.(?P<name>.+)\.icloud$")


@dataclass
class CloudFolder:
    provider: str  # key of PROVIDERS
    account: str  # e-mail or business name when the provider shows it, else ""
    path: Path

    @property
    def label(self) -> str:
        return PROVIDERS[self.provider] + (f" ({self.account})" if self.account else "")


_NAME = re.compile(r"^(?P<p>googledrive|google drive|onedrive|dropbox|box)(?:$|[-_ (](?P<account>.*))", re.I)
_NAME_TO_PROVIDER = {
    "googledrive": "google",
    "google drive": "google",
    "onedrive": "onedrive",
    "dropbox": "dropbox",
    "box": "box",
}


def _provider_from_name(name: str) -> tuple[str, str] | None:
    """Provider and account from a folder name such as "GoogleDrive-anne@company.fr" or "OneDrive - Company"."""
    m = _NAME.match(name.strip())
    if not m:
        return None
    account = (m.group("account") or "").strip(" -_()")
    return _NAME_TO_PROVIDER[m.group("p").lower()], account


def detect(home: Path | None = None) -> list[CloudFolder]:
    """Cloud folders present on this computer."""
    home = home or Path.home()
    found: list[CloudFolder] = []

    def add(provider: str, account: str, path: Path) -> None:
        if path.is_dir() and all(f.path.resolve() != path.resolve() for f in found):
            found.append(CloudFolder(provider, account, path))

    if sys.platform == "darwin":
        add("icloud", "", home / "Library" / "Mobile Documents" / "com~apple~CloudDocs")
        storage = home / "Library" / "CloudStorage"
        if storage.is_dir():
            for entry in sorted(storage.iterdir()):
                match = _provider_from_name(entry.name)
                if not match:
                    continue
                provider, account = match
                # Google Drive puts the files under "My Drive" (localised) next to "Shared drives".
                inner = (
                    [p for p in entry.iterdir() if p.is_dir() and not p.name.startswith(".")]
                    if provider == "google"
                    else []
                )
                if provider == "google" and inner:
                    for p in inner:
                        add(provider, f"{account} · {p.name}" if account else p.name, p)
                else:
                    add(provider, account, entry)
    elif os.name == "nt":
        add("icloud", "", home / "iCloudDrive")
        for env in ("OneDriveCommercial", "OneDriveConsumer", "OneDrive"):
            if os.environ.get(env):
                add("onedrive", "", Path(os.environ[env]))
        drive = Path("G:/My Drive")
        if drive.exists():
            add("google", "", drive)

    # Folders in the home directory (older apps on macOS, and Windows / Linux).
    if home.is_dir():
        for entry in sorted(home.iterdir()):
            if entry.is_dir() and not entry.name.startswith("."):
                match = _provider_from_name(entry.name)
                if match:
                    add(*match, entry)
    return found


def provider_of(path: Path, folders: list[CloudFolder] | None = None) -> CloudFolder | None:
    """The cloud folder that contains `path`, if any."""
    folders = folders if folders is not None else detect()
    resolved = path.resolve()
    for f in folders:
        root = f.path.resolve()
        if resolved == root or root in resolved.parents:
            return f
    return None


def request_download(placeholder: Path) -> None:
    """Asks iCloud to download a file that is only in the cloud (no wait: it is picked up at the next sync)."""
    match = ICLOUD_PLACEHOLDER.match(placeholder.name)
    if not match or sys.platform != "darwin":
        return
    real = placeholder.with_name(match.group("name"))
    try:
        subprocess.Popen(["brctl", "download", str(real)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        log.warning("Could not ask iCloud to download %s", real)
