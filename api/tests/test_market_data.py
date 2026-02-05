import pytest
from fastapi.testclient import TestClient
from datetime import datetime, timedelta, UTC

import mongomock

import sys
from pathlib import Path
import os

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

# ============================
# Fixtures
# ============================

@pytest.fixture(autouse=True)
def set_test_env(monkeypatch):
    """
    Cette fixture est appliquée AUTOMATIQUEMENT
    à tous les tests (autouse=True).

    Elle définit la variable d'environnement API_KEY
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

    # Fake data
    now = datetime.now(UTC)
    docs = []
    for i in range(10):
        docs.append({
            "symbol": "BTCUSDT",
            "interval": "5m",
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
        params={"symbol": "BTCUSDT", "interval": "5m", "limit": 5},
        headers=AUTH_HEADERS
    )

    assert response.status_code == 200

    body = response.json()
    assert body["symbol"] == "BTCUSDT"
    assert body["interval"] == "5m"
    assert body["count"] == 5
    assert len(body["data"]) == 5


def test_market_data_not_found(client):
    response = client.get(
        "/market-data",
        params={"symbol": "ETHUSDT", "interval": "5m"},
        headers=AUTH_HEADERS
    )

    assert response.status_code == 404


def test_market_data_unauthorized(client):
    """
    Test sans API Key → doit échouer
    """
    response = client.get(
        "/market-data",
        params={"symbol": "BTCUSDT", "interval": "5m"}
    )

    assert response.status_code in (401, 422)

# ============================
# Tests /latest-candle
# ============================

def test_latest_candle_ok(client):
    response = client.get(
        "/latest-candle",
        params={"symbol": "BTCUSDT", "interval": "5m"},
        headers=AUTH_HEADERS
    )

    assert response.status_code == 200

    body = response.json()
    assert body["symbol"] == "BTCUSDT"
    assert body["interval"] == "5m"
    assert "open_time" in body
    assert "close" in body


def test_latest_candle_not_found(client):
    response = client.get(
        "/latest-candle",
        params={"symbol": "ETHUSDT", "interval": "5m"},
        headers=AUTH_HEADERS
    )

    assert response.status_code == 404
