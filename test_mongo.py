import pymongo
import os

uri = "mongodb+srv://admin:xXRQ9PC6Nf4otUFs@cluster-projet-crypto.fplmtgj.mongodb.net/?appName=Cluster-projet-crypto&retryWrites=true&w=majority"

try:
    client = pymongo.MongoClient(uri)
    # La commande 'ping' force la connexion
    client.admin.command('ping')
    print("✅ Connexion à MongoDB Atlas réussie !")
except Exception as e:
    print(f"❌ Erreur de connexion : {e}")