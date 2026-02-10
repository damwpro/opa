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
    Test sans API Key → doit échouer
    """
    response = client.get(
        "/market-data",
        params={
            "symbol": TEST_SYMBOL,
            "interval": TEST_INTERVAL
        }
    )

    assert response.status_code in (401, 422)
