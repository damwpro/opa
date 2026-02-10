import os
import pandas as pd

from pyspark.sql import SparkSession
from common.utils.config import load_config
from common.utils.features import compute_features, FEATURE_COLS


# =====================================================
# Config & env
# =====================================================

config = load_config()

S3_BUCKET = os.getenv("S3_BUCKET_NAME")
if not S3_BUCKET:
    raise RuntimeError("S3_BUCKET_NAME not set")

SYMBOLS = config["symbols"]
INTERVALS = config["intervals"]

bronze_template = config["s3"]["bronze_key_template"]
silver_template = config["s3"]["silver_key_template"]

bronze_all_years = bronze_template.replace("{year}", "*")


# =====================================================
# Spark session
# =====================================================

spark = (
    SparkSession.builder
    .appName("opa-silver-build")
    .getOrCreate()
)


# =====================================================
# Silver build
# =====================================================

for symbol in SYMBOLS:
    for interval in INTERVALS:

        bronze_path = (
            f"s3a://{S3_BUCKET}/"
            + bronze_all_years.format(symbol=symbol, interval=interval)
        )

        silver_path = (
            f"s3a://{S3_BUCKET}/"
            + silver_template.format(symbol=symbol, interval=interval)
        )

        print(f"\n[PROCESSING] {symbol} {interval}")
        print(f"[BRONZE] {bronze_path}")
        print(f"[SILVER] {silver_path}")

        # ---- 1. Lecture Spark
        df_spark = spark.read.parquet(bronze_path)

        # ---- 2. Spark -> Pandas
        df = df_spark.toPandas()

        if df.empty:
            print("[SKIP] Empty dataframe")
            continue

        df = df.sort_values("open_time")

        # ---- 3. Calcul des features (Pandas, code commun)
        df = compute_features(df)

        # anti data leakage
        df[FEATURE_COLS] = df[FEATURE_COLS].shift(1)
        df = df.dropna(subset=FEATURE_COLS)

        # ---- 4. Pandas -> Spark
        df_silver = spark.createDataFrame(df)

        # ---- 5. Écriture Silver
        df_silver = df_silver.coalesce(1)
        df_silver.write.mode("overwrite").parquet(silver_path)

    print(f"[DONE] {symbol}")


spark.stop()
