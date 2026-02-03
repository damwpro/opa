import os
import mlflow
import pandas as pd

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Dict

from pymongo import MongoClient

from common.utils.config import load_config
from api.inference import prepare_latest_features


# =====================================================
# Config
# =====================================================

mongo_client = MongoClient(os.getenv("MONGODB_URI"))
db = mongo_client[os.getenv("MONGODB_DB")]
market_collection = db[os.getenv("MONGODB_COLLECTION")]

config = load_config()

MLFLOW_URI = config["mlflow"]["tracking_uri"]
EXPERIMENT_NAME = config["mlflow"]["experiment_name"]

INTERVAL = config["ml"]["interval"]
HORIZON = config["ml"]["horizon"]
WINDOW_SIZE = config["ml"]["window_size"]

mlflow.set_tracking_uri(MLFLOW_URI)
client = mlflow.tracking.MlflowClient()

models: Dict[str, object] = {}

app = FastAPI(title=config["api"]["title"], version=config["api"]["version"])


# =====================================================
# Startup: load latest model per symbol
# =====================================================

@app.on_event("startup")
def load_models():
    global models
    models = {}

    print("[API] Starting model loading...")

    experiment = client.get_experiment_by_name(EXPERIMENT_NAME)
    if experiment is None:
        print("[API] No MLflow experiment found")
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

        artifact_path = f"{symbol}_{config['ml']['interval']}_h{config['ml']['horizon']}"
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
# Schemas
# =====================================================

class PredictionRequest(BaseModel):
    symbol: str


class PredictionResponse(BaseModel):
    symbol: str
    prediction: str


# =====================================================
# Endpoints
# =====================================================

@app.get("/health")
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

@app.post("/predict", response_model=PredictionResponse)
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
