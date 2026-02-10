import os
from datetime import timezone

import pandas as pd
import yaml
from pymongo import MongoClient, UpdateOne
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

SYMBOLS = config["symbols"]
INTERVALS = config["intervals"]
S3_CONFIG = config["s3"]

YEAR = "2026"

# =========================================================
# MongoDB
# =========================================================

client = MongoClient(os.getenv("MONGODB_URI"))
db = client[os.getenv("MONGODB_DB")]
collection = db[config["mongodb"]["collections"]["klines"]]

# =========================================================
# Backfill logic
# =========================================================

def backfill():
    print("[BACKFILL START]")
    print(f"[YEAR] {YEAR}")

    for symbol in SYMBOLS:
        for interval in INTERVALS:
            print(f"\n[PROCESSING] {symbol} | {interval}")

            s3_key = S3_CONFIG["bronze_key_template"].format(
                symbol=symbol,
                interval=interval,
                year=YEAR
            )

            s3_bucket = os.getenv("S3_BUCKET_NAME")
            s3_path = f"s3://{s3_bucket}/{s3_key}"

            print(f"[S3 PATH] {s3_path}")

            try:
                df = pd.read_parquet(s3_path)
            except Exception as e:
                print(f"[ERROR] Failed to read parquet: {e}")
                continue

            if df.empty:
                print("[SKIP] Empty dataframe")
                continue

            df = df.sort_values("open_time").reset_index(drop=True)
            print(f"[ROWS READ] {len(df)}")

            requests = []

            for _, row in df.iterrows():
                open_time = row["open_time"].to_pydatetime()

                doc = {
                    "symbol": symbol,
                    "interval": interval,
                    "open_time": open_time,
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

                requests.append(
                    UpdateOne(
                        {
                            "symbol": symbol,
                            "interval": interval,
                            "open_time": open_time,
                        },
                        {
                            "$setOnInsert": doc
                        },
                        upsert=True
                    )
                )

            if not requests:
                print("[SKIP] No documents to upsert")
                continue

            try:
                result = collection.bulk_write(requests, ordered=False)
                print(
                    f"[UPSERT DONE] "
                    f"Inserted: {result.upserted_count} | "
                    f"Matched (existing): {result.matched_count}"
                )

            except BulkWriteError as e:
                print("[ERROR] Bulk write error")
                print(e.details)

    print("\n[BACKFILL DONE]")

# =========================================================
# Entry point
# =========================================================

if __name__ == "__main__":
    backfill()
