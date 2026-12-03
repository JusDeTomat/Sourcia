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
import socket
from pathlib import Path


def _token(data_dir: Path, env: str = "SOURCIA_DESKTOP_TOKEN", name: str = ".access_token") -> str:
    if os.environ.get(env):
        return os.environ[env]
    path = data_dir / name
    if not path.exists():
        data_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_urlsafe(24))
        path.chmod(0o600)
    return path.read_text().strip()


def network_names() -> list[str]:
    """The names and the address of this computer on the local network (to answer the other computers)."""
    names = {socket.gethostname(), socket.gethostname().split(".")[0]}
    names.add(socket.gethostname().split(".")[0] + ".local")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # no packet is sent: only picks the interface of the local network
            names.add(s.getsockname()[0])
    except OSError:
        pass
    return sorted(n.lower() for n in names if n and not n.startswith("127."))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Sourcia as a server, for a browser.")
    parser.add_argument("--host", default="127.0.0.1", help="address to listen on (0.0.0.0 in a container)")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--public", action="store_true", help="also reachable from outside the company network (Tailscale Funnel)"
    )
    args = parser.parse_args()

    _check_port(args.host, args.port)

    os.environ["SOURCIA_SERVER"] = "1"
    if args.host == "0.0.0.0" and not os.environ.get("SOURCIA_ALLOWED_HOSTS"):
        # Open to the network without a list of names: this computer's own names and address are enough.
        os.environ["SOURCIA_ALLOWED_HOSTS"] = ",".join(network_names())
    public_url = None
    if args.public:
        from .public import PublicError, address

        try:
            public_url = address(args.port)
        except PublicError as exc:
            raise SystemExit(str(exc)) from None
        public_host = public_url.removeprefix("https://")
        os.environ["SOURCIA_PUBLIC_HOST"] = public_host
        os.environ["SOURCIA_ALLOWED_HOSTS"] = ",".join(
            filter(None, [os.environ.get("SOURCIA_ALLOWED_HOSTS"), public_host])
        )
    data_dir = Path(os.environ.setdefault("SOURCIA_DATA_DIR", "./data"))
    token = _token(data_dir)
    os.environ["SOURCIA_DESKTOP_TOKEN"] = token
    # The company console (fleet of desktop apps, imposed settings) has its own link, for the administrator.
    admin_token = _token(data_dir, "SOURCIA_ADMIN_TOKEN", ".admin_token")
    os.environ["SOURCIA_ADMIN_TOKEN"] = admin_token

    import uvicorn

    if public_url:
        _use_public_address(public_url)
    _print_links(int(os.environ.get("SOURCIA_PUBLIC_PORT", args.port)), token, admin_token, public_url)
    # Behind Tailscale Funnel the requests come from this computer with the original scheme (https) in
    # X-Forwarded-Proto: trusted then, so that the addresses the console builds are right.
    uvicorn.run("app.main:app", host=args.host, port=args.port, proxy_headers=bool(public_url), log_level="warning")


def _check_port(host: str, port: int) -> None:
    """A port already taken (often a console started earlier and still running): said plainly, before
    printing links that would not work."""
    with socket.socket() as probe:
        # Like the server itself: connections of a server stopped a moment ago (TIME_WAIT) do not hold the port.
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, port))
        except OSError:
            raise SystemExit(
                f"Port {port} is already in use, probably by a Sourcia started earlier: stop it (Ctrl+C in its "
                f"terminal, or: lsof -ti tcp:{port} | xargs kill), or start on another port (make console PORT=8001)."
            ) from None


def _print_links(port: int, token: str, admin_token: str, public_url: str | None) -> None:
    from .config import get_settings

    s = get_settings()
    hosts = sorted(s.hosts - {"127.0.0.1", s.public_host})  # the public address has its own lines, without port
    print("Sourcia is running. Open it with:", flush=True)
    for host in hosts:
        print(f"  http://{host}:{port}/api/open?token={token}", flush=True)
    print("Company console (administrator only):", flush=True)
    for host in hosts:
        print(f"  http://{host}:{port}/api/admin/open?token={admin_token}", flush=True)
    if public_url:
        print(f"\nPublic address (from anywhere): {public_url}", flush=True)
        print(f"  Company console: {public_url}/api/admin/open?token={admin_token}", flush=True)
        print("  The install links and the apps now use this address; the shared documents stay inside.", flush=True)


def _use_public_address(url: str) -> None:
    """The deployment (install links, configuration files, apps) uses the public address from now on."""
    from . import console
    from .db import init_db

    init_db()
    d = console.deployment()
    if d["console_url"] != url:
        console.save_deployment(url, d["domains"])
        print(f"Deployment address: {d['console_url'] or '(none)'} -> {url}", flush=True)


if __name__ == "__main__":
    main()
