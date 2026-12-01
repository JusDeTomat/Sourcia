"""Sourcia desktop app.

Starts the Sourcia server on 127.0.0.1 (free port) and shows it in a native window
(WebKit on macOS, WebView2 on Windows, GTK/Qt on Linux). The data stays on the computer:

    macOS    ~/Library/Application Support/Sourcia
    Windows  %APPDATA%\\Sourcia
    Linux    ~/.local/share/Sourcia
"""

import json
import logging
import os
import secrets
import socket
import sys
import threading
import time
from pathlib import Path

APP_NAME = "Sourcia"
LEGACY_NAME = "DocPME"  # former name of the app


def data_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    folder = base / APP_NAME
    legacy = base / LEGACY_NAME
    if legacy.is_dir() and not folder.exists():
        legacy.rename(folder)  # the app was called DocPME: keep the user's documents and history
    return folder


def system_language() -> str:
    """ "fr" when the computer is set to French, "en" otherwise."""
    import locale

    candidates = [os.environ.get("LANG", ""), (locale.getlocale()[0] or "")]
    if sys.platform == "darwin":
        try:
            import subprocess

            out = subprocess.run(["defaults", "read", "-g", "AppleLocale"], capture_output=True, text=True, timeout=2)
            candidates.insert(0, out.stdout)
        except (OSError, subprocess.SubprocessError):
            pass
    return "fr" if any(c.lower().startswith("fr") for c in candidates if c) else "en"


ICON = Path(__file__).resolve().parent / "assets" / "icon.png"


def app_identity() -> None:
    """From the sources the process is "Python": show Sourcia's name and icon in the menu bar, the Dock and the
    app switcher (Cmd+Tab). The packaged app gets them from its bundle."""
    if getattr(sys, "frozen", False) or sys.platform != "darwin":
        return
    try:
        from AppKit import NSApplication, NSImage
        from Foundation import NSBundle

        info = NSBundle.mainBundle().infoDictionary()
        info["CFBundleName"] = info["CFBundleDisplayName"] = APP_NAME
        image = NSImage.alloc().initWithContentsOfFile_(str(ICON))
        if image:
            NSApplication.sharedApplication().setApplicationIconImage_(image)
    except Exception:  # noqa: BLE001 - cosmetic only
        pass


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Bridge:
    """Native functions callable from the interface (window.pywebview.api.*)."""

    def __init__(self) -> None:
        self._window = None

    def pick(self, folder: bool, directory: str = "") -> list[str]:
        """`directory`: where the dialog opens (e.g. inside a cloud folder)."""
        import webview

        from app.i18n import t

        if folder:
            result = self._window.create_file_dialog(
                webview.FileDialog.FOLDER, directory=directory, allow_multiple=True
            )
        else:
            result = self._window.create_file_dialog(
                webview.FileDialog.OPEN,
                allow_multiple=True,
                file_types=(f"{t('menu_all_files')} (*.*)",),  # unsupported files are skipped and reported
            )
        return list(result or [])

    def save_text(self, filename: str, content: str) -> bool:
        import webview

        result = self._window.create_file_dialog(webview.FileDialog.SAVE, save_filename=filename)
        if not result:
            return False
        path = result if isinstance(result, str) else result[0]
        Path(path).write_text(content, encoding="utf-8")
        return True

    def save_base64(self, filename: str, content: str) -> bool:
        import base64

        import webview

        result = self._window.create_file_dialog(webview.FileDialog.SAVE, save_filename=filename)
        if not result:
            return False
        path = result if isinstance(result, str) else result[0]
        Path(path).write_bytes(base64.b64decode(content))
        return True


def command(window, name: str):
    """Native menu action: forwarded to the interface like a keyboard shortcut."""
    js = f"window.dispatchEvent(new CustomEvent('sourcia:command', {{ detail: {{ name: {json.dumps(name)} }} }}))"
    return lambda: window.evaluate_js(js)


