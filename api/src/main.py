import os
import mlflow
import pandas as pd
import time
from prometheus_client import Counter, Histogram, Gauge, generate_latest
from fastapi import FastAPI, HTTPException, Depends, Response
from fastapi.concurrency import asynccontextmanager
from fastapi.security import APIKeyHeader
from pydantic import BaseModel
from typing import Dict, Tuple
from pymongo import MongoClient

from common.utils.config import load_config
from common.utils.features import prepare_latest_features, compute_features, FEATURE_COLS


api_key_scheme = APIKeyHeader(
    name="X-API-Key",
    auto_error=True
)

# =====================================================
# Config
# =====================================================

config = load_config()

MLFLOW_URI = os.getenv("MLFLOW_URI", "http://mlflow:5000")
EXPERIMENT_NAME = config["mlflow"]["experiment_name"]

INTERVALS = config["intervals"]
HORIZON = config["ml"]["horizon"]
WINDOW_SIZE = config["ml"]["window_size"]

mlflow.set_tracking_uri(MLFLOW_URI)
client = mlflow.tracking.MlflowClient()

models: Dict[Tuple[str, str], dict] = {}

# =====================================================
# Prometheus Metrics
# =====================================================

REQUEST_COUNT = Counter(
    "api_requests_total",
    "Total number of API requests"
)

REQUEST_LATENCY = Histogram(
    "api_request_latency_seconds",
    "API request latency in seconds"
)

PREDICTION_COUNT = Counter(
    "api_predictions_total",
    "Total number of predictions made"
)

MONGO_ERRORS = Counter(
    "api_mongo_errors_total",
    "Total number of MongoDB errors"
)

