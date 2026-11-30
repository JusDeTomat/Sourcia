"""Configuration, lue depuis les variables d'environnement (préfixe DOCPME_).

Le lanceur (desktop/docpme_desktop.py) fixe le dossier de données et le jeton de lancement ;
le reste se règle depuis la page Réglages (voir routers/settings.py).
"""

from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DOCPME_", extra="ignore")

    data_dir: Path = Path("./data")
    desktop_token: str = ""  # jeton d'ouverture de la fenêtre, généré à chaque lancement
    encryption_key: str = ""  # généré et conservé dans data_dir s'il n'est pas fourni

    company_name: str = "Mon entreprise"

    # Modèle de langage : toute API compatible OpenAI (Mistral, Scaleway, Ollama…).
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "mistral-small-latest"
    llm_timeout: float = 60.0
    embedding_model: str = ""

    top_k: int = 6
    min_similarity: float = 0.35
    max_file_mb: int = 50
    sync_interval: int = 30  # secondes entre deux vérifications des dossiers synchronisés

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_base_url)

    @property
    def embeddings_enabled(self) -> bool:
        return bool(self.llm_base_url and self.embedding_model)

    @property
    def files_dir(self) -> Path:
        return self.data_dir / "files"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "docpme.db"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.files_dir.mkdir(parents=True, exist_ok=True)
    if not s.encryption_key:
        key_file = s.data_dir / ".encryption_key"
        if not key_file.exists():
            key_file.write_text(Fernet.generate_key().decode())
            key_file.chmod(0o600)
        s.encryption_key = key_file.read_text().strip()
    return s