def build_menu(window) -> list:
    from webview.menu import Menu, MenuAction, MenuSeparator

    from app.i18n import t

    return [
        Menu(
            t("menu_file"),
            [
                MenuAction(t("menu_new_question"), command(window, "new")),
                MenuSeparator(),
                MenuAction(t("menu_sync_folder"), command(window, "add-folder")),
                MenuAction(t("menu_import"), command(window, "import")),
            ],
        ),
        Menu(
            t("menu_go"),
            [
                MenuAction(t("menu_go_to"), command(window, "palette")),
                MenuAction(t("menu_search"), command(window, "search")),
                MenuAction(t("menu_documents"), command(window, "documents")),
                MenuAction(t("menu_stats"), command(window, "stats")),
                MenuAction(t("menu_settings"), command(window, "settings")),
            ],
        ),
    ]


def load_geometry(folder: Path) -> dict:
    """Window size and position at the last launch."""
    default = {"width": 1240, "height": 820}
    try:
        g = json.loads((folder / "window.json").read_text())
        if g["width"] >= 900 and g["height"] >= 600:
            out = {"width": int(g["width"]), "height": int(g["height"])}
            if g.get("x") is not None and g.get("y") is not None and g["x"] > -100 and g["y"] > -100:
                out |= {"x": int(g["x"]), "y": int(g["y"])}
            return out
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return default


def save_geometry(folder: Path, window) -> None:
    try:
        geometry = {"width": window.width, "height": window.height, "x": window.x, "y": window.y}
        (folder / "window.json").write_text(json.dumps(geometry))
    except Exception:  # noqa: BLE001 - never prevent closing
        pass


def main() -> None:
    # A data folder can be imposed (automated tests, data on another drive).
    folder = Path(os.environ["SOURCIA_DATA_DIR"]) if os.environ.get("SOURCIA_DATA_DIR") else data_dir()
    folder.mkdir(parents=True, exist_ok=True)

    # Packaged app without a console: logs go to a file.
    if sys.stdout is None or sys.stderr is None or getattr(sys, "frozen", False):
        log = open(folder / "sourcia.log", "a", buffering=1, encoding="utf-8")  # noqa: SIM115
        sys.stdout = sys.stderr = log

    if not getattr(sys, "frozen", False):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

    # Random token at every launch (an imposed value is used by automated tests).
    token = os.environ.get("SOURCIA_DESKTOP_TOKEN") or secrets.token_urlsafe(32)
    port = free_port()
    os.environ.update(SOURCIA_DESKTOP_TOKEN=token, SOURCIA_DATA_DIR=str(folder))
    os.environ.setdefault("SOURCIA_LANGUAGE", system_language())  # until a language is chosen in Settings
    import uvicorn
    import webview  # before chdir: pywebview resolves its paths from the current folder

    os.chdir(folder)
    from app.main import app

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None, log_level="warning"))
    threading.Thread(target=server.run, name="sourcia-server", daemon=True).start()
    for _ in range(300):
        if server.started:
            break
        time.sleep(0.05)
    else:
        logging.getLogger("sourcia").error("The server did not start")
        sys.exit(1)

    print(f"Sourcia started on http://127.0.0.1:{port} - data: {folder}", flush=True)

    bridge = Bridge()
    geometry = load_geometry(folder)
    window = webview.create_window(
        APP_NAME,
        f"http://127.0.0.1:{port}/api/open?token={token}",
        js_api=bridge,
        min_size=(900, 600),
        text_select=True,
        **geometry,
    )
    bridge._window = window
    window.events.closing += lambda: save_geometry(folder, window)
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    app_identity()
    # icon: the window icon on Linux (macOS and Windows take it from the app).
    webview.start(
        private_mode=False,
        storage_path=str(folder / "webview"),
        menu=build_menu(window),
        icon=str(ICON) if ICON.exists() else None,
    )
    server.should_exit = True


if __name__ == "__main__":
    main()
