"""Sourcia as a server (Docker, NAS, shared computer): the interface opens in a browser.

    uv run python -m app.serve                       # http://127.0.0.1:8000
    SOURCIA_ALLOWED_HOSTS=nas.local uv run python -m app.serve --host 0.0.0.0

Everyone who opens the access link printed at start-up uses Sourcia (one shared space, like the desktop
app). The token is kept in the data folder; set SOURCIA_DESKTOP_TOKEN to choose it, delete
`.access_token` to revoke the links already shared.
"""

import argparse
import os
import secrets
from pathlib import Path


def _token(data_dir: Path) -> str:
    if os.environ.get("SOURCIA_DESKTOP_TOKEN"):
        return os.environ["SOURCIA_DESKTOP_TOKEN"]
    path = data_dir / ".access_token"
    if not path.exists():
        data_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_urlsafe(24))
        path.chmod(0o600)
    return path.read_text().strip()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Sourcia as a server, for a browser.")
    parser.add_argument("--host", default="127.0.0.1", help="address to listen on (0.0.0.0 in a container)")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    os.environ["SOURCIA_SERVER"] = "1"
    data_dir = Path(os.environ.setdefault("SOURCIA_DATA_DIR", "./data"))
    token = _token(data_dir)
    os.environ["SOURCIA_DESKTOP_TOKEN"] = token

    import uvicorn

    from .config import get_settings

    port = int(os.environ.get("SOURCIA_PUBLIC_PORT", args.port))
    print("Sourcia is running. Open it with:", flush=True)
    for host in sorted(get_settings().hosts - {"127.0.0.1"}):
        print(f"  http://{host}:{port}/api/open?token={token}", flush=True)
    uvicorn.run("app.main:app", host=args.host, port=args.port, proxy_headers=False, log_level="warning")


if __name__ == "__main__":
    main()
