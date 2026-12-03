"""The public address of the console (Tailscale Funnel), with a simulated tailscale command."""

import json
import re
import subprocess

import pytest

from app import public


def _fake(status: dict, funnel_code: int = 0, funnel_out: str = ""):
    calls = []

    def run(cli, *args, timeout=30):
        calls.append(args)
        if args[0] == "status":
            return subprocess.CompletedProcess(args, 0, json.dumps(status), "")
        return subprocess.CompletedProcess(args, funnel_code, funnel_out, "")

    return run, calls


def test_public_address(monkeypatch):
    monkeypatch.setattr(public, "_cli", lambda: "/usr/bin/tailscale")
    run, calls = _fake({"BackendState": "Running", "Self": {"DNSName": "mac-de-mathis.tail1234.ts.net."}})
    monkeypatch.setattr(public, "_run", run)
    assert public.address(8000) == "https://mac-de-mathis.tail1234.ts.net"
    assert ("funnel", "--bg", "8000") in calls


def test_public_address_problems(monkeypatch):
    monkeypatch.setattr(public, "_cli", lambda: None)
    with pytest.raises(public.PublicError, match="not installed"):
        public.address(8000)

    monkeypatch.setattr(public, "_cli", lambda: "/usr/bin/tailscale")
    monkeypatch.setattr(public, "_run", _fake({"BackendState": "NeedsLogin"})[0])
    with pytest.raises(public.PublicError, match="not signed in"):
        public.address(8000)

    refused = (
        "Funnel is not enabled on your tailnet.\nTo enable, visit:\n\n https://login.tailscale.com/f/funnel?node=abc\n"
    )
    monkeypatch.setattr(
        public, "_run", _fake({"BackendState": "Running", "Self": {"DNSName": "m.t.ts.net."}}, 1, refused)[0]
    )
    with pytest.raises(public.PublicError, match=re.escape("https://login.tailscale.com/f/funnel")):
        public.address(8000)
