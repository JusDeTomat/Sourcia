import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="sourcia-test-")
os.environ["SOURCIA_DATA_DIR"] = _tmp
os.environ["SOURCIA_DESKTOP_TOKEN"] = "test-token"
os.environ["SOURCIA_LLM_BASE_URL"] = ""
os.environ["SOURCIA_EMBEDDING_MODEL"] = ""
os.environ["SOURCIA_SYNC_INTERVAL"] = "3600"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

H = {"X-Requested-With": "sourcia"}
BASE = "http://127.0.0.1:8765"


@pytest.fixture(autouse=True)
def _forget_wrong_attempts(monkeypatch):
    """Each test starts with no wrong attempt counted, and without the second of waiting after each."""
    from app.security import guesses

    guesses.reset()
    monkeypatch.setattr(guesses, "DELAY", 0)


@pytest.fixture(scope="session")
def client():
    import time

    with TestClient(app, base_url=BASE) as c:
        while not c.get("/api/health").json()["ready"]:  # the index loads in the background
            time.sleep(0.01)
        yield c


@pytest.fixture(scope="session")
def admin(client):
    """Client logged in like the app window."""
    assert client.get("/api/open?token=test-token", follow_redirects=False).status_code == 303
    return client


def wait_scanned(client, folder_id: int) -> dict:
    """Synced folders are scanned in the background: wait for the first scan."""
    import time

    for _ in range(100):
        folder = next(f for f in client.get("/api/folders").json() if f["id"] == folder_id)
        if not folder["scanning"]:
            return folder
        time.sleep(0.05)
    raise AssertionError(folder)
