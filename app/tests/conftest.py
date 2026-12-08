import hashlib
import json

import pytest

# Jetons de TEST uniquement, générés pour les tests : ils ne donnent accès à rien en production.
JETON_ALICE = "jeton-de-test-alice"
JETON_BRUNO = "jeton-de-test-bruno"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from coffre import config

    monkeypatch.setattr(config, "AGENTS", {
        "alice": hashlib.sha256(JETON_ALICE.encode()).hexdigest(),
        "bruno": hashlib.sha256(JETON_BRUNO.encode()).hexdigest(),
    })
    from coffre import api
    from coffre.stockage import StockageLocal

    monkeypatch.setattr(api, "stockage", StockageLocal(str(tmp_path)))
    from fastapi.testclient import TestClient

    return TestClient(api.app)


def entete(jeton):
    return {"Authorization": f"Bearer {jeton}"}
