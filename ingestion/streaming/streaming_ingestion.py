import asyncio
import json
import os
from datetime import datetime, timezone
import websockets
from motor.motor_asyncio import AsyncIOMotorClient
from common.utils.config import load_config


# =========================================================
# ENV
# =========================================================

MONGODB_URI = os.getenv("MONGODB_URI")
MONGODB_DB = os.getenv("MONGODB_DB")
MONGODB_COLLECTION = os.getenv("MONGODB_COLLECTION")

# =========================================================
# Load config.yaml
# =========================================================

config = load_config()

SYMBOLS = [s.lower() for s in config["symbols"]]
INTERVALS = config["intervals"]
WS_BASE_URL = config["binance"]["base_url_websocket"]

# =========================================================
# MongoDB (async)
# =========================================================

mongo_client = AsyncIOMotorClient(MONGODB_URI)
db = mongo_client[MONGODB_DB]
collection = db[MONGODB_COLLECTION]

# =========================================================
# WebSocket URL builder
# =========================================================

def build_ws_url() -> str:
    streams = []
    for symbol in SYMBOLS:
        for interval in INTERVALS:
            streams.append(f"{symbol}@kline_{interval}")

    stream_path = "/".join(streams)
    return f"{WS_BASE_URL}?streams={stream_path}"

# =========================================================
# Streaming ingestion logic
# =========================================================

RECONNECT_DELAY = 5  # secondes

async def stream_market_data():
    while True:
        try:
            ws_url = build_ws_url()
            print(f"[WS CONNECT] {ws_url}")

            async with websockets.connect(
                ws_url,
                ping_interval=20,
                ping_timeout=20
            ) as ws:
                print("[WS CONNECTED]")

                while True:
                    message = await ws.recv()
                    payload = json.loads(message)

                    data = payload["data"]
                    kline = data["k"]

                    # On stocke UNIQUEMENT les bougies fermées
                    if not kline["x"]:
                        continue

                    document = {
                        "symbol": data["s"],
                        "interval": kline["i"],
                        "open_time": datetime.fromtimestamp(kline["t"] / 1000, tz=timezone.utc),
                        "close_time": datetime.fromtimestamp(kline["T"] / 1000, tz=timezone.utc),
                        "open": float(kline["o"]),
                        "high": float(kline["h"]),
                        "low": float(kline["l"]),
                        "close": float(kline["c"]),
                        "volume": float(kline["v"]),
                        "quote_volume": float(kline["q"]),
                        "number_of_trades": kline["n"],
                        "event_time": datetime.fromtimestamp(data["E"] / 1000, tz=timezone.utc),
                        "source": "websocket"
                    }

                    await collection.update_one(
                        {
                            "symbol": document["symbol"],
                            "interval": document["interval"],
                            "open_time": document["open_time"],
                        },
                        {"$set": document},
                        upsert=True
                    )

                    print(
                        f"[INSERTED] {document['symbol']} | "
                        f"{document['interval']} | "
                        f"{document['close_time']}"
                    )

        except (websockets.exceptions.ConnectionClosedError,
                ConnectionResetError,
                OSError) as e:

            print(f"[WS ERROR] {e}")
            print(f"[RECONNECT] in {RECONNECT_DELAY}s...")
            await asyncio.sleep(RECONNECT_DELAY)

# =========================================================
# Entry point
# =========================================================

if __name__ == "__main__":
    try:
        asyncio.run(stream_market_data())
    except KeyboardInterrupt:
        print("\n[STOP] Streaming ingestion stopped by user")
