"""DocPME — logiciel de bureau.

Lance le serveur DocPME sur 127.0.0.1 (port libre) et l'affiche dans une fenêtre native
(WebKit sur macOS, WebView2 sur Windows, GTK/Qt sur Linux). Les données restent sur l'ordinateur :

    macOS    ~/Library/Application Support/DocPME
    Windows  %APPDATA%\\DocPME
    Linux    ~/.local/share/DocPME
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

APP_NAME = "DocPME"


def data_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / APP_NAME


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Bridge:
    """Fonctions natives appelables depuis l'interface (window.pywebview.api.*)."""

    def __init__(self) -> None:
        self._window = None

    def pick(self, folder: bool) -> list[str]:
        import webview

        if folder:
            result = self._window.create_file_dialog(webview.FileDialog.FOLDER, allow_multiple=True)
        else:
            result = self._window.create_file_dialog(
                webview.FileDialog.OPEN,
                allow_multiple=True,
                file_types=("Documents (*.pdf;*.docx;*.xlsx;*.txt;*.md)", "Tous les fichiers (*.*)"),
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
    """Action du menu natif : transmise à l'interface comme un raccourci clavier."""
    js = f"window.dispatchEvent(new CustomEvent('docpme:command', {{ detail: {{ name: {json.dumps(name)} }} }}))"
    return lambda: window.evaluate_js(js)


def build_menu(window) -> list:
    from webview.menu import Menu, MenuAction, MenuSeparator

    return [
        Menu(
            "Fichier",
            [
                MenuAction("Nouvelle question", command(window, "new")),
                MenuSeparator(),
                MenuAction("Suivre un dossier…", command(window, "add-folder")),
                MenuAction("Importer des fichiers…", command(window, "import")),
            ],
        ),
        Menu(
            "Aller",
            [
                MenuAction("Aller à… (⌘K)", command(window, "palette")),
                MenuAction("Recherche", command(window, "search")),
                MenuAction("Documents", command(window, "documents")),
                MenuAction("Statistiques", command(window, "stats")),
                MenuAction("Réglages", command(window, "settings")),
            ],
        ),
    ]


def load_geometry(folder: Path) -> dict:
    """Taille et position de la fenêtre au dernier lancement."""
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
    except Exception:  # noqa: BLE001 — ne jamais empêcher la fermeture
        pass


def main() -> None:
    # Dossier imposé possible (tests automatisés, données sur un autre disque).
    folder = Path(os.environ["DOCPME_DATA_DIR"]) if os.environ.get("DOCPME_DATA_DIR") else data_dir()
    folder.mkdir(parents=True, exist_ok=True)

    # Application packagée sans console : les journaux vont dans un fichier.
    if sys.stdout is None or sys.stderr is None or getattr(sys, "frozen", False):
        log = open(folder / "docpme.log", "a", buffering=1, encoding="utf-8")  # noqa: SIM115
        sys.stdout = sys.stderr = log

    if not getattr(sys, "frozen", False):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

    # Jeton aléatoire à chaque lancement (une valeur imposée sert aux tests automatisés).
    token = os.environ.get("DOCPME_DESKTOP_TOKEN") or secrets.token_urlsafe(32)
    port = free_port()
    os.environ.update(DOCPME_DESKTOP_TOKEN=token, DOCPME_DATA_DIR=str(folder))
    import uvicorn
    import webview  # avant chdir : pywebview résout ses chemins par rapport au dossier courant

    os.chdir(folder)
    from app.main import app

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None, log_level="warning"))
    threading.Thread(target=server.run, name="docpme-server", daemon=True).start()
    for _ in range(300):
        if server.started:
            break
        time.sleep(0.05)
    else:
        logging.getLogger("docpme").error("Le serveur n'a pas démarré")
        sys.exit(1)

    print(f"DocPME démarré sur http://127.0.0.1:{port} — données : {folder}", flush=True)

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
    webview.start(private_mode=False, storage_path=str(folder / "webview"), menu=build_menu(window))
    server.should_exit = True


if __name__ == "__main__":
    main()
