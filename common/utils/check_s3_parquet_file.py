import pandas as pd

# Chemin vers le fichier parquet local téléchargé depuis S3
PARQUET_PATH = "C:\\Users\\Dam\\Documents\\IT\\02_Formation\\Datascientest\\00_Projet\\tests\\part-00000-68c73ea7-e002-4121-8ad3-4617a1c17b13-c000.snappy.parquet"

# Lecture du fichier
df = pd.read_parquet(PARQUET_PATH)

# Infos générales
print("=== INFO ===")
print(df.info())

# Aperçu des premières lignes
print("\n=== HEAD ===")
print(df.head())

# Aperçu des dernières lignes
print("\n=== TAIL ===")
print(df.tail())

# Vérification des dates
print("\n=== DATE RANGE ===")
print("Min open_time:", df["open_time"].min())
print("Max open_time:", df["open_time"].max())

# Vérification du nombre de bougies
print("\n=== NB ROWS ===")
print(len(df))