import pytest
from fastapi.testclient import TestClient
from datetime import datetime, timedelta, UTC

import mongomock

import sys
from pathlib import Path


# ============================
# Path fix
# ============================

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT_DIR))

from api.src.main import app

# ============================
# Constantes de test
# ============================

TEST_API_KEY = "test-api-key"
AUTH_HEADERS = {
    "X-API-Key": TEST_API_KEY
}

TEST_SYMBOL = "BTCUSDT"
TEST_INTERVAL = "5m"
WINDOW_SIZE = 50
LIMIT = 5
TOTAL_DOCS = WINDOW_SIZE + LIMIT

# ============================
# Fixtures
# ============================

@pytest.fixture(autouse=True)
def set_test_env(monkeypatch):
    """
    Définit la variable d'environnement API_KEY
    utilisée par verify_api_key.
    """
    monkeypatch.setenv("API_KEY", TEST_API_KEY)


@pytest.fixture
def client(monkeypatch):
    """
    Client FastAPI avec MongoDB mocké (mongomock)
    """
    mock_client = mongomock.MongoClient()
    mock_db = mock_client["test_db"]
    mock_collection = mock_db["klines"]

    # Fake market data (IMPORTANT : assez de lignes)
    now = datetime.now(UTC)
    docs = []

    for i in range(TOTAL_DOCS):
        docs.append({
            "symbol": TEST_SYMBOL,
            "interval": TEST_INTERVAL,
            "open_time": now - timedelta(minutes=5 * i),
            "open": 100 + i,
            "high": 101 + i,
            "low": 99 + i,
            "close": 100.5 + i,
            "volume": 10 + i
        })

    mock_collection.insert_many(docs)

    # Patch de la collection Mongo utilisée par l'API
    monkeypatch.setattr(
        "api.src.main.get_market_collection",
        lambda: mock_collection
    )

    return TestClient(app)

# ============================
# Tests /market-data
# ============================

def test_market_data_ok(client):
    """
    Vérifie que l'endpoint /market-data retourne correctement
    des données de marché lorsque :

    - L'API Key est valide
    - Le symbole et l'intervalle existent en base
    - Un paramètre 'limit' est fourni

    Ce test valide :
    - Le code HTTP 200
    - La cohérence des métadonnées retournées (symbol, interval, count)
    - Le respect du paramètre 'limit'
    - La présence des features calculées (close, rsi_14, macd)
    """
    response = client.get(
        "/market-data",
        params={
            "symbol": TEST_SYMBOL,
            "interval": TEST_INTERVAL,
            "limit": LIMIT
        },
        headers=AUTH_HEADERS
    )

    assert response.status_code == 200

    body = response.json()

    assert body["symbol"] == TEST_SYMBOL
    assert body["interval"] == TEST_INTERVAL
    assert body["count"] == LIMIT
    assert len(body["data"]) == LIMIT

    # Vérifier que les features sont présentes
    for row in body["data"]:
        assert "close" in row
        assert "rsi_14" in row
        assert "macd" in row


def test_market_data_not_found(client):
    """
    Vérifie que l'endpoint /market-data retourne une erreur 404
    lorsque le symbole demandé n'existe pas en base de données.

    Ce test valide :
    - Le code HTTP 404
    - Le bon comportement de l'API en cas d'absence de données
    """
    response = client.get(
        "/market-data",
        params={
            "symbol": "ETHUSDT",
            "interval": TEST_INTERVAL
        },
        headers=AUTH_HEADERS
    )

    assert response.status_code == 404


def test_market_data_unauthorized(client):
    """
    Vérifie que l'endpoint /market-data refuse l'accès
    lorsqu'aucune API Key n'est fournie dans les headers.

    Ce test valide :
    - Que la protection par API Key est bien appliquée
    - Que l'API retourne un code d'erreur (401 ou 422)
      en cas d'authentification manquante
    """
    response = client.get(
        "/market-data",
        params={
            "symbol": TEST_SYMBOL,
            "interval": TEST_INTERVAL
        }
    )

    assert response.status_code in (401, 422)
