import os
import requests
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from streamlit_autorefresh import st_autorefresh
from common.utils.config import load_config

# =====================================================
# Fixed color palette
# =====================================================

COLORS = {
    "bull": "#2ca02c",
    "bear": "#d62728",
    "sma_10": "#e377c2",
    "sma_30": "#17becf",
    "ema_10": "#415ada",
    "ema_30": "#ff7f0e",
    "volume": "#1f77b4",
    "rsi": "#17becf",
    "macd": "#7029b3",
    "signal": "#dfd119",
    "macd_hist_pos": "#2ca02c",
    "macd_hist_neg": "#d62728",
}

PREDICTION_DISPLAY = {
    "BUY":  "🟢 BUY",
    "SELL": "🔴 SELL",
    "HOLD": "⚪ HOLD",
}

# =====================================================
# Utils
# =====================================================

def add_vertical_panel_label(fig, row: int, text: str):
    axis_name = "yaxis" if row == 1 else f"yaxis{row}"
    y0, y1 = fig.layout[axis_name].domain
    y_center = (y0 + y1) / 2

    fig.add_annotation(
        text=text,
        x=-0.09,
        y=y_center,
        xref="paper",
        yref="paper",
        textangle=-90,
        showarrow=False,
        align="center",
        font=dict(size=15, family="Arial Black"),
    )

# =====================================================
# Config
# =====================================================

config = load_config()

SYMBOLS = config["symbols"]
INTERVALS = config["display"]["candle_intervals"]
WINDOW_SIZE = config["ml"]["window_size"]

API_URL = os.getenv("API_URL")
API_KEY = os.getenv("API_KEY")

if not API_URL or not API_KEY:
    st.error("API_URL or API_KEY not set")
    st.stop()

HEADERS = {"X-API-Key": API_KEY}

# =====================================================
# Page setup
# =====================================================

st.set_page_config(page_title="OPA Dashboard", layout="wide")
st.markdown(
    """
    <style>
        .block-container {
            padding-top: 1rem;
            padding-bottom: 2rem;
        }
        h1 {
            margin-bottom: 0.5rem;
        }
    </style>
    """,
    unsafe_allow_html=True
)
st_autorefresh(interval=60_000, key="auto_refresh")

st.title("📈 OPA Dashboard")
# st.caption("All timestamps are displayed in UTC")

# =====================================================
# Session state initialization (ALL OFF BY DEFAULT)
# =====================================================

for key in ["show_sma", "show_ema", "show_volume", "show_rsi", "show_macd"]:
    if key not in st.session_state:
        st.session_state[key] = False

# =====================================================
# Sidebar
# =====================================================

st.sidebar.header("Market")

symbol = st.sidebar.selectbox("Symbol", SYMBOLS)
interval = st.sidebar.selectbox("Interval", INTERVALS)

limit = st.sidebar.slider("Number of candles", 50, 300, 50, 50)
api_limit = limit + WINDOW_SIZE

st.sidebar.divider()
st.sidebar.subheader("Indicators")

show_sma = st.sidebar.checkbox(
    "SMA 10 / 30",
    key="show_sma",
    help=
"""
SMA (Simple Moving Average) – Moyenne mobile simple.

La moyenne mobile simple correspond à la moyenne des prix de clôture
sur une fenêtre donnée. Une SMA10 intègre les 10 dernières bougies,
tandis qu’une SMA30 intègre les 30 dernières.

L’utilisation de deux périodes permet de comparer une tendance courte
à une tendance plus longue. Les croisements entre la SMA courte et la
SMA longue sont souvent utilisés pour identifier des changements de
tendance.

La pertinence de ces croisements est renforcée lorsqu’ils sont
accompagnés d’un volume élevé.
"""
)

show_ema = st.sidebar.checkbox(
    "EMA 10 / 30",
    key="show_ema",
    help="""
EMA (Exponential Moving Average) – Moyenne mobile exponentielle.

L’EMA fonctionne comme une moyenne mobile classique, mais elle donne
plus de poids aux prix récents, ce qui la rend plus réactive aux
variations du marché.

Les EMA 10 et 30 permettent de comparer une dynamique rapide à une
dynamique plus lente. Les croisements entre ces deux courbes peuvent
signaler un changement de tendance plus tôt qu’avec une SMA.

Un croisement EMA accompagné d’une augmentation du volume est
généralement considéré comme plus fiable.
"""
)

