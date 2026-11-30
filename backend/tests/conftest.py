import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="docpme-test-")
os.environ["DOCPME_DATA_DIR"] = _tmp
os.environ["DOCPME_DESKTOP_TOKEN"] = "jeton-de-test"
os.environ["DOCPME_LLM_BASE_URL"] = ""
os.environ["DOCPME_EMBEDDING_MODEL"] = ""
os.environ["DOCPME_SYNC_INTERVAL"] = "3600"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

H = {"X-Requested-With": "docpme"}
BASE = "http://127.0.0.1:8765"


@pytest.fixture(scope="session")
def client():
    with TestClient(app, base_url=BASE) as c:
        yield c


@pytest.fixture(scope="session")
def admin(client):
    """Client connecté comme la fenêtre du logiciel."""
    assert client.get("/api/open?token=jeton-de-test", follow_redirects=False).status_code == 303
    return client
