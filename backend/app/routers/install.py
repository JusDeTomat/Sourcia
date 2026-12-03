"""The install page given to the employees (server mode): download Sourcia, already configured for the company.

The link (/install/<code>) is sent by the IT department; the code comes from the deployment key, so renewing
the key in the console also changes the link. No session is needed: the page holds no data, and the account
created afterwards is still limited to the company's e-mail domains.
"""

import html
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, StreamingResponse

from .. import console, installers, tls
from ..config import get_settings
from ..i18n import t

router = APIRouter(tags=["install"])


def _check(code: str) -> None:
    if not get_settings().server or not installers.code_ok(code):
        raise HTTPException(404, t("install_link_invalid"))


# Downloaded by Terminal, the app does not get the mark browsers put on downloads ("quarantine"): macOS opens
# it without asking, even when it is not notarized by Apple. The configuration file goes to the data folder.
# With HTTPS, the command and the script reach the console there and trust its public key only (curl's
# --pinnedpubkey): nobody on the network can slip another script or another app in.
MACOS_SCRIPT = """#!/bin/sh
# Installs Sourcia for {company}, already set up, and opens it.
set -eu
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
echo "Downloading Sourcia..."
{curl} -fL --progress-bar '{url}' -o "$tmp/sourcia.zip"
ditto -x -k "$tmp/sourcia.zip" "$tmp/unzipped"
app=$(find "$tmp/unzipped" -maxdepth 2 -name '*.app' -type d | head -n 1)
[ -n "$app" ] || {{ echo "The download holds no app: ask your IT department."; exit 1; }}
dest=/Applications
[ -w "$dest" ] || dest="$HOME/Applications"
mkdir -p "$dest"
osascript -e 'quit app "Sourcia"' 2>/dev/null || true
rm -rf "$dest/Sourcia.app"
ditto "$app" "$dest/Sourcia.app"
xattr -dr com.apple.quarantine "$dest/Sourcia.app" 2>/dev/null || true
config=$(find "$tmp/unzipped" -maxdepth 2 -name sourcia-entreprise.json | head -n 1)
if [ -n "$config" ]; then
  data="$HOME/Library/Application Support/Sourcia"
  mkdir -p "$data"
  install -m 600 "$config" "$data/sourcia-entreprise.json"
fi
echo "Sourcia is installed in $dest."
open "$dest/Sourcia.app"
"""


def _base(request: Request) -> str:
    """This console's address as the employee reached it."""
    return str(request.base_url).rstrip("/")


def _curl() -> str:
    pin = tls.pin()
    return f"curl -k --pinnedpubkey '{pin}'" if pin else "curl"


def _secure(base: str) -> str:
    return tls.https_url(base) if tls.enabled() else base


def install_command(base: str, code: str) -> str:
    """The Terminal command of a Mac (`base`: the console's address)."""
    return f"{_curl()} -fsSL {_secure(base)}/install/{code}/macos.sh | sh"


@router.get("/install/{code}/macos.sh", include_in_schema=False)
def macos_script(code: str, request: Request):
    _check(code)
    if not installers.path_of("macos").exists():
        raise HTTPException(404, t("install_missing"))
    company = (console.policy()["company_name"] or "Sourcia").replace("\n", " ")
    url = f"{_secure(_base(request))}/install/{code}/macos"
    script = MACOS_SCRIPT.format(company=company, curl=_curl(), url=url)
    return PlainTextResponse(script, media_type="text/x-shellscript")


@router.get("/install/{code}/{system}", include_in_schema=False)
def download(code: str, system: str):
    _check(code)
    if system not in installers.SYSTEMS or not installers.path_of(system).exists():
        raise HTTPException(404, t("install_missing"))
    company = console.policy()["company_name"] or "Sourcia"
    name = f"Sourcia - {company} ({installers.SYSTEMS[system]}).zip"
    return StreamingResponse(
        installers.configured_zip(system),
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"},
    )


def _steps(keys: list[str], **values) -> str:
    return "<ol>" + "".join(f"<li>{html.escape(t(k, **values))}</li>" for k in keys) + "</ol>"


def _download(code: str, system: str, label: str, size: int) -> str:
    return f"""<a class="button" href="/install/{code}/{system}">{html.escape(t("install_download", system=label))}</a>
  <div class="size">{html.escape(t("install_size", size=f"{size / 1048576:.0f}"))}</div>
  {_steps([f"install_{system}_{n}" for n in (1, 2, 3)])}"""


def _section(request: Request, code: str, system: str, label: str, size: int, account: str) -> str:
    """What an employee does on their system. On a Mac: one command in Terminal (macOS then opens the app
    without asking), the ZIP to download as the other way."""
    if system != "macos":
        return f'<section class="os" data-os="{system}">{_download(code, system, label, size)}{account}</section>'
    command = html.escape(install_command(_base(request), code))
    copy, copied = html.escape(t("install_copy")), html.escape(t("install_copied"))
    return f"""<section class="os" data-os="macos">
  <p class="how">{html.escape(t("install_macos_command"))}</p>
  <div class="command"><code>{command}</code><button type="button" data-copy data-done="{copied}">{copy}</button></div>
  {_steps(["install_macos_cmd_1", "install_macos_cmd_2", "install_macos_cmd_3"])}
  {account}
  <details><summary>{html.escape(t("install_macos_zip"))}</summary>{_download(code, system, label, size)}</details>
</section>"""


