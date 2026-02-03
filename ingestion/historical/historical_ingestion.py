import os
import asyncio
import argparse
import httpx
import pandas as pd
from datetime import datetime, timedelta, timezone
from typing import List, Optional
import boto3
from common.utils.config import load_config


# =====================================================
# Setup
# =====================================================

AWS_REGION = os.getenv("AWS_REGION")
S3_BUCKET = os.getenv("S3_BUCKET_NAME")

s3 = boto3.client(
    "s3",
    aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
    aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    region_name=AWS_REGION,
)

TMP_DIR = os.getenv("TMP_DIR", "/tmp/historical_ingestion")
os.makedirs(TMP_DIR, exist_ok=True)

# =====================================================
# Utils
# =====================================================

def to_ts(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def s3_key(config, symbol, interval, year):
    return config["s3"]["bronze_key_template"].format(
        symbol=symbol, interval=interval, year=year
    )


def s3_exists(key: str) -> bool:
    try:
        s3.head_object(Bucket=S3_BUCKET, Key=key)
        return True
    except Exception:
        return False


def read_max_open_time(config, symbol, interval, year) -> Optional[pd.Timestamp]:
    key = s3_key(config, symbol, interval, year)
    if not s3_exists(key):
        return None

    path = os.path.join(TMP_DIR, f"check_{symbol}_{interval}_{year}.parquet")
    s3.download_file(S3_BUCKET, key, path)
    df = pd.read_parquet(path, columns=["open_time"])
    os.remove(path)

    return df["open_time"].max()


def klines_to_df(klines: List[list]) -> pd.DataFrame:
    df = pd.DataFrame(
        klines,
        columns=[
            "open_time", "open", "high", "low", "close", "volume",
            "close_time", "quote_asset_volume", "number_of_trades",
            "taker_buy_base_volume", "taker_buy_quote_volume", "ignore"
        ]
    )

    # =====================================================
    # IMPORTANT : forcer TIMESTAMP en millisecondes pour Spark
    # =====================================================

    df["open_time"] = (
        pd.to_datetime(df["open_time"], unit="ms", utc=True)
        .dt.tz_convert(None)
        .astype("datetime64[ms]")
    )

    df["close_time"] = (
        pd.to_datetime(df["close_time"], unit="ms", utc=True)
        .dt.tz_convert(None)
        .astype("datetime64[ms]")
    )

    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = df[col].astype(float)

    df["year"] = df["open_time"].dt.year
    return df

# =====================================================
# Binance pagination
# =====================================================

async def fetch_klines(
    client, base_url, limit, symbol, interval, start_ts, end_ts
):
    all_klines = []
    cursor = start_ts

    while True:
        params = {
            "symbol": symbol,
            "interval": interval,
            "startTime": cursor,
            "endTime": end_ts,
            "limit": limit,
        }

        r = await client.get(base_url, params=params)
        r.raise_for_status()
        klines = r.json()

        if not klines:
            break

        all_klines.extend(klines)
        cursor = klines[-1][6] + 1

        if cursor >= end_ts or len(klines) < limit:
            break

    return all_klines

# =====================================================
# Core logic
# =====================================================

async def process_symbol_interval(
    client, config, symbol, interval, mode, start_date
):
    print(f"[START] {symbol} - {interval}")

    now = datetime.now(timezone.utc)
    end_ts = to_ts(now)

    # =========================
    # MODE REBUILD
    # =========================
    if mode == "rebuild":
        start_ts = to_ts(start_date)

        klines = await fetch_klines(
            client,
            config["binance"]["base_url_api"],
            config["binance"]["max_limit"],
            symbol,
            interval,
            start_ts,
            end_ts,
        )

        df = klines_to_df(klines)

        for year, df_year in df.groupby("year"):
            key = s3_key(config, symbol, interval, year)
            path = os.path.join(TMP_DIR, f"{symbol}_{interval}_{year}.parquet")

            df_year.drop(columns=["year"]) \
                   .sort_values("open_time") \
                   .to_parquet(path, engine="pyarrow", index=False)

            s3.upload_file(path, S3_BUCKET, key)
            os.remove(path)

            print(f"[REBUILT] {key}")

        return

    # =========================
    # MODE INCREMENTAL
    # =========================

    existing_years = set()
    global_max_ts = None

    for year in range(start_date.year, now.year + 1):
        max_ts = read_max_open_time(config, symbol, interval, year)
        if max_ts is not None:
            existing_years.add(year)
            if global_max_ts is None or max_ts > global_max_ts:
                global_max_ts = max_ts

    # Backfill des années manquantes
    if global_max_ts:
        last_year = global_max_ts.year
        for year in range(start_date.year, last_year):
            if year not in existing_years:
                print(f"[BACKFILL] {symbol} {interval} {year}")

                year_start = datetime(year, 1, 1, tzinfo=timezone.utc)
                year_end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)

                klines = await fetch_klines(
                    client,
                    config["binance"]["base_url_api"],
                    config["binance"]["max_limit"],
                    symbol,
                    interval,
                    to_ts(year_start),
                    to_ts(year_end),
                )

                if not klines:
                    continue

                df = klines_to_df(klines)
                path = os.path.join(TMP_DIR, f"{symbol}_{interval}_{year}.parquet")

                df.drop(columns=["year"]) \
                  .sort_values("open_time") \
                  .to_parquet(path, engine="pyarrow", index=False)

                key = s3_key(config, symbol, interval, year)
                s3.upload_file(path, S3_BUCKET, key)
                os.remove(path)

                print(f"[BACKFILLED] {key}")

    # Incremental forward
    if global_max_ts:
        start_ts = to_ts(global_max_ts + timedelta(milliseconds=1))
    else:
        start_ts = to_ts(start_date)

    klines = await fetch_klines(
        client,
        config["binance"]["base_url_api"],
        config["binance"]["max_limit"],
        symbol,
        interval,
        start_ts,
        end_ts,
    )

    if not klines:
        print(f"[NO UPDATE] {symbol} - {interval}")
        return

    df_new = klines_to_df(klines)

    for year, df_year in df_new.groupby("year"):
        key = s3_key(config, symbol, interval, year)
        path = os.path.join(TMP_DIR, f"{symbol}_{interval}_{year}.parquet")

        if s3_exists(key):
            s3.download_file(S3_BUCKET, key, path)
            df_old = pd.read_parquet(path)
            df_final = (
                pd.concat([df_old, df_year])
                .drop_duplicates(subset=["open_time"])
                .sort_values("open_time")
            )
        else:
            df_final = df_year.sort_values("open_time")

        df_final.drop(columns=["year"]) \
                .to_parquet(path, engine="pyarrow", index=False)

        s3.upload_file(path, S3_BUCKET, key)
        os.remove(path)

        print(f"[UPDATED] {key}")

