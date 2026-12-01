import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="sourcia-test-")
os.environ["SOURCIA_DATA_DIR"] = _tmp
os.environ["SOURCIA_DESKTOP_TOKEN"] = "jeton-de-test"
os.environ["SOURCIA_LLM_BASE_URL"] = ""
os.environ["SOURCIA_EMBEDDING_MODEL"] = ""
os.environ["SOURCIA_SYNC_INTERVAL"] = "3600"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

H = {"X-Requested-With": "sourcia"}
BASE = "http://127.0.0.1:8765"


@pytest.fixture(scope="session")
def client():
    with TestClient(app, base_url=BASE) as c:
        yield c


@pytest.fixture(scope="session")
def admin(client):
    """Client logged in like the app window."""
    assert client.get("/api/open?token=jeton-de-test", follow_redirects=False).status_code == 303
    return client
