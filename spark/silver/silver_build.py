import os
from pyspark.sql import SparkSession, functions as F
from pyspark.sql.window import Window
from common.utils.config import load_config


# =====================================================
# Config & env
# =====================================================

config = load_config()

S3_BUCKET = os.getenv("S3_BUCKET_NAME")
if not S3_BUCKET:
    raise RuntimeError("S3_BUCKET_NAME not set")

SYMBOLS = config["symbols"]
INTERVAL = config["ml"]["interval"]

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
# Silver features
# =====================================================

for symbol in SYMBOLS:

    bronze_path = (
        f"s3a://{S3_BUCKET}/" +
        bronze_all_years.format(symbol=symbol, interval=INTERVAL)
    )

    silver_path = (
        f"s3a://{S3_BUCKET}/" +
        silver_template.format(symbol=symbol, interval=INTERVAL)
    )

    df = (
        spark.read.parquet(bronze_path)
        .withColumn("open_time", F.col("open_time").cast("timestamp"))
        .orderBy("open_time")
    )

    w = Window.orderBy("open_time")

    # ===== RSI 14 =====
    delta = F.col("close") - F.lag("close", 1).over(w)
    gain = F.when(delta > 0, delta).otherwise(0)
    loss = F.when(delta < 0, -delta).otherwise(0)

    avg_gain = F.avg(gain).over(w.rowsBetween(-14, 0))
    avg_loss = F.avg(loss).over(w.rowsBetween(-14, 0))

    rs = avg_gain / avg_loss
    df = df.withColumn("rsi_14", 100 - (100 / (1 + rs)))

    # ===== SMA / EMA =====
    df = df.withColumn("sma_10", F.avg("close").over(w.rowsBetween(-10, 0)))
    df = df.withColumn("sma_30", F.avg("close").over(w.rowsBetween(-30, 0)))
    df = df.withColumn("ema_10", F.avg("close").over(w.rowsBetween(-9, 0)))
    df = df.withColumn("ema_30", F.avg("close").over(w.rowsBetween(-29, 0)))

    # ===== MACD =====
    ema_12 = F.avg("close").over(w.rowsBetween(-11, 0))
    ema_26 = F.avg("close").over(w.rowsBetween(-25, 0))

    df = df.withColumn("macd", ema_12 - ema_26)
    df = df.withColumn("macd_signal", F.avg("macd").over(w.rowsBetween(-9, 0)))

    # ===== Anti data leakage =====
    feature_cols = [
        "rsi_14",
        "sma_10", "ema_10",
        "sma_30", "ema_30",
        "macd", "macd_signal"
    ]

    for c in feature_cols:
        df = df.withColumn(c, F.lag(c, 1).over(w))

    # ===== Write silver =====
    (
        df
        .dropna(subset=feature_cols)
        .write
        .mode("overwrite")
        .parquet(silver_path)
    )


spark.stop()