# =====================================================
# Main
# =====================================================

async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        choices=["incremental", "rebuild"],
        default="incremental"
    )
    parser.add_argument(
        "--start-date",
        help="Override default start date (YYYY-MM-DD)",
        default=None
    )
    args = parser.parse_args()

    config = load_config()

    if args.start_date:
        start_date = pd.to_datetime(args.start_date, utc=True)
    else:
        start_date = pd.to_datetime(
            config["historical"]["default_start_date"], utc=True
        )

    start_run = datetime.now(timezone.utc)
    print(f"[PIPELINE START] {start_run.isoformat()}")
    print(f"[CONFIG] mode={args.mode} | start_date={start_date.date()}")

    async with httpx.AsyncClient(
        timeout=config["binance"]["timeout_seconds"]
    ) as client:
        tasks = []
        for symbol in config["symbols"]:
            for interval in config["intervals"]:
                tasks.append(
                    process_symbol_interval(
                        client,
                        config,
                        symbol,
                        interval,
                        args.mode,
                        start_date
                    )
                )
        await asyncio.gather(*tasks)

    end_run = datetime.now(timezone.utc)
    print(f"[PIPELINE END] {end_run.isoformat()}")
    print(f"[DURATION] {end_run - start_run}")

if __name__ == "__main__":
    asyncio.run(main())
