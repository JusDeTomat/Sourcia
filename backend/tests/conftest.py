import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="docpme-test-")
os.environ["DOCPME_DATA_DIR"] = _tmp
os.environ["DOCPME_LLM_BASE_URL"] = ""
os.environ["DOCPME_EMBEDDING_MODEL"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

H = {"X-Requested-With": "docpme"}


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def admin(client):
    r = client.post("/api/setup", json={"name": "Admin", "email": "admin@pme.fr", "password": "motdepasse-solide"}, headers=H)
    assert r.status_code == 200, r.text
    return client
