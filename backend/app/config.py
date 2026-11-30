"""Configuration de DocPME, lue depuis les variables d'environnement (préfixe DOCPME_) ou un fichier .env."""

import secrets
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="DOCPME_", extra="ignore")

    # Mode logiciel de bureau : un seul utilisateur local, serveur limité à 127.0.0.1,
    # connexion automatique par un jeton généré à chaque lancement.
    desktop: bool = False
    desktop_token: str = ""

    # Général
    company_name: str = "Mon entreprise"
    public_url: str = "http://localhost:8000"
    data_dir: Path = Path("./data")
    database_url: str = ""  # vide = SQLite dans data_dir (développement)

    # Secrets (générés et conservés dans data_dir s'ils ne sont pas fournis)
    secret_key: str = ""
    encryption_key: str = ""

    # Sessions
    session_hours: int = 12
    cookie_secure: bool = False

    # Modèle de langage : toute API compatible OpenAI hébergée dans l'UE
    # (Mistral, Scaleway, OVHcloud AI Endpoints) ou locale (Ollama, vLLM).
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "mistral-small-latest"
    llm_timeout: float = 60.0

    # Embeddings (par défaut : même fournisseur que le LLM)
    embedding_base_url: str = ""
    embedding_api_key: str = ""
    embedding_model: str = ""

    # Recherche
    top_k: int = 6
    min_similarity: float = 0.35

    # Import
    max_upload_mb: int = 50

    # E-mails (facultatif : sans SMTP, les liens sont affichés à l'administrateur)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_tls: bool = True

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_base_url)

    @property
    def embeddings_enabled(self) -> bool:
        return bool(self.embedding_base_url or self.llm_base_url) and bool(self.embedding_model)

    @property
    def emb_base_url(self) -> str:
        return self.embedding_base_url or self.llm_base_url

    @property
    def emb_api_key(self) -> str:
        return self.embedding_api_key or self.llm_api_key

    @property
    def files_dir(self) -> Path:
        return self.data_dir / "files"

    @property
    def db_url(self) -> str:
        return self.database_url or f"sqlite:///{(self.data_dir / 'docpme.db').resolve()}"


def _persisted_secret(path: Path, factory) -> str:
    if path.exists():
        return path.read_text().strip()
    value = factory()
    path.write_text(value)
    path.chmod(0o600)
    return value


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    s.files_dir.mkdir(parents=True, exist_ok=True)
    if not s.secret_key:
        s.secret_key = _persisted_secret(s.data_dir / ".secret_key", lambda: secrets.token_urlsafe(48))
    if not s.encryption_key:
        s.encryption_key = _persisted_secret(
            s.data_dir / ".encryption_key", lambda: Fernet.generate_key().decode()
        )
    return s
