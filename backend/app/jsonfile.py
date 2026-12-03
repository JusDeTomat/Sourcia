"""The small JSON files of the data folder (settings, console, cloud accounts…).

Read: a missing or damaged file gives the default. Written: whole and readable by this account only (written
next to it then renamed, so that a crash never leaves half a file).
"""

import json
import os
from pathlib import Path


def read(path: Path, default=None, encoding: str = "utf-8"):
    try:
        return json.loads(path.read_text(encoding=encoding))
    except (OSError, ValueError):
        return {} if default is None else default


def write(path: Path, data) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    tmp.replace(path)
