"""The small JSON files of the data folder (settings, console, cloud accounts…).

Read: a missing or damaged file gives the default. Written: whole and readable by this account only (written
next to it then renamed, so that a crash never leaves half a file).
"""

import json
import os
import tempfile
from pathlib import Path


def read(path: Path, default=None, encoding: str = "utf-8"):
    try:
        return json.loads(path.read_text(encoding=encoding))
    except (OSError, ValueError):
        return {} if default is None else default


def write(path: Path, data) -> None:
    # A temporary file of its own (mkstemp: created readable by this account only), so that two writes at
    # once never share it: the last one renamed wins, whole.
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
