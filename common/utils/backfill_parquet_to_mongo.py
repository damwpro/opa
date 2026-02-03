import os
from datetime import timezone

import pandas as pd
import yaml
from pymongo import MongoClient, InsertOne
from pymongo.errors import BulkWriteError
from dotenv import load_dotenv

# =========================================================
# Paths and ENV
# =========================================================

BASE_DIR = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

ENV_PATH = os.path.join(BASE_DIR, ".env")
CONFIG_PATH = os.path.join(BASE_DIR, "common", "config", "config.yaml")

load_dotenv(ENV_PATH)

# =========================================================
# Load config
# =========================================================

with open(CONFIG_PATH, "r") as f:
    config = yaml.safe_load(f)

S3_CONFIG = config["s3"]

# =========================================================
# Parameters (à adapter / factoriser ensuite)
# =========================================================

SYMBOL = "BTCUSDT"
INTERVAL = "1m"
YEAR = "2026"

S3_BUCKET = os.getenv("S3_BUCKET_NAME")

S3_KEY = S3_CONFIG["bronze_key_template"].format(
    symbol=SYMBOL,
    interval=INTERVAL,
    year=YEAR
)

S3_PATH = f"s3://{S3_BUCKET}/{S3_KEY}"

# =========================================================
# MongoDB
# =========================================================

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("MONGODB_DB")]
collection = db[os.getenv("MONGODB_COLLECTION")]

# =========================================================
# Backfill logic
# =========================================================

def backfill():
    print("[BACKFILL START]")
    print(f"[S3 PATH] {S3_PATH}")

    df = pd.read_parquet(S3_PATH)
    print(f"[ROWS READ] {len(df)}")

    df = df.sort_values("open_time").reset_index(drop=True)

    requests = []

    for _, row in df.iterrows():
        doc = {
            "symbol": SYMBOL,
            "interval": INTERVAL,
            "open_time": row["open_time"].to_pydatetime(),
            "close_time": row["close_time"].to_pydatetime(),
            "open": float(row["open"]),
            "high": float(row["high"]),
            "low": float(row["low"]),
            "close": float(row["close"]),
            "volume": float(row["volume"]),
            "quote_volume": float(row["quote_asset_volume"]),
            "number_of_trades": int(row["number_of_trades"]),
            "event_time": row["close_time"].to_pydatetime(),
            "source": "historical"
        }
        requests.append(InsertOne(doc))

    try:
        result = collection.bulk_write(requests, ordered=False)
        print(f"[INSERTED] {result.inserted_count} documents")

    except BulkWriteError as e:
        inserted = e.details.get("nInserted", 0)
        print(f"[PARTIAL INSERT] {inserted} documents (duplicates skipped)")

    print("[BACKFILL DONE]")

# =========================================================
# Entry point
# =========================================================

if __name__ == "__main__":
    backfill()
