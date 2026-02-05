import os
import mlflow
import pandas as pd
from fastapi import FastAPI, HTTPException, Depends
from fastapi.concurrency import asynccontextmanager
from fastapi.security import APIKeyHeader
from pydantic import BaseModel
from typing import Dict
from pymongo import MongoClient
from common.utils.config import load_config
from api.src.inference import prepare_latest_features

api_key_scheme = APIKeyHeader(
    name="X-API-Key",
    auto_error=True
)

# =====================================================
# Config
# =====================================================

config = load_config()

MLFLOW_URI = config["mlflow"]["tracking_uri"]
EXPERIMENT_NAME = config["mlflow"]["experiment_name"]

INTERVAL = config["ml"]["interval"]
HORIZON = config["ml"]["horizon"]
WINDOW_SIZE = config["ml"]["window_size"]

mlflow.set_tracking_uri(MLFLOW_URI)
client = mlflow.tracking.MlflowClient()

models: Dict[str, object] = {}

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan handler: appelé au démarrage et à l'arrêt de l'API
    """

    global models
    models = {}

    print("[API] Starting model loading...")

    experiment = client.get_experiment_by_name(EXPERIMENT_NAME)
    if experiment is None:
        print("[API] No MLflow experiment found")
        yield
        return

    for symbol in config["symbols"]:
        runs = client.search_runs(
            experiment_ids=[experiment.experiment_id],
            filter_string=f"params.symbol = '{symbol}'",
            order_by=["start_time DESC"],
            max_results=1,
        )

        if not runs:
            print(f"[API] No run found for {symbol}")
            continue

        run = runs[0]

        artifact_path = f"{symbol}_{INTERVAL}_h{HORIZON}"
        model_uri = f"runs:/{run.info.run_id}/{artifact_path}"

        print(f"[API] Loading model for {symbol}")
        print(f"[API] → {model_uri}")

        try:
            model = mlflow.sklearn.load_model(model_uri)

            models[symbol] = {
                "model": model,
                "run_id": run.info.run_id,
                "artifact_path": artifact_path,
                "start_time": run.info.start_time,
            }

            print(f"[API] Loaded model for {symbol}")

        except Exception as e:
            print(f"[API] Failed to load model for {symbol}: {e}")

    print("[API] Model loading finished")

    # l'app tourne ici
    yield

    # ici ce serait le shutdown (optionnel)
    print("[API] Shutdown: cleaning resources")


app = FastAPI(
    title=config["api"]["title"],
    version=config["api"]["version"],
    openapi_tags=[
        {"name": "Health", "description": "API health check"},
        {"name": "Prediction", "description": "ML predictions"},
        {"name": "Market Data", "description": "Market data for Streamlit"},
    ],
    lifespan=lifespan
)

# =====================================================
# Startup: load latest model per symbol
# =====================================================

def verify_api_key(api_key: str = Depends(api_key_scheme)):
    if api_key != os.getenv("API_KEY"):
        raise HTTPException(status_code=401, detail="Invalid API Key")


def get_market_collection():
    mongo_uri = os.getenv("MONGODB_URI")
    mongo_db = os.getenv("MONGODB_DB")
    mongo_collection = os.getenv("MONGODB_COLLECTION")

    if not all([mongo_uri, mongo_db, mongo_collection]):
        raise RuntimeError("MongoDB environment variables are not set")

    client = MongoClient(mongo_uri)
    db = client[mongo_db]
    return db[mongo_collection]

def get_latest_run(symbol: str):
    experiment = client.get_experiment_by_name(EXPERIMENT_NAME)
    runs = client.search_runs(
        experiment_ids=[experiment.experiment_id],
        filter_string=f"params.symbol = '{symbol}'",
        order_by=["start_time DESC"],
        max_results=1,
    )
    return runs[0] if runs else None


# =====================================================
# Models
# =====================================================

class PredictionRequest(BaseModel):
    symbol: str


class PredictionResponse(BaseModel):
    symbol: str
    prediction: str


# =====================================================
# Endpoints
# =====================================================

@app.get("/health", tags=["Health"])
def health():
    return {
        "status": "ok",
        "models": {
            symbol: {
                "run_id": data["run_id"],
                "artifact_path": data["artifact_path"],
                "start_time": data["start_time"],
            }
            for symbol, data in models.items()
        }
    }

@app.post(
    "/predict", 
    tags=["Prediction"], 
    response_model=PredictionResponse, 
    dependencies=[Depends(verify_api_key)]
)
def predict(req: PredictionRequest):

    symbol = req.symbol

    # Vérifier le dernier run MLflow
    latest_run = get_latest_run(symbol)
    if latest_run is None:
        raise HTTPException(404, "No model found for symbol")

    latest_run_id = latest_run.info.run_id

    # Reload du modèle si nouveau run
    if (
        symbol not in models
        or models[symbol]["run_id"] != latest_run_id
    ):
        artifact_path = f"{symbol}_{INTERVAL}_h{config['ml']['horizon']}"
        model_uri = f"runs:/{latest_run_id}/{artifact_path}"

        model = mlflow.sklearn.load_model(model_uri)

        models[symbol] = {
            "model": model,
            "run_id": latest_run_id,
            "artifact_path": artifact_path,
        }

        print(f"[API] Reloaded model for {symbol}")

    model = models[symbol]["model"]

    # Récupération MongoDB
    market_collection = get_market_collection()
    cursor = (
        market_collection.find(
            {"symbol": symbol, "interval": INTERVAL}
        )
        .sort("open_time", -1)
        .limit(WINDOW_SIZE)
    )

    candles = list(cursor)
    if len(candles) < WINDOW_SIZE:
        raise HTTPException(
            400,
            f"Not enough market data for {symbol} ({len(candles)}/{WINDOW_SIZE})"
        )

    df = (
        pd.DataFrame(candles)
        .sort_values("open_time")
        .reset_index(drop=True)
    )

    # Feature engineering + anti-leakage
    X = prepare_latest_features(df)
    if X is None:
        raise HTTPException(400, "Feature computation failed")

    # Prédiction
    prediction = model.predict(X)[0]

    return {
        "symbol": symbol,
        "prediction": prediction,
        "run_id": models[symbol]["run_id"],
    }

@app.get(
    "/market-data", 
    tags=["Market Data"], 
    dependencies=[Depends(verify_api_key)]
)
def get_market_data(
    symbol: str,
    interval: str,
    limit: int = 500
):
    """
    Renvoie les données OHLCV depuis MongoDB (collection klines)
    Utilisé par Streamlit
    """
    market_collection = get_market_collection()
    cursor = (
        market_collection.find(
            {
                "symbol": symbol,
                "interval": interval
            },
            {"_id": 0}
        )
        .sort("open_time", -1)
        .limit(limit)
    )

    data = list(cursor)

    if not data:
        raise HTTPException(
            status_code=404,
            detail=f"No market data found for {symbol} ({interval})"
        )

    return {
        "symbol": symbol,
        "interval": interval,
        "count": len(data),
        "data": list(reversed(data))  # ordre chronologique
    }

@app.get(
    "/latest-candle",
    tags=["Market Data"],
    dependencies=[Depends(verify_api_key)]
)
def latest_candle(symbol: str, interval: str):
    market_collection = get_market_collection()
    candle = market_collection.find_one(
        {"symbol": symbol, "interval": interval},
        sort=[("open_time", -1)],
        projection={"_id": 0}
    )

    if candle is None:
        raise HTTPException(404, "No data found")

    return candle
