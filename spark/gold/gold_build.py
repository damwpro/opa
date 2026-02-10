import os
from pyspark.sql import SparkSession, functions as F
from pyspark.sql.window import Window

from common.utils.config import load_config
from common.utils.horizon import compute_horizon_steps


# =====================================================
# Config & env
# =====================================================

config = load_config()

S3_BUCKET = os.getenv("S3_BUCKET_NAME")
if not S3_BUCKET:
    raise RuntimeError("S3_BUCKET_NAME not set")

SYMBOLS = config["symbols"]
INTERVALS = config["intervals"]

HORIZON = config["ml"]["horizon"]
BUY_THRESHOLD = config["ml"]["buy_threshold"]
SELL_THRESHOLD = config["ml"]["sell_threshold"]

silver_template = config["s3"]["silver_key_template"]
gold_template = config["s3"]["gold_key_template"]


# =====================================================
# Spark session
# =====================================================

spark = (
    SparkSession.builder
    .appName("opa-gold-build")
    .getOrCreate()
)


# =====================================================
# Gold dataset
# =====================================================

for symbol in SYMBOLS:
    for interval in INTERVALS:

        horizon_steps = compute_horizon_steps(HORIZON, interval)

        print(
            f"Building GOLD for {symbol} | interval={interval} "
            f"horizon={HORIZON} => {horizon_steps} steps"
        )

        silver_path = (
            f"s3a://{S3_BUCKET}/" +
            silver_template.format(symbol=symbol, interval=interval)
        )

        gold_path = (
            f"s3a://{S3_BUCKET}/" +
            gold_template.format(symbol=symbol, interval=interval)
        )

        df = (
            spark.read.parquet(silver_path)
            .orderBy("open_time")
        )

        w = Window.orderBy("open_time")

        df = df.withColumn(
            "future_close",
            F.lead("close", horizon_steps).over(w)   # CHANGÉ
        )

        df = df.withColumn(
            "future_return",
            (F.col("future_close") - F.col("close")) / F.col("close")
        )

        df = df.withColumn(
            "target",
            F.when(F.col("future_return") > BUY_THRESHOLD, F.lit("BUY"))
            .when(F.col("future_return") < SELL_THRESHOLD, F.lit("SELL"))
            .otherwise(F.lit("HOLD"))
        )

        (
            df
            .dropna(subset=["future_close"])
            .write
            .mode("overwrite")
            .parquet(gold_path)
        )

spark.stop()
