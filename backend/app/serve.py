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
    parser.add_argument("--https-port", type=int, default=0, help="also HTTPS on this port, for the company's apps")
    args = parser.parse_args()

    _check_port(args.host, args.port)
    if args.https_port:
        _check_port(args.host, args.https_port)

    os.environ["SOURCIA_SERVER"] = "1"
    if args.host == "0.0.0.0" and not os.environ.get("SOURCIA_ALLOWED_HOSTS"):
        # Open to the network without a list of names: this computer's own names and address are enough.
        os.environ["SOURCIA_ALLOWED_HOSTS"] = ",".join(network_names())
    data_dir = Path(os.environ.setdefault("SOURCIA_DATA_DIR", "./data"))
    token = _token(data_dir)
    os.environ["SOURCIA_DESKTOP_TOKEN"] = token
    # The company console (fleet of desktop apps, imposed settings) has its own link, for the administrator.
    admin_token = _token(data_dir, "SOURCIA_ADMIN_TOKEN", ".admin_token")
    os.environ["SOURCIA_ADMIN_TOKEN"] = admin_token

    if args.https_port:
        from . import tls

        os.environ["SOURCIA_HTTPS_PORT"] = str(args.https_port)
        os.environ["SOURCIA_HTTP_PORT"] = str(args.port)
        tls.ensure(os.environ.get("SOURCIA_ALLOWED_HOSTS", "").split(","))

    _print_links(int(os.environ.get("SOURCIA_PUBLIC_PORT", args.port)), token, admin_token, args.https_port)
    _run(args.host, args.port, args.https_port)


def _run(host: str, port: int, https_port: int) -> None:
    """One server, or two in the same process with HTTPS: HTTP (install page, apps configured before HTTPS) and
    HTTPS (the apps, the console)."""
    import asyncio

    import uvicorn

    options = {"proxy_headers": False, "log_level": "warning"}
    if not https_port:
        uvicorn.run("app.main:app", host=host, port=port, **options)
        return
    from . import tls
    from .main import app

    servers = [
        uvicorn.Server(uvicorn.Config(app, host=host, port=port, lifespan="on", **options)),
        uvicorn.Server(
            uvicorn.Config(
                app,
                host=host,
                port=https_port,
                lifespan="off",  # the background tasks run once, with the first server
                ssl_certfile=str(tls.cert_path()),
                ssl_keyfile=str(tls.key_path()),
                **options,
            )
        ),
    ]

    async def both() -> None:
        await asyncio.gather(*(s.serve() for s in servers))

    asyncio.run(both())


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


def _print_links(port: int, token: str, admin_token: str, https_port: int = 0) -> None:
    from .config import get_settings

    # With HTTPS, the links open there (the browser asks once to accept the console's own certificate).
    base = f"https://{{host}}:{https_port}" if https_port else f"http://{{host}}:{port}"
    hosts = sorted(get_settings().hosts - {"127.0.0.1"})
    print("Sourcia is running. Open it with:", flush=True)
    for host in hosts:
        print(f"  {base.format(host=host)}/api/open?token={token}", flush=True)
    print("Company console (administrator only):", flush=True)
    for host in hosts:
        print(f"  {base.format(host=host)}/api/admin/open?token={admin_token}", flush=True)
    if https_port:
        print(
            f"HTTPS on port {https_port} for the apps and the console; the install pages stay on port {port}.",
            flush=True,
        )


if __name__ == "__main__":
    main()
