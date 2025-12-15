import websocket
import json

def on_message(ws, message):
    data = json.loads(message)
    kline = data.get("k", {})

    print("\n--- Nouveau message reçu ---")
    print(json.dumps(data, indent=2))

    # Si la bougie est fermée : on ferme la connexion
    if kline.get("x"):  # True = bougie fermée
        print("\nBougie fermée → fermeture de la connexion WebSocket.")
        ws.close()

def on_error(ws, error):
    print("Erreur :", error)

def on_close(ws, close_status_code, close_msg):
    print("Connexion WebSocket fermée.")

def on_open(ws):
    print("Connexion WebSocket ouverte.")

if __name__ == "__main__":
    # Bougies BTCUSDT 1 minute
    socket_url = "wss://stream.binance.com:9443/ws/btcusdt@kline_1m"

    print("Connexion au WebSocket Binance…")

    ws = websocket.WebSocketApp(
        socket_url,
        on_open=on_open,
        on_message=on_message,
        on_error=on_error,
        on_close=on_close
    )

    ws.run_forever()