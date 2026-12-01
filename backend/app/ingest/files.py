"""Which files of a folder Sourcia reads: supported formats, minus noise and secrets.

Used by synced folders and by imports, so both see the same files.
"""

import os
import re
from collections.abc import Iterator
from fnmatch import fnmatch
from pathlib import Path

from .extract import SUPPORTED

# Folders that hold installed software or generated files, never company documents.
SKIP_DIRS = {"node_modules", "__macosx", "__pycache__", "site-packages", "bower_components"}
SKIP_DIR_SUFFIXES = (".app", ".framework", ".bundle", ".xcodeproj", ".xcworkspace", ".photoslibrary", ".pkg")

# Generated files with no useful text.
NOISE_FILES = (
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "cargo.lock",
    "composer.lock",
    "gemfile.lock",
    "*.min.js",
    "*.min.css",
    "*.map",
)

# Files that may hold secrets: never read, never sent to an AI service.
SECRET_FILES = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "id_rsa*",
    "id_ed25519*",
    "*.keychain",
    "credentials.json",
    "credentials.yaml",
    "credentials.yml",
    "secrets.json",
    "secrets.yaml",
    "secrets.yml",
    "secrets.toml",
    ".npmrc",
    ".pypirc",
    ".netrc",
)


def _skip_dir(name: str) -> bool:
    lower = name.lower()
    return name.startswith(".") or lower in SKIP_DIRS or lower.endswith(SKIP_DIR_SUFFIXES)


def is_excluded(name: str) -> bool:
    """Hidden or temporary files, generated noise and files that may hold secrets."""
    lower = name.lower()
    return name.startswith((".", "~$")) or any(fnmatch(lower, p) for p in NOISE_FILES + SECRET_FILES)


def is_supported(name: str) -> bool:
    """A file Sourcia reads: supported format and not excluded."""
    lower = name.lower()
    return not is_excluded(name) and "." in lower and lower.rsplit(".", 1)[1] in SUPPORTED


ICLOUD_PLACEHOLDER = re.compile(r"^\.(?P<name>.+)\.icloud$")


def walk(
    root: Path, max_bytes: int, unsupported: bool = False, placeholders: list[Path] | None = None
) -> Iterator[tuple[Path, Path]]:
    """(file, path relative to root) of every readable file under root, at any depth.
    Noise folders are not even entered, so a project with node_modules or .git stays fast.
    With `unsupported`, files in other formats are listed too (an import reports them as skipped).
    iCloud files kept online only (`.name.icloud`) are added to `placeholders` when their format is supported."""
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if not _skip_dir(d))
        for name in sorted(filenames):
            cloud_only = ICLOUD_PLACEHOLDER.match(name)
            if cloud_only:
                if placeholders is not None and is_supported(cloud_only.group("name")):
                    placeholders.append(Path(dirpath) / name)
                continue
            if is_excluded(name) or not (unsupported or is_supported(name)):
                continue
            path = Path(dirpath) / name
            try:
                if path.is_symlink() or not path.is_file() or path.stat().st_size > max_bytes:
                    continue
            except OSError:
                continue
            yield path, path.relative_to(root)
