"""A public HTTPS address for the company console, with Tailscale Funnel.

The console runs on a computer of the company network; computers outside that network (at home, in another
office) cannot reach its local address. Tailscale Funnel gives this computer a stable public HTTPS address
(https://<computer>.<tailnet>.ts.net) that forwards to the console: nothing to open on the router, nothing
to install on the employees' computers. Tailscale has to be installed and signed in on the console's computer.
"""

import json
import shutil
import subprocess
from pathlib import Path


class PublicError(Exception):
    pass


def _cli() -> str | None:
    """The tailscale command: in the PATH (Homebrew, Linux) or inside the macOS app."""
    found = shutil.which("tailscale")
    if found:
        return found
    app = Path("/Applications/Tailscale.app/Contents/MacOS/Tailscale")
    return str(app) if app.exists() else None


def _run(cli: str, *args: str, timeout: float = 30) -> subprocess.CompletedProcess:
    return subprocess.run([cli, *args], capture_output=True, text=True, timeout=timeout)


def address(port: int) -> str:
    """Turns Funnel on for the console's port and returns the public address (https://….ts.net)."""
    cli = _cli()
    if not cli:
        raise PublicError(
            "Tailscale is not installed. Install it (brew install --cask tailscale-app, or https://tailscale.com/download), "
            "open it and sign in, then run this command again."
        )
    status = _run(cli, "status", "--json")
    try:
        data = json.loads(status.stdout)
    except ValueError:
        raise PublicError(
            f"Tailscale does not answer ({status.stderr.strip() or status.stdout.strip()}). Open the Tailscale app."
        ) from None
    if data.get("BackendState") != "Running":
        raise PublicError("Tailscale is not signed in: open the Tailscale app, sign in, then run this command again.")
    name = (data.get("Self") or {}).get("DNSName", "").rstrip(".")
    if not name:
        raise PublicError("Tailscale gives no name to this computer: check MagicDNS in the Tailscale admin console.")

    funnel = _run(cli, "funnel", "--bg", str(port), timeout=60)
    output = f"{funnel.stdout}\n{funnel.stderr}"
    if funnel.returncode != 0:
        # The first time, Funnel must be allowed for the tailnet: Tailscale prints the page that does it.
        link = next((w for w in output.split() if w.startswith("https://login.tailscale.com")), None)
        hint = f" Allow it on this page, then run this command again: {link}" if link else ""
        raise PublicError(f"Tailscale Funnel could not start.{hint}\n{output.strip()}")
    return f"https://{name}"


def stop(port: int) -> None:
    cli = _cli()
    if cli:
        _run(cli, "funnel", "--https=443", "off")
