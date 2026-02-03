#!/usr/bin/env python
# coding: utf-8

# In[25]:


import os
import boto3
import pandas as pd
import numpy as np
import mlflow
from io import BytesIO
from dotenv import load_dotenv
import ta
import matplotlib.pyplot as plt
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix
)

from sklearn.tree import DecisionTreeClassifier, plot_tree
from sklearn.ensemble import RandomForestClassifier


# In[26]:


# CONFIG AWS

load_dotenv()

AWS_ACCESS_KEY = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
AWS_REGION = os.getenv("AWS_REGION")
BUCKET_NAME = os.getenv("S3_BUCKET_NAME")

PREFIX = "bronze/symbol=BTCUSDT/interval=5m"

s3 = boto3.client(
    "s3",
    aws_access_key_id=AWS_ACCESS_KEY,
    aws_secret_access_key=AWS_SECRET_KEY,
    region_name=AWS_REGION
)


# In[27]:


# CHARGEMENT DES DONNÉES DEPUIS S3 (FICHIERS 5 min)

def load_all_parquet_from_s3(bucket, prefix):
    paginator = s3.get_paginator("list_objects_v2")
    pages = paginator.paginate(Bucket=bucket, Prefix=prefix)

    dfs = []
    found_files = 0

    for page in pages:
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key.endswith(".parquet"):
                found_files += 1
                print("Loading:", key)
                response = s3.get_object(Bucket=bucket, Key=key)
                df = pd.read_parquet(BytesIO(response["Body"].read()))
                dfs.append(df)

    if not dfs:
        raise ValueError("Aucun fichier parquet trouvé sur S3")

    print(f"{found_files} fichiers parquet chargés")
    return pd.concat(dfs, ignore_index=True)

df_raw = load_all_parquet_from_s3(BUCKET_NAME, PREFIX)
print(df_raw.shape)
df_raw.head()


# In[28]:


# NETTOYAGE ET FORMATAGE

df = df_raw.copy()

df.columns = [
    "open_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "close_time",
    "quote_volume",
    "n_trades",
    "taker_buy_base_vol",
    "taker_buy_quote_vol",
    "ignore"
]

# Conversion des types
price_cols = ["open", "high", "low", "close", "volume"]
df[price_cols] = df[price_cols].astype(float)

# Conversion timestamp
df["timestamp"] = pd.to_datetime(df["close_time"], unit="ms")

df = df.sort_values("timestamp").reset_index(drop=True)

# Sélection des colonnes utiles
df = df[
    [
        "timestamp",
        "open",
        "high",
        "low",
        "close",
        "volume"
    ]
]

df.head()


# In[29]:


# FEATURES (TA)

# RSI
df["rsi_14"] = ta.momentum.RSIIndicator(close=df["close"], window=14).rsi()

# SMA
df["sma_10"] = ta.trend.SMAIndicator(close=df["close"], window=10).sma_indicator()
df["sma_30"] = ta.trend.SMAIndicator(close=df["close"], window=30).sma_indicator()

# EMA
df["ema_10"] = ta.trend.EMAIndicator(close=df["close"], window=10).ema_indicator()
df["ema_30"] = ta.trend.EMAIndicator(close=df["close"], window=30).ema_indicator()

# MACD
macd = ta.trend.MACD(close=df["close"])
df["macd"] = macd.macd()
df["macd_signal"] = macd.macd_signal()


# In[30]:


# ANTI DATA LEAKAGE

feature_cols = [
    "rsi_14",
    "sma_10", "ema_10",
    "sma_30", "ema_30",
    "macd", "macd_signal"
]

df[feature_cols] = df[feature_cols].shift(1)


# In[31]:


# CREATION DE LA TARGET

HORIZON = 6  # 6 x 5 minutes = 30 minutes
BUY_THRESHOLD = 0.004    # +0.4 %
SELL_THRESHOLD = -0.004 # -0.4 %
df["future_close"] = df["close"].shift(-HORIZON)
df["future_return"] = (df["future_close"] - df["close"]) / df["close"]

df["target"] = "HOLD"
df.loc[df["future_return"] > BUY_THRESHOLD, "target"] = "BUY"
df.loc[df["future_return"] < SELL_THRESHOLD, "target"] = "SELL"


# In[32]:


# NETTOYAGE FINAL

df = df.dropna().reset_index(drop=True)
print(df.shape)
print(df["target"].value_counts())


# In[33]:


# DATASET ML FINAL

X = df[feature_cols]
y = df["target"]


# In[34]:


X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, shuffle=False
)


# In[98]:


# Entrainement du modele Decision Tree Classifier

class_weights = {
    "BUY": 4,
    "HOLD": 1,
    "SELL": 4
}

dt = DecisionTreeClassifier(
    max_depth=10,
    class_weight=class_weights,
    min_samples_leaf=200,
    random_state=42
)

dt.fit(X_train, y_train)

y_train_pred_dt = dt.predict(X_train)
y_test_pred_dt = dt.predict(X_test)

