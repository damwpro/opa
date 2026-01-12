# Voici un script basique qui demande les klines pour BTC/USDT :
# Dans ce script, on appelle l’API Binance GET /api/v3/klines pour récupérer les bougies (historical klines).
import os
import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("BINANCE_API_KEY")
API_SECRET = os.getenv("BINANCE_API_SECRET")

symbol = "BTCUSDT"
interval = "1m"
limit = 5

url = f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval={interval}&limit={limit}"

# Pas besoin d'auth si on ne fait que des données publiques
response = requests.get(url)

if response.status_code == 200:
    data = response.json()
    print(f"Successfully retrieved {len(data)} klines for {symbol}")
    for entry in data:
        print(entry)
else:
    print("Error:", response.status_code, response.text)
