import pandas as pd

FEATURE_COLS = [
    "rsi_14",
    "sma_10", "ema_10",
    "sma_30", "ema_30",
    "macd", "macd_signal"
]


def compute_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute technical indicators used by OPA models.
    Assumes df is ordered by open_time.
    """

    df = df.copy()

    # ===== EMA / SMA =====
    df["sma_10"] = df["close"].rolling(10).mean()
    df["sma_30"] = df["close"].rolling(30).mean()

    df["ema_10"] = df["close"].ewm(span=10, adjust=False).mean()
    df["ema_30"] = df["close"].ewm(span=30, adjust=False).mean()

    # ===== RSI 14 =====
    delta = df["close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.rolling(14).mean()
    avg_loss = loss.rolling(14).mean()
    rs = avg_gain / avg_loss

    df["rsi_14"] = 100 - (100 / (1 + rs))

    # ===== MACD =====
    ema_12 = df["close"].ewm(span=12, adjust=False).mean()
    ema_26 = df["close"].ewm(span=26, adjust=False).mean()

    df["macd"] = ema_12 - ema_26
    df["macd_signal"] = df["macd"].ewm(span=9, adjust=False).mean()

    return df

def prepare_latest_features(df: pd.DataFrame):
    """
    Prepare features for inference:
    - compute features
    - shift to avoid data leakage
    - return latest row
    """

    df = compute_features(df)

    # Anti data leakage
    df[FEATURE_COLS] = df[FEATURE_COLS].shift(1)
    df = df.dropna()

    if df.empty:
        return None

    return df[FEATURE_COLS].iloc[[-1]]
