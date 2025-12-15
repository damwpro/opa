import requests
import json


with open("config.json") as config_json:
    json.load(config_json)
    
def get_kline(symbol="BTCUSDT", interval="1m", limit=10):
    url = "https://api.binance.com/api/v3/klines"
    params = {
        "symbol": symbol,
        "interval": interval,
        "limit": limit
    }

    print("Appel de l'API Binance K-Lines…")

    response = requests.get(url, params=params)

    if response.status_code != 200:
        print("Erreur API :", response.status_code, response.text)
        return

    data = response.json()

    # Affichage formaté des données
    print("\n--- K-Lines reçues ---\n")
    print(json.dumps(data, indent=2))

    return data

def get_klines(config_path="config.json"):
    with open(config_path, "r", encoding="utf-8") as config_json:
        config = json.load(config_json)
    data={}
    for symbole in config:
        symbol_name = symbole["symbol"]
        result = get_kline(
        symbol=symbole["symbol"],
        interval=symbole["interval"],
        limit=symbole["limit"]
    )
        data[symbol_name] = result
    print("\n ----------------------------------------------------- \n")
    print(data)
    return data
if __name__ == "__main__":
    # Récupère les 10 dernières bougies BTC en 1 minute
    get_klines()