API_HEALTH = Gauge(
    "api_health_status",
    "Health status of the API (1 = up, 0 = down)"
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan handler: appelé au démarrage et à l'arrêt de l'API
    """
    global models
    models = {}

    API_HEALTH.set(1)

    print("[API] Starting model loading...")

    experiment = client.get_experiment_by_name(EXPERIMENT_NAME)
    if experiment is None:
        print("[API] No MLflow experiment found")
        yield
        return

    # =================================================
    # Chargement 1 modèle par (symbol, interval)
    # =================================================
    for symbol in config["symbols"]:
        for interval in INTERVALS:

            runs = client.search_runs(
                experiment_ids=[experiment.experiment_id],
                filter_string=(
                    f"params.symbol = '{symbol}' "
                    f"and params.interval = '{interval}'"
                ),
                order_by=["start_time DESC"],
                max_results=1,
            )

            if not runs:
                print(f"[API] No run found for {symbol} ({interval})")
                continue

            run = runs[0]

            artifact_path = f"{symbol}_{interval}_h{HORIZON}"
            model_uri = f"runs:/{run.info.run_id}/{artifact_path}"

            print(f"[API] Loading model for {symbol} ({interval})")
            print(f"[API] → {model_uri}")

            try:
                model = mlflow.sklearn.load_model(model_uri)

                models[(symbol, interval)] = {
                    "model": model,
                    "run_id": run.info.run_id,
                    "artifact_path": artifact_path,
                    "start_time": run.info.start_time,
                }

                print(f"[API] Loaded model for {symbol} ({interval})")

            except Exception as e:
                print(f"[API] Failed to load model for {symbol} ({interval}): {e}")

    print("[API] Model loading finished")

    yield

    print("[API] Shutdown: cleaning resources")
    API_HEALTH.set(0)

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

@app.middleware("http")
async def prometheus_middleware(request, call_next):
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time

    REQUEST_COUNT.inc()
    REQUEST_LATENCY.observe(duration)

    return response

# =====================================================
# Security
# =====================================================

def verify_api_key(api_key: str = Depends(api_key_scheme)):
    if api_key != os.getenv("API_KEY"):
        raise HTTPException(status_code=401, detail="Invalid API Key")


# =====================================================
# MongoDB
# =====================================================

def get_market_collection():
    mongo_uri = os.getenv("MONGODB_URI")
    mongo_db = os.getenv("MONGODB_DB")
    collection_klines = config["mongodb"]["collections"]["klines"]

    if not all([mongo_uri, mongo_db, collection_klines]):
        raise RuntimeError("MongoDB environment variables are not set")

    try:
        client = MongoClient(mongo_uri)
        db = client[mongo_db]
        return db[collection_klines]
    except Exception:
        MONGO_ERRORS.inc()
        raise

def get_latest_run(symbol: str, interval: str):     # CHANGÉ
    experiment = client.get_experiment_by_name(EXPERIMENT_NAME)
    runs = client.search_runs(
        experiment_ids=[experiment.experiment_id],
        filter_string=(
            f"params.symbol = '{symbol}' "
            f"and params.interval = '{interval}'"
        ),                                           # CHANGÉ
        order_by=["start_time DESC"],
        max_results=1,
    )
    return runs[0] if runs else None


# =====================================================
# Models
# =====================================================

class PredictionRequest(BaseModel):
    symbol: str
    interval: str


class PredictionResponse(BaseModel):
    symbol: str
    interval: str
    prediction: str
    confidence: float


# =====================================================
# Endpoints
# =====================================================

# Retourne l'état de l'API et les modèles ML actuellement chargés en mémoire.
@app.get("/health", tags=["Health"])
def health():
    return {
        "status": "ok",
        "models": {
            f"{symbol}_{interval}": {
                "run_id": data["run_id"],
                "artifact_path": data["artifact_path"],
                "start_time": data["start_time"],
            }
            for (symbol, interval), data in models.items()
        }
    }

# Génère une prédiction ML et son niveau de confiance pour un symbole et intervalle donnés.
@app.post(
    "/predict",
    tags=["Prediction"],
    response_model=PredictionResponse,
    dependencies=[Depends(verify_api_key)]
)
def predict(req: PredictionRequest):

    symbol = req.symbol
    interval = req.interval
    key = (symbol, interval)

    latest_run = get_latest_run(symbol, interval)
    if latest_run is None:
        raise HTTPException(404, "No model found for symbol/interval")

    latest_run_id = latest_run.info.run_id

    # Reload si nouveau run
    if (
        key not in models
        or models[key]["run_id"] != latest_run_id
    ):
        artifact_path = f"{symbol}_{interval}_h{HORIZON}"
        model_uri = f"runs:/{latest_run_id}/{artifact_path}"

        model = mlflow.sklearn.load_model(model_uri)

        models[key] = {
            "model": model,
            "run_id": latest_run_id,
            "artifact_path": artifact_path,
            "start_time": latest_run.info.start_time,
        }

        print(f"[API] Reloaded model for {symbol} ({interval})")

    model = models[key]["model"]

    # Récupération MongoDB
    market_collection = get_market_collection()
    cursor = (
        market_collection.find(
            {"symbol": symbol, "interval": interval}
        )
        .sort("open_time", -1)
        .limit(WINDOW_SIZE)
    )

    candles = list(cursor)
    if len(candles) < WINDOW_SIZE:
        raise HTTPException(
            400,
            f"Not enough market data for {symbol} ({interval}) "
            f"({len(candles)}/{WINDOW_SIZE})"
        )

    df = (
        pd.DataFrame(candles)
        .sort_values("open_time")
        .reset_index(drop=True)
    )

    X = prepare_latest_features(df)
    if X is None:
        raise HTTPException(400, "Feature computation failed")

    # ----- Prediction + confidence -----
    probas = model.predict_proba(X)[0]
    pred_idx = probas.argmax()

    prediction = model.classes_[pred_idx]
    confidence = float(probas[pred_idx])

    PREDICTION_COUNT.inc()

    return {
        "symbol": symbol,
        "interval": interval,
        "prediction": prediction,
        "confidence": confidence,
        "run_id": models[key]["run_id"],
    }


# Retourne les dernières données de marché enrichies avec les indicateurs techniques calculés.
@app.get(
    "/market-data",
    tags=["Market Data"],
    dependencies=[Depends(verify_api_key)]
)
def get_market_data(
    symbol: str,
    interval: str,
    limit: int = 100
):
    market_collection = get_market_collection()

    limit_with_window_size = limit + WINDOW_SIZE

    cursor = (
        market_collection.find(
            {"symbol": symbol, "interval": interval},
            {"_id": 0}
        )
        .sort("open_time", -1)
        .limit(limit_with_window_size)
    )

    data = list(cursor)

    if not data:
        raise HTTPException(
            status_code=404,
            detail=f"No market data found for {symbol} ({interval})"
        )

    if len(data) < limit_with_window_size:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Not enough market data to compute indicators for {symbol} "
                f"({len(data)}/{limit_with_window_size})"
            )
        )

    data = list(reversed(data))

    df = pd.DataFrame(data)

    df = compute_features(df)
    df = df.dropna().reset_index(drop=True)

    if len(df) < limit:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Feature computation resulted in insufficient rows "
                f"({len(df)}/{limit})"
            )
        )

    df = df.tail(limit)

    return {
        "symbol": symbol,
        "interval": interval,
        "count": len(df),
        "features": FEATURE_COLS,
        "data": df.to_dict(orient="records")
    }

# Expose les métriques Prometheus pour le monitoring de l'API.
@app.get(
    "/metrics",
    tags=["Metrics"]
)
def metrics():
    return Response(generate_latest(), media_type="text/plain")
