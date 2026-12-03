"""A public HTTPS address for the company console, with Tailscale Funnel.

The console runs on a computer of the company network; computers outside that network (at home, in another
office) cannot reach its local address. Tailscale Funnel gives this computer a stable public HTTPS address
(https://<computer>.<tailnet>.ts.net) that forwards to the console: nothing to open on the router, nothing
to install on the employees' computers. Tailscale has to be installed and signed in on the console's computer.
"""

import json
import shutil
import subprocess
import threading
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

    _start_funnel(cli, port)
    return f"https://{name}"


FUNNEL_WAIT = 10 * 60  # seconds left to allow Funnel in the browser, the first time


def _start_funnel(cli: str, port: int) -> None:
    """Turns Funnel on. The first time, Tailscale prints a page to allow Funnel for the tailnet and waits until
    it is done: its messages are shown as they come, so that the page can be opened."""
    proc = subprocess.Popen(
        [cli, "funnel", "--bg", str(port)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    timer = threading.Timer(FUNNEL_WAIT, proc.kill)
    timer.start()
    lines = []
    try:
        for line in proc.stdout:
            lines.append(line)
            if "https://login.tailscale.com" in line:
                link = next(w for w in line.split() if w.startswith("https://login.tailscale.com"))
                print(
                    f"\nTailscale asks to allow Funnel (once). Open this page, allow it, and the console starts:\n  {link}\n",
                    flush=True,
                )
            elif line.strip():
                print(f"  tailscale: {line.rstrip()}", flush=True)
        proc.wait()
    finally:
        timer.cancel()
    if proc.returncode != 0:
        raise PublicError(f"Tailscale Funnel could not start:\n{''.join(lines).strip()}")


def stop() -> None:
    """Turns Funnel off: this computer is no longer reachable from the internet."""
    cli = _cli()
    if cli:
        _run(cli, "funnel", "--https=443", "off")