@router.get("/install/{code}", include_in_schema=False)
def page(code: str, request: Request):
    _check(code)
    company = html.escape(console.policy()["company_name"] or t("default_company"))
    domains = ", ".join("@" + d for d in console.deployment()["domains"]) or "…"
    available = installers.available()
    esc = html.escape
    account = f'<p class="account">{esc(t("install_account", domains=domains))}</p>'
    systems = "".join(
        _section(request, code, s, label, available[s]["size"], account)
        for s, label in installers.SYSTEMS.items()
        if s in available
    )
    others = " · ".join(
        f'<a href="#" data-show="{s}">{esc(installers.SYSTEMS[s])}</a>' for s in installers.SYSTEMS if s in available
    )
    choice = f'<p class="others">{esc(t("install_other_systems"))} {others}</p>' if len(available) > 1 else ""
    body = f"{systems}{choice}" if available else f'<p class="empty">{esc(t("install_not_ready"))}</p>'
    return HTMLResponse(f"""<!doctype html>
<html lang="{get_settings().language}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(t("install_title", company=company))}</title>
<style>
:root {{ color-scheme: light dark; --brand: #1f3a5f; --muted: #71717a; --card: #fff; --bg: #f4f4f5; --line: #e4e4e7; }}
@media (prefers-color-scheme: dark) {{ :root {{ --card: #18181b; --bg: #09090b; --line: #27272a; --muted: #a1a1aa; }} }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font: 15px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); }}
main {{ max-width: 520px; margin: 0 auto; padding: 48px 16px; }}
.logo {{ width: 52px; height: 52px; border-radius: 14px; background: var(--brand); color: #fff; display: grid; place-items: center; margin: 0 auto 16px; font-weight: 700; font-size: 22px; }}
h1 {{ text-align: center; font-size: 22px; margin: 0 0 6px; }}
.lead {{ text-align: center; color: var(--muted); margin: 0 0 28px; }}
.card {{ background: var(--card); border: 1px solid var(--line); border-radius: 16px; padding: 24px; }}
.os {{ display: none; }} .os.shown {{ display: block; }}
.button {{ display: block; text-align: center; background: var(--brand); color: #fff; text-decoration: none; font-weight: 600; padding: 14px; border-radius: 10px; }}
.button:hover {{ filter: brightness(1.15); }}
.size {{ text-align: center; color: var(--muted); font-size: 13px; margin: 8px 0 18px; }}
ol {{ margin: 0; padding-left: 20px; }} li {{ margin: 8px 0; }}
.others {{ text-align: center; color: var(--muted); font-size: 13px; margin: 20px 0 0; }} .others a {{ color: inherit; }}
.empty {{ text-align: center; color: var(--muted); margin: 0; }}
.how {{ margin: 0 0 12px; font-weight: 600; }}
.command {{ display: flex; gap: 8px; align-items: center; background: var(--bg); border: 1px solid var(--line); border-radius: 10px; padding: 10px 10px 10px 14px; }}
.command code {{ flex: 1; font: 13px/1.4 ui-monospace, Menlo, monospace; word-break: break-all; }}
.command button {{ border: 0; background: var(--brand); color: #fff; font: inherit; font-weight: 600; padding: 8px 14px; border-radius: 8px; cursor: pointer; }}
.account {{ margin: 14px 0 0; }}
details {{ margin-top: 18px; border-top: 1px solid var(--line); padding-top: 14px; }}
summary {{ cursor: pointer; color: var(--muted); margin-bottom: 14px; }}
.foot {{ text-align: center; color: var(--muted); font-size: 12px; margin-top: 20px; }}
</style></head>
<body><main>
<div class="logo">S</div>
<h1>{esc(t("install_title", company=company))}</h1>
<p class="lead">{esc(t("install_lead"))}</p>
<div class="card">{body}</div>
<p class="foot">{esc(t("install_privacy"))}</p>
</main>
<script>
const ua = navigator.userAgent;
const guess = /Windows/.test(ua) ? "windows" : /Mac/.test(ua) ? "macos" : /Linux/.test(ua) ? "linux" : "";
const show = (os) => document.querySelectorAll(".os").forEach((s) => s.classList.toggle("shown", s.dataset.os === os));
const first = document.querySelector('.os[data-os="' + guess + '"]') || document.querySelector(".os");
if (first) show(first.dataset.os);
// Copied, or at least selected (the clipboard needs HTTPS: on the company network, ⌘ C after the click).
document.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", async () => {{
  const code = b.previousElementSibling;
  try {{
    await navigator.clipboard.writeText(code.textContent);
    b.textContent = b.dataset.done;
  }} catch {{
    getSelection().selectAllChildren(code);
  }}
}}));
document.querySelectorAll("[data-show]").forEach((a) => a.addEventListener("click", (e) => {{ e.preventDefault(); show(a.dataset.show); }}));
</script>
</body></html>""")
