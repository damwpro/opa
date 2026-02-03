import pandas as pd
import ta

FEATURE_COLS = [
    "rsi_14",
    "sma_10", "ema_10",
    "sma_30", "ema_30",
    "macd", "macd_signal"
]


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


def prepare_latest_features(df: pd.DataFrame):
    df = compute_features(df)

    # Anti data leakage
    df[FEATURE_COLS] = df[FEATURE_COLS].shift(1)
    df = df.dropna()

    if df.empty:
        return None

    return df[FEATURE_COLS].iloc[[-1]]
