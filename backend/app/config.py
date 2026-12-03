"""Configuration, read from environment variables (SOURCIA_ prefix).

The launcher (desktop/sourcia_desktop.py) sets the data folder and the launch token;
everything else is edited on the Settings page (see routers/settings.py).
"""

from contextlib import suppress
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SOURCIA_", extra="ignore")

    data_dir: Path = Path("./data")
    desktop_token: str = ""  # token that opens the window, generated at every launch (or by app.serve)
    # Server mode (Docker, NAS): the interface opens in a browser instead of the desktop window.
    server: bool = False
    allowed_hosts: str = ""  # names or addresses the server answers to besides localhost, comma-separated
    public_host: str = ""  # the address on the internet (Tailscale Funnel): only the console's services answer there
    admin_token: str = ""  # opens the company console (server mode); set by app.serve
    encryption_key: str = ""  # generated and kept in data_dir when not provided

    onboarded: bool = False  # the welcome assistant was completed or skipped
    company_name: str = ""  # empty until set in Settings: "your company" in the current language
    language: str = "en"  # "en" or "fr": interface and answers

    # Language model: any OpenAI-compatible API (Mistral, Scaleway, Ollama...).
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "mistral-small-latest"
    llm_timeout: float = 60.0
    embedding_model: str = ""

    top_k: int = 6
    min_similarity: float = 0.35
    max_file_mb: int = 50
    sync_interval: int = 30  # seconds between two checks of the synced folders

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_base_url and self.llm_model)

    @property
    def embeddings_enabled(self) -> bool:
        return bool(self.llm_base_url and self.embedding_model)

    @property
    def hosts(self) -> set[str]:
        return {"127.0.0.1", "localhost", *(h.strip().lower() for h in self.allowed_hosts.split(",") if h.strip())}

    @property
    def files_dir(self) -> Path:
        return self.data_dir / "files"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "sourcia.db"


def _migrate_legacy_files(data_dir: Path) -> None:
    """The app was called DocPME: rename its database and log so existing data is kept."""
    for old, new in (
        ("docpme.db", "sourcia.db"),
        ("docpme.db-wal", "sourcia.db-wal"),
        ("docpme.db-shm", "sourcia.db-shm"),
        ("docpme.log", "sourcia.log"),
    ):
        if (data_dir / old).exists() and not (data_dir / new).exists():
            (data_dir / old).rename(data_dir / new)


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    # Documents, database and keys: for this account only (a mounted volume owned by someone else keeps its own).
    with suppress(OSError):
        s.data_dir.chmod(0o700)
    _migrate_legacy_files(s.data_dir)
    s.files_dir.mkdir(parents=True, exist_ok=True)
    if not s.encryption_key:
        key_file = s.data_dir / ".encryption_key"
        if not key_file.exists():
            key_file.write_text(Fernet.generate_key().decode())
            key_file.chmod(0o600)
        s.encryption_key = key_file.read_text().strip()
    return s