show_volume = st.sidebar.checkbox(
    "Volume",
    key="show_volume",
    help=
"""
Volume – Quantité échangée pendant la durée de la bougie.

Le volume représente la quantité de l’actif échangée sur la période
considérée. Sur les marchés crypto, il est exprimé dans l’actif de base
(par exemple en BTC pour BTCUSDT).

Le volume permet d’évaluer la participation du marché. Une hausse des
prix accompagnée d’un volume élevé indique un mouvement soutenu, tandis
qu’un mouvement sans volume peut être moins fiable.

Le volume est souvent utilisé pour confirmer les signaux issus d’autres
indicateurs comme le RSI, le MACD ou les moyennes mobiles.
"""
)

show_macd = st.sidebar.checkbox(
    "MACD",
    key="show_macd",
    help=
"""
MACD (Moving Average Convergence Divergence) – Indicateur de tendance et de momentum.

Le MACD est calculé comme la différence entre deux moyennes mobiles
exponentielles (généralement EMA12 et EMA26). Il permet de mesurer
l’accélération ou le ralentissement du mouvement des prix.

La ligne de signal correspond à une moyenne mobile exponentielle
(généralement sur 9 périodes) appliquée au MACD. Elle sert à lisser
les variations du MACD et à faciliter l’interprétation des signaux.

Lorsque le MACD croise au-dessus de sa ligne de signal, cela peut
indiquer une accélération haussière. À l’inverse, un croisement
en dessous peut signaler une accélération baissière. Ces signaux
sont plus fiables lorsqu’ils sont confirmés par le volume.
"""
)

show_rsi = st.sidebar.checkbox(
    "RSI (14)",
    key="show_rsi",
    help=
"""
RSI (Relative Strength Index) – Indicateur de momentum.

Le RSI mesure la vitesse et la force des variations de prix sur une
période donnée, ici 14 bougies. Il oscille entre 0 et 100.

Un RSI supérieur à 70 est souvent interprété comme une zone de surachat,
tandis qu’un RSI inférieur à 30 peut indiquer une zone de survente.

L’analyse du RSI est plus pertinente lorsqu’elle est combinée au volume :
un RSI élevé avec un volume important suggère un mouvement soutenu,
alors qu’un RSI élevé sans volume peut signaler un essoufflement.
"""
)

refresh = st.sidebar.button("🔄 Refresh")

# =====================================================
# API
# =====================================================

@st.cache_data(ttl=60)
def fetch_market_data(symbol, interval, limit):
    response = requests.get(
        f"{API_URL}/market-data",
        params={"symbol": symbol, "interval": interval, "limit": limit},
        headers=HEADERS,
        timeout=10,
    )
    response.raise_for_status()
    return response.json()


@st.cache_data(ttl=30)
def fetch_prediction(symbol, interval):
    response = requests.post(
        f"{API_URL}/predict",
        json={"symbol": symbol, "interval": interval},
        headers=HEADERS,
        timeout=10,
    )
    response.raise_for_status()
    return response.json()

# =====================================================
# Main
# =====================================================

