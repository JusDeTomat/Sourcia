"""The install page given to the employees (server mode): download Sourcia, already configured for the company.

The link (/install/<code>) is sent by the IT department; the code comes from the deployment key, so renewing
the key in the console also changes the link. No session is needed: the page holds no data, and the account
created afterwards is still limited to the company's e-mail domains.
"""

import html
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse

from .. import console, installers
from ..config import get_settings
from ..i18n import t

router = APIRouter(tags=["install"])


def _check(code: str) -> None:
    if not get_settings().server or not installers.code_ok(code):
        raise HTTPException(404, t("install_link_invalid"))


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


@router.get("/install/{code}", include_in_schema=False)
def page(code: str):
    _check(code)
    company = html.escape(console.policy()["company_name"] or t("default_company"))
    domains = console.deployment()["domains"]
    available = installers.available()
    esc = html.escape
    systems = "".join(
        f"""<section class="os" data-os="{s}">
  <a class="button" href="/install/{code}/{s}">{esc(t("install_download", system=label))}</a>
  <div class="size">{installers.available()[s]["size"] / 1048576:.0f} Mo · ZIP</div>
  <ol>{"".join(f"<li>{esc(t(f'install_{s}_{n}'))}</li>" for n in (1, 2, 3))}<li>{esc(t("install_account", domains=", ".join("@" + d for d in domains) or "…"))}</li></ol>
</section>"""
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
document.querySelectorAll("[data-show]").forEach((a) => a.addEventListener("click", (e) => {{ e.preventDefault(); show(a.dataset.show); }}));
</script>
</body></html>""")