acc_dt_train = accuracy_score(y_train, y_train_pred_dt)
acc_dt_test = accuracy_score(y_test, y_test_pred_dt)

print("Decision Tree Classifier")
print("Accuracy train:", acc_dt_train)
print("Accuracy test :", acc_dt_test)


# In[99]:


# Graphe de l'arbre de décision

dt_viz = DecisionTreeClassifier(
    max_depth=3,
    class_weight="balanced",
    random_state=42
)

dt_viz.fit(X_train, y_train)

# Création du graphe
fig, ax = plt.subplots(figsize=(24, 14))

plot_tree(
    dt_viz,
    feature_names=feature_cols,      # tes features
    class_names=["BUY", "HOLD", "SELL"],
    filled=True,
    rounded=True,
    fontsize=10
)

plt.title("Decision Tree Classifier – Visualisation (max_depth=3)")
plt.show()


# In[100]:


print("Decision Tree – Matrice de confusion")
cm_dt = pd.DataFrame(
    confusion_matrix(
        y_test,
        y_test_pred_dt,
        labels=["BUY", "HOLD", "SELL"]
    ),
    index=["BUY", "HOLD", "SELL"],
    columns=["BUY", "HOLD", "SELL"]
)
display(cm_dt)

print("\nDecision Tree – Classification report")

print(
    classification_report(
        y_test,
        y_test_pred_dt,
        digits=3,
        zero_division=0
    )
)


# In[101]:


# Entrainement du modele Random Forest Classifier

rf = RandomForestClassifier(
    n_estimators=300,
    max_depth=12,
    random_state=42,
    n_jobs=-1
)

rf.fit(X_train, y_train)

y_train_pred_rf = rf.predict(X_train)
y_test_pred_rf = rf.predict(X_test)

acc_rf_train = accuracy_score(y_train, y_train_pred_rf)
acc_rf_test = accuracy_score(y_test, y_test_pred_rf)

print("Random Forest Classifier")
print("Accuracy train:", acc_rf_train)
print("Accuracy test :", acc_rf_test)


# In[102]:


print("Random Forest – Matrice de confusion")
cm_rf = pd.DataFrame(
    confusion_matrix(
        y_test,
        y_test_pred_rf,
        labels=["BUY", "HOLD", "SELL"]
    ),
    index=["BUY", "HOLD", "SELL"],
    columns=["BUY", "HOLD", "SELL"]
)
display(cm_rf)

print("\nRandom Forest – Classification report")
print(
    classification_report(
        y_test,
        y_test_pred_rf,
        digits=3,
        zero_division=0
    )
)


# In[103]:


# TABLEAU COMPARATIF FINAL

report_dt = classification_report(
    y_test,
    y_test_pred_dt,
    output_dict=True,
    zero_division=0
)

report_rf = classification_report(
    y_test,
    y_test_pred_rf,
    output_dict=True,
    zero_division=0
)

results_df = pd.DataFrame(
    {
        "Accuracy train": [
            acc_dt_train,
            acc_rf_train
        ],
        "Accuracy test": [
            report_dt["accuracy"],
            report_rf["accuracy"]
        ],
        "F1 BUY": [
            report_dt["BUY"]["f1-score"],
            report_rf["BUY"]["f1-score"]
        ],
        "F1 SELL": [
            report_dt["SELL"]["f1-score"],
            report_rf["SELL"]["f1-score"]
        ],
        "Macro F1": [
            report_dt["macro avg"]["f1-score"],
            report_rf["macro avg"]["f1-score"]
        ]
    },
    index=["Decision Tree", "Random Forest"]
)

results_df.round(3)


# In[104]:


# MLFLOW pour le Decision Tree Classifier

mlflow.set_experiment("OPA_trading_classification")

with mlflow.start_run(run_name="Decision_Tree_Classifier"):

    # -------- PARAMÈTRES --------
    mlflow.log_param("model_type", "DecisionTreeClassifier")
    mlflow.log_param("max_depth", dt.max_depth)
    mlflow.log_param("class_weight", dt.class_weight)
    mlflow.log_param("min_samples_leaf", dt.min_samples_leaf)
    mlflow.log_param("buy_threshold", BUY_THRESHOLD)
    mlflow.log_param("sell_threshold", SELL_THRESHOLD)
    mlflow.log_param("horizon", HORIZON)
    mlflow.log_param("timeframe", "5m")

    # -------- MÉTRIQUES --------
    mlflow.log_metric("accuracy_train", acc_dt_train)
    mlflow.log_metric("accuracy_test", report_dt["accuracy"])
    mlflow.log_metric("f1_buy", report_dt["BUY"]["f1-score"])
    mlflow.log_metric("f1_sell", report_dt["SELL"]["f1-score"])
    mlflow.log_metric("macro_f1", report_dt["macro avg"]["f1-score"])

    # -------- MODÈLE --------
    mlflow.sklearn.log_model(dt, name="model")