try:
    if refresh:
        fetch_market_data.clear()
        fetch_prediction.clear()

    data = fetch_market_data(symbol, interval, api_limit)
    df = pd.DataFrame(data["data"])

    df["open_time"] = pd.to_datetime(df["open_time"], utc=True)
    df["close_time"] = pd.to_datetime(df["close_time"], utc=True)
    df = df.sort_values("open_time")

    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = df[col].astype(float)

    df["macd"] = df["macd"].astype(float)
    df["macd_signal"] = df["macd_signal"].astype(float)
    df["macd_hist"] = df["macd"] - df["macd_signal"]

    df = df.tail(limit)

    # ===== Prediction =====
    prediction_data = fetch_prediction(symbol, interval)
    prediction = prediction_data["prediction"]
    confidence = prediction_data["confidence"]

    last_close_price = df["close"].iloc[-1]
    last_close_time = df["close_time"].iloc[-1]
    formatted_time = last_close_time.strftime("%Y-%m-%d %H:%M:%S UTC")

    # ===== Metrics row (1 colonne de plus, c'est tout) =====
    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Symbol", symbol)
    col2.metric("Interval", interval)
    col3.metric(
        "Last candle close",
        f"${last_close_price:,.2f}"
    )
    col3.caption(f"{formatted_time}")
    col4.metric(
        label="Prediction (+30 min)",
        value=PREDICTION_DISPLAY.get(prediction, prediction),
        help="Prediction for the next 30 minutes"
    )
    col4.caption(f"Confidence: {confidence * 100:.2f} %")

    # =================================================
    # Dynamic subplot layout
    # =================================================

    rows = 1 + show_volume + show_rsi + show_macd

    fig = make_subplots(
        rows=rows,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.06,
        row_heights=[0.5] + [0.17] * (rows - 1),
    )

    current_row = 1
    row_map = {}

    # =================================================
    # PRICE
    # =================================================

    fig.add_trace(
        go.Candlestick(
            x=df["open_time"],
            open=df["open"],
            high=df["high"],
            low=df["low"],
            close=df["close"],
            increasing_line_color=COLORS["bull"],
            decreasing_line_color=COLORS["bear"],
            increasing_fillcolor=COLORS["bull"],
            decreasing_fillcolor=COLORS["bear"],
            showlegend=False,
        ),
        row=current_row,
        col=1,
    )

    if show_sma:
        fig.add_trace(go.Scatter(x=df["open_time"], y=df["sma_10"], name="SMA 10", line=dict(color=COLORS["sma_10"])), row=current_row, col=1)
        fig.add_trace(go.Scatter(x=df["open_time"], y=df["sma_30"], name="SMA 30", line=dict(color=COLORS["sma_30"])), row=current_row, col=1)

    if show_ema:
        fig.add_trace(go.Scatter(x=df["open_time"], y=df["ema_10"], name="EMA 10", line=dict(color=COLORS["ema_10"])), row=current_row, col=1)
        fig.add_trace(go.Scatter(x=df["open_time"], y=df["ema_30"], name="EMA 30", line=dict(color=COLORS["ema_30"])), row=current_row, col=1)

    row_map["PRICE"] = current_row

    # =================================================
    # MACD
    # =================================================

    if show_macd:
        current_row += 1
        fig.add_trace(
            go.Bar(
                x=df["open_time"],
                y=df["macd_hist"],
                name="Histogram",
                marker_color=[
                    COLORS["macd_hist_pos"] if val >= 0
                    else COLORS["macd_hist_neg"]
                    for val in df["macd_hist"]
                ],
                showlegend=False,
            ),
            row=current_row,
            col=1,
        )

        fig.add_trace(
            go.Scatter(
                x=df["open_time"], 
                y=df["macd"], 
                name="MACD", 
                line=dict(color=COLORS["macd"])
            ), 
            row=current_row, 
            col=1
        )

        fig.add_trace(
            go.Scatter(
                x=df["open_time"], 
                y=df["macd_signal"], 
                name="Signal", 
                line=dict(color=COLORS["signal"])
            ), 
            row=current_row, 
            col=1
        )
        
        fig.add_hline(y=0, row=current_row, col=1, line_dash="dot")
        row_map["MACD"] = current_row

    # =================================================
    # VOLUME
    # =================================================

    if show_volume:
        current_row += 1
        fig.add_trace(go.Bar(x=df["open_time"], y=df["volume"], name="Volume", marker_color=COLORS["volume"], showlegend=False), row=current_row, col=1)
        row_map["VOLUME"] = current_row

    # =================================================
    # RSI
    # =================================================

    if show_rsi:
        current_row += 1
        fig.add_trace(go.Scatter(x=df["open_time"], y=df["rsi_14"], name="RSI", line=dict(color=COLORS["rsi"]), showlegend=False), row=current_row, col=1)
        fig.add_hline(y=70, row=current_row, col=1, line_dash="dash", line_color="#9CA3AF")
        fig.add_hline(y=30, row=current_row, col=1, line_dash="dash", line_color="#9CA3AF")
        fig.update_yaxes(range=[0, 100], row=current_row, col=1)
        row_map["RSI"] = current_row

    for label, row in row_map.items():
        add_vertical_panel_label(fig, row=row, text=label)

    fig.update_layout(
        height=320 + rows * 220,
        margin=dict(l=100, r=20, t=30, b=30),
        legend=dict(orientation="h", yanchor="top", y=1.02, xanchor="right", x=1),
        xaxis_rangeslider_visible=False,
    )

    last_xaxis = f"xaxis{rows}" if rows > 1 else "xaxis"

    fig.update_layout(**{
        f"{last_xaxis}_title": "Time (UTC)"
    })

    fig.update_xaxes(
        hoverformat="%Y-%m-%d %H:%M UTC"
    )

    st.plotly_chart(fig, width="stretch")

except Exception as e:
    st.error("Failed to load market data")
    st.exception(e)
