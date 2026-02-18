# nov25_bde_opa
## Objectifs

- Développer un pipeline d'entraînement de modèle pour la prédiction de prises de position sur cryptomonnaies (`BUY / HOLD / SELL`)
- Construire un dashboard temps réel de visualisation des cours, indicateurs techniques et prédictions

---
## Sommaire

1. [Structure du repository](#1-structure-du-repository)
2. [Architecture détaillée](#2-architecture-détaillée)
   - 2.1 [Architecture globale](#21-architecture-globale)
   - 2.2 [Pipeline d'entraînement du modèle](#22-pipeline-dentraînement-du-modèle)
   - 2.3 [Pipeline de visualisation des cours et des prédictions](#23-pipeline-de-visualisation-des-cours-et-des-prédictions)
   - 2.4 [Monitoring](#24-monitoring)
3. [Démarrage de l'application](#3-démarrage-de-lapplication)

# 1. Structure du repository

```bash
NOV25_BDE_OPA/
│
├── .github/workflows/              # CI
│
├── airflow/                        # Orchestration des pipelines batch
│   └── dags/
│
├── api/                            # API FastAPI (inférence et market data)
│
├── common/                         # Code partagé entre les différents services
│   ├── config/                     # Fichiers de configuration
│   └── utils/                      # Fonctions utilitaires communes
│
├── docs/                           # Doc
│
├── ingestion/                      # Ingestion des données
│   ├── historical/                 # Ingestion batch (Bronze)
│   └── streaming/                  # Ingestion temps réel
│
├── ml/                             # Choix et entraînement du modèle
│   ├── model_training_comparison/  # Notebook de choix du modèle
│   └── training/                   # Entraînement du modèle
│
├── mlflow/                         # Service MLflow
│
├── prometheus/                     # Configuration monitoring
│
├── spark/                          # Jobs Spark (Silver & Gold)
│
├── streamlit/                      # Dashboard de visualisation
│
├── docker-compose.yml              # Définition des services
├── .env.template                   # Variables d’environnement
└── README.md
```


---

# 2. Architecture détaillée

## 2.1 Architecture globale

![Architecture globale du projet](docs/images/archi_globale.png)

L’architecture est composée de **deux pipelines distincts** ainsi qu’une stack de monitoring :

1. Un **pipeline d'entraînement (batch)** orchestré par Airflow  
2. Un **pipeline de visualisation / inférence temps réel**  
3. Une **stack de monitoring** transverse à l’ensemble de l’infrastructure  

---

# 2.2 Pipeline d'entraînement du modèle

Ce pipeline (batch) est entièrement **orchestré par Airflow**.

Il reconstruit le modèle à partir des données historiques en exécutant séquentiellement :

1. Historical Ingestion (Bronze)
2. Spark Silver Build (Features)
3. Spark Gold Build (Target)
4. Model Training

---

## Orchestration

DAG :

```bash
airflow/
└── dags/
    └── pipeline_model_training.py
```

Airflow déclenche séquentiellement les conteneurs suivants :

- `opa-historical-ingestion` (bronze)
- `opa-spark-jobs` (silver)
- `opa-spark-jobs` (gold)
- `opa-ml-training`

![DAG Airflow du pipeline d'entraînement du modèle](docs/images/pipeline_training_model.png)

Chaque tâche correspond à l’exécution d’un conteneur via un `DockerOperator`.

UI accessible via :

```
http://localhost:8080
```

---

## Étapes détaillées

### 1. Historical Ingestion — Bronze Layer

**Rôle :**

- Récupération des données historiques via l’API Binance
- Stockage des données brutes sur S3 (Bronze layer)

**Structure :**

```bash
ingestion/
└── historical/
    ├── Dockerfile
    ├── requirements.txt
    └── historical_ingestion.py
```

- Conteneur : `opa-historical-ingestion`
- Script exécuté : `ingestion/historical/historical_ingestion.py`

---

### 2. Spark Silver Build — Feature Engineering

**Rôle :**

- Lecture des données Bronze
- Calcul des indicateurs techniques
- Ajout des features
- Écriture en Silver (données + features)

**Structure :**

```bash
spark/
├── Dockerfile
├── requirements.txt
└── silver/
    └── silver_build.py
```

- Conteneur : `opa-spark-jobs`
- Script exécuté : `spark/silver/silver_build.py`

---

### 3. Spark Gold Build — Target Construction

**Rôle :**

- Lecture des données Silver
- Construction de la cible (`BUY / HOLD / SELL`)
- Écriture en Gold (données + features + target)

**Structure :**

```bash
spark/
└── gold/
    └── gold_build.py
```

- Conteneur : `opa-spark-jobs`
- Script exécuté : `spark/gold/gold_build.py`

---

### 4. Model Training

**Rôle :**

- Chargement du dataset Gold
- Entraînement du modèle de classification
- Logging des métriques dans MLflow
- Stockage des artefacts sur S3

**Structure :**

```bash
ml/
└── training/
    ├── Dockerfile
    ├── requirements.txt
    └── train_model.py
```

- Conteneur : `opa-ml-training`
- Script exécuté : `ml/training/train_model.py`


---

### 5. mlflow

**Rôle :**

- Gère le cycle de vie des modèles
- Logging des paramètres, hyperparamètres et métriques dans MLflow
- Stockage des artefacts sur S3

**Structure :**

```bash
├── mlflow/
│   ├── Dockerfile
│   └── requirements.txt
```

- Conteneur : `opa-mlflow`

Accessible via :

```
http://localhost:5000/
```

---


## 2.3 Pipeline de visualisation des cours et des prédictions

Ce pipeline est dédié à l’exploitation du modèle en temps réel.
Il est lancé via `docker-compose` et fonctionne en continu.

Il permet :

1. L’ingestion temps réel des données marché
2. L’inférence via l’API
3. La visualisation des cours, indicateurs et signaux BUY / HOLD / SELL

---

### Architecture du pipeline

Flux simplifié :

WebSocket → Streaming Ingestion → MongoDB Atlas → API FastAPI → Streamlit

---

### Étapes détaillées

### 1. Streaming Ingestion

**Rôle :**

- Connexion WebSocket aux flux Binance
- Récupération des données marché en temps réel dans MongoDB Atlas
- Mise à disposition des données pour l’API

**Structure :**

```bash
ingestion/
└── streaming/
    ├── Dockerfile
    ├── requirements.txt
    └── streaming_ingestion.py
```

- Conteneur : `streaming-ingestion`
- Script exécuté : `ingestion/streaming/streaming_ingestion.py`

Ce service tourne en continu.

---

### 2. API d’inférence — FastAPI

**Rôle :**

- Chargement du modèle entraîné
- Exposition d’un endpoint REST
- Génération des prédictions BUY / HOLD / SELL
- Communication avec le dashboard

**Structure :**

```bash
api/
├── Dockerfile
├── requirements.txt
└── src/
    ├── main.py
    └── inference.py
```

- Conteneur : `api`
- Point d’entrée : `api/src/main.py`

L’API est accessible via :

```
http://localhost:8000/docs
```

---

### 3. Dashboard — Streamlit

**Rôle :**

- Affichage des cours en temps réel
- Visualisation des indicateurs techniques
- Affichage des signaux BUY / HOLD / SELL
- Interaction avec l’API d’inférence

**Structure :**

```bash
streamlit/
├── Dockerfile
├── requirements.txt
└── src/
    └── app.py
```

- Conteneur : `streamlit`
- Script exécuté : `streamlit/src/app.py`

Accessible via :

```
http://localhost:8501
```

---

## Services lancés via Docker Compose

Les services suivants sont définis dans `docker-compose.yml` :

- `api`
- `streamlit`
- `streaming-ingestion`
- `mlflow`
- `airflow`
- `prometheus`
- `grafana`
- `cadvisor`

Démarrage :

```bash
docker compose up
```

# 2.4 Monitoring

La stack de monitoring permet d’assurer l’observabilité complète de l’infrastructure :

- Supervision des conteneurs Docker avec cAdvisor
- Collecte des métriques applicatives et des conteneurs avec Prometheus
- Visualisation centralisée avec Grafana

Elle repose sur :

1. cAdvisor
2. Prometheus
3. Grafana

---

## Architecture du monitoring

Flux simplifié :

cAdvisor → Prometheus → Grafana

---

### 1. cAdvisor — Collecte des métriques Docker

**Rôle :**

- Collecte des métriques système des conteneurs Docker
- CPU, mémoire, réseau, I/O
- Exposition des métriques au format Prometheus

**Service :**
```
cadvisor
```

**Conteneur :**
```
opa-cadvisor
```

**Image :**
```
gcr.io/cadvisor/cadvisor:latest
```

**Port exposé :**
```
http://localhost:8081
```

**Volumes montés :**

```bash
/:/rootfs:ro
/var/run:/var/run:ro
/sys:/sys:ro
/var/lib/docker/:/var/lib/docker:ro
```

cAdvisor expose les métriques qui seront scrappées par Prometheus.

---

### 2. Prometheus — Collecte et stockage des métriques

**Rôle :**

- Scraping des métriques exposées par :
  - cAdvisor
  - API
  - autres services configurés
- Stockage des séries temporelles
- Fourniture des données à Grafana

**Service :**
```
prometheus
```

**Conteneur :**
```
opa-prometheus
```

**Image :**
```
prom/prometheus:latest
```

**Configuration :**

```bash
prometheus/
└── prometheus.yml
```

**Volume persistant :**
```
prometheus_data
```

**Port exposé :**
```
http://localhost:9090
```

Prometheus dépend de :

- `cadvisor`
- `api`

---

### 3. Grafana — Visualisation des métriques

**Rôle :**

- Connexion à Prometheus comme source de données
- Création de dashboards
- Visualisation des métriques système et applicatives

**Service :**
```
grafana
```

**Conteneur :**
```
opa-grafana
```

**Image :**
```
grafana/grafana:latest
```

**Volume persistant :**
```
grafana_data
```

**Port exposé :**
```
http://localhost:3000
```

Grafana dépend de :

- `prometheus`

---

### Résumé de la stack

Docker containers  
→ cAdvisor (collecte métriques système)  
→ Prometheus (stockage & scraping)  
→ Grafana (visualisation dashboards)  

Cette stack permet de superviser :

- Les performances des conteneurs
- La consommation CPU / mémoire
- La stabilité des services
- L’état général de l’infrastructure

---

### Services liés au monitoring dans docker-compose.yml

```yaml
prometheus:
grafana:
cadvisor:
```

Démarrage :

```bash
docker compose up
```



# 3. Démarrage de l'application

## 1. Configuration des variables d’environnement

Copier le fichier `.env.template` :

```bash
cp .env.template .env
```

Compléter ensuite les variables nécessaires dans le fichier `.env`.

---

## 2. Prérequis AWS (S3)

Le projet nécessite :

- Un bucket S3 existant
- Une `AWS_ACCESS_KEY_ID`
- Une `AWS_SECRET_ACCESS_KEY`
- La région AWS correspondante

Dans le fichier `.env`, renseigner :

- Le nom du bucket S3
- Les identifiants AWS

Le bucket S3 est utilisé pour :

- Stockage Bronze / Silver / Gold
- Artefacts MLflow
- Modèles entraînés

---

## 3. Prérequis MongoDB Atlas

Le pipeline de visualisation utilise MongoDB Atlas.

Étapes :

1. Créer un cluster MongoDB Atlas
2. Créer une base de données et renseigner là dans le .env
3. Renseigner l’URI dans le fichier `.env`
4. Créer la collection suivante :

```
klines
```

Cette collection stocke les bougies temps réel (candlesticks).

Dans le fichier `.env`, renseigner :

- `MONGODB_URI`
- `MONGODB_DB`

---

## 4. Build des images Docker

### Build principal (services docker-compose)

```bash
docker compose build
```

---

### Build des images batch (utilisées par Airflow)

```bash
docker build -t opa-historical-ingestion:latest -f ingestion/historical/Dockerfile .
docker build -t opa-spark-jobs:latest -f spark/Dockerfile .
docker build -t opa-ml-training:latest -f ml/training/Dockerfile .
```

Ces images sont exécutées par Airflow via des `DockerOperator`.

---

## 5. Lancement global de l’infrastructure

```bash
docker compose up
```

Cela démarre :

- Airflow (webserver + scheduler)
- Streaming ingestion
- API
- Streamlit
- MLflow
- Prometheus
- Grafana
- cAdvisor

Airflow orchestre ensuite automatiquement le pipeline d’entraînement.

---

## Initialisation d’Airflow (création d’un utilisateur)

Après le premier démarrage, il est nécessaire de créer un utilisateur Airflow.

Exécuter la commande suivante :

```bash
docker exec -it opa-airflow-webserver airflow users create \
  --username admin \
  --firstname Admin \
  --lastname User \
  --role Admin \
  --email admin@opa.local \
  --password admin
```

L’interface Airflow est ensuite accessible via :

```
http://localhost:8080
```

Identifiants :

- Username : `admin`
- Password : `admin`

---

### Accès à Grafana

Interface disponible via :

```
http://localhost:3000
```

Identifiants par défaut :

- Username : `admin`
- Password : `admin`

Lors de la première connexion, Grafana demandera de modifier le mot de passe.

```
http://prometheus:9090
```

## 6. Exécution manuelle des batchs (hors Airflow)

Les batchs sont normalement déclenchés par Airflow.

Il est cependant possible de les exécuter manuellement :

---

### Historical Ingestion

```bash
docker run --rm --env-file .env opa-historical-ingestion:latest
```

---

### Spark Silver

```bash
docker run --rm --env-file .env opa-spark-jobs:latest spark/silver/silver_build.py
```

---

### Spark Gold

```bash
docker run --rm --env-file .env opa-spark-jobs:latest spark/gold/gold_build.py
```

---

### Model Training

```bash
docker run --rm --env-file .env \
  -e GIT_PYTHON_REFRESH=quiet \
  --network opa-network \
  opa-ml-training:latest
```

---

# Interfaces accessibles

| Service     | URL                         |
|-------------|----------------------------|
| Airflow     | http://localhost:8080      |
| MLflow      | http://localhost:5000      |
| API         | http://localhost:8000/docs |
| Streamlit   | http://localhost:8501      |
| Prometheus  | http://localhost:9090      |
| Grafana     | http://localhost:3000      |
| cAdvisor    | http://localhost:8081      |
