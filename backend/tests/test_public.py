"""The public address of the console (Tailscale Funnel), with a simulated tailscale command."""

import json
import re
import subprocess

import pytest

from app import public


def _status(status: dict):
    def run(cli, *args, timeout=30):
        return subprocess.CompletedProcess(args, 0, json.dumps(status), "")

    return run


def _tailscale(tmp_path, output: str, code: int) -> str:
    """A fake tailscale command that prints what the real one prints for "funnel", then exits."""
    cli = tmp_path / "tailscale"
    cli.write_text(f"#!/bin/sh\necho \"$@\" > {tmp_path}/args\nprintf '%s' '{output}'\nexit {code}\n")
    cli.chmod(0o755)
    return str(cli)


def test_public_address(monkeypatch, tmp_path):
    cli = _tailscale(tmp_path, "Available on the internet\n", 0)
    monkeypatch.setattr(public, "_cli", lambda: cli)
    monkeypatch.setattr(
        public, "_run", _status({"BackendState": "Running", "Self": {"DNSName": "mac.tail1234.ts.net."}})
    )
    assert public.address(8000) == "https://mac.tail1234.ts.net"
    assert (tmp_path / "args").read_text().strip() == "funnel --bg 8000"


def test_funnel_to_allow_shows_the_link(monkeypatch, tmp_path, capsys):
    """The first time, Tailscale prints a page to allow Funnel: it is shown at once, not hidden."""
    asks = (
        "Funnel is not enabled on your tailnet.\nTo enable, visit:\n\n https://login.tailscale.com/f/funnel?node=abc\n"
    )
    cli = _tailscale(tmp_path, asks + "Success.\n", 0)
    monkeypatch.setattr(public, "_cli", lambda: cli)
    monkeypatch.setattr(public, "_run", _status({"BackendState": "Running", "Self": {"DNSName": "m.t.ts.net."}}))
    assert public.address(8000) == "https://m.t.ts.net"
    assert "https://login.tailscale.com/f/funnel?node=abc" in capsys.readouterr().out


def test_public_address_problems(monkeypatch, tmp_path):
    monkeypatch.setattr(public, "_cli", lambda: None)
    with pytest.raises(public.PublicError, match="not installed"):
        public.address(8000)

    monkeypatch.setattr(public, "_cli", lambda: "/usr/bin/tailscale")
    monkeypatch.setattr(public, "_run", _status({"BackendState": "NeedsLogin"}))
    with pytest.raises(public.PublicError, match="not signed in"):
        public.address(8000)

    cli = _tailscale(tmp_path, "Funnel is not available for this node\n", 1)
    monkeypatch.setattr(public, "_cli", lambda: cli)
    monkeypatch.setattr(public, "_run", _status({"BackendState": "Running", "Self": {"DNSName": "m.t.ts.net."}}))
    with pytest.raises(public.PublicError, match=re.escape("Funnel is not available")):
        public.address(8000)
