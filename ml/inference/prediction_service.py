import os
import time
import pickle
from datetime import datetime, timezone

import pandas as pd
import ta
import yaml
from pymongo import MongoClient
from dotenv import load_dotenv

# =========================================================
# Paths and environment
# =========================================================

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(os.path.dirname(CURRENT_DIR))

ENV_PATH = os.path.join(BASE_DIR, ".env")
CONFIG_PATH = os.path.join(BASE_DIR, "config.yaml")

load_dotenv(ENV_PATH)

# =========================================================
# Pipeline start log
# =========================================================

start_run = datetime.now(timezone.utc)
print(f"[PIPELINE START] {start_run.isoformat()}")

# =========================================================
# Load config
# =========================================================

with open(CONFIG_PATH, "r") as f:
    config = yaml.safe_load(f)

ML_CONFIG = config["ml"]
INTERVAL = ML_CONFIG["interval"]
WINDOW_SIZE = ML_CONFIG["window_size"]
MODEL_CONFIG = ML_CONFIG["models"]

# =========================================================
# MongoDB
# =========================================================

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("MONGODB_DB")]

market_collection = db[config["mongodb"]["collections"]["klines"]]
decision_collection = db["decisions"]

# =========================================================
# Load models (one per symbol)
# =========================================================

MODELS = {}

for symbol, params in MODEL_CONFIG.items():
    model_path = os.path.join(BASE_DIR, params["model_path"])
    with open(model_path, "rb") as f:
        MODELS[symbol] = pickle.load(f)
    print(f"[MODEL LOADED] {symbol} -> {params['model_path']}")

# =========================================================
# Feature configuration
# =========================================================

FEATURE_COLS = [
    "rsi_14",
    "sma_10", "ema_10",
    "sma_30", "ema_30",
    "macd", "macd_signal"
]

POLL_INTERVAL = 30  # seconds

# =========================================================
# Feature engineering
# =========================================================

def compute_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    df["rsi_14"] = ta.momentum.RSIIndicator(df["close"], 14).rsi()

    df["sma_10"] = ta.trend.SMAIndicator(df["close"], 10).sma_indicator()
    df["sma_30"] = ta.trend.SMAIndicator(df["close"], 30).sma_indicator()

    df["ema_10"] = ta.trend.EMAIndicator(df["close"], 10).ema_indicator()
    df["ema_30"] = ta.trend.EMAIndicator(df["close"], 30).ema_indicator()

    macd = ta.trend.MACD(df["close"])
    df["macd"] = macd.macd()
    df["macd_signal"] = macd.macd_signal()

    return df

# =========================================================
# Inference logic
# =========================================================

def run_inference(symbol: str):
    cursor = (
        market_collection.find(
            {"symbol": symbol, "interval": INTERVAL}
        )
        .sort("open_time", -1)
        .limit(WINDOW_SIZE)
    )

    candles = list(cursor)
    if len(candles) < WINDOW_SIZE:
        return None

    df = (
        pd.DataFrame(candles)
        .sort_values("open_time")
        .reset_index(drop=True)
    )

    df = compute_features(df)

    # Anti data leakage
    df[FEATURE_COLS] = df[FEATURE_COLS].shift(1)
    df = df.dropna()

    if df.empty:
        return None

    X = df[FEATURE_COLS].iloc[[-1]]
    model = MODELS[symbol]
    prediction = model.predict(X)[0]

    return {
        "symbol": symbol,
        "interval": INTERVAL,
        "open_time": df.iloc[-1]["open_time"],
        "decision": prediction,
        "model_version": os.path.basename(
            MODEL_CONFIG[symbol]["model_path"]
        ),
        "created_at": datetime.now(timezone.utc)
    }

# =========================================================
# Main loop
# =========================================================

def main():
    print("[SERVICE START] Prediction service running")

    last_processed = {}

    while True:
        try:
            for symbol in MODELS.keys():
                latest = market_collection.find_one(
                    {"symbol": symbol, "interval": INTERVAL},
                    sort=[("open_time", -1)]
                )

                if not latest:
                    continue

                last_time = latest["open_time"]
                key = f"{symbol}_{INTERVAL}"

                if last_processed.get(key) == last_time:
                    continue

                decision = run_inference(symbol)
                if decision:
                    decision_collection.insert_one(decision)
                    last_processed[key] = last_time
                    print(
                        f"[PREDICTION] symbol={symbol} "
                        f"interval={INTERVAL} "
                        f"open_time={last_time.isoformat()} "
                        f"decision={decision['decision']}"
                    )

            time.sleep(POLL_INTERVAL)

        except Exception as e:
            print(f"[ERROR] Prediction service error: {e}")
            time.sleep(POLL_INTERVAL)

# =========================================================
# Entry point
# =========================================================

if __name__ == "__main__":
    main()
