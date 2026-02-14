# nov25_bde_opa
```bash
NOV25_BDE_OPA/  
│
├── .github/  
│   └── workflows/  
│       └── tests.yml  
│
├── airflow/  
│   └── dags/  
│       └── pipeline_model_training.py
│  
├── api/
│   ├── __init.py__
│   ├── Dockerfile  
│   ├── requirements.txt  
│   ├── src/  
│   │   ├── __init.py__.py  
│   │   ├── inference.py  
│   │   └── main.py  
│   └── tests/
│       └── test_market_data.psy  
│
├── common/   
│   ├── config/  
│   │   └── config.yaml  
│   └── utils/  
│       ├── backfill_parquet_to_mongo.py
│       ├── check_s3_parquet_file.py
│       ├── config.py
│       ├── features.py
│       └── horizon.py
│  
├── ingestion/  
│   ├── historical/
│   │   ├── Dockerfile
│   │   ├── requirements.txt
│   │   └── historical_ingestion.py
│   └── streaming/
│       ├── Dockerfile
│       ├── requirements.txt
│       └── streaming_ingestion.py
│
├── ml/
│   ├── model_training_comparison/
│   │   ├── classication_training_BTCUSD_5m_H30m_dtc_rfc.ipynb
│   │   └── classication_training_BTCUSD_5m_H30m_dtc_rfc.py
│   └── training/
│       ├── Dockerfile
│       ├── requirements.txt
│       └── train_model.py
│
├── mlflow/
│   ├── Dockerfile
│   └── requirements.txt
│
├── prometheus/
│   └── prometheus.yml
│
├── spark/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── silver/
│   │   └── silver_build.py
│   └── gold/
│       └── gold_build.py
│
├── streamlit/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── src/
│       └── app.py
│
├── README.md  
├── docker-compose.yml  
├── .dockerignore  
├── .gitignore  
└── .env.template
```

A lancer à la racine du repo:

pour builder l'api, mlflow et streaming ingestion en une commande:
```bash
docker compose build
```
pour démarrer l'api, mlflow et streaming ingestion en même temps (et builder si les images n'ont pas été créées):
```bash
docker compose up
```

- api (dans docker-compose.yaml):
```bash
docker compose build api
```

Il y a une dépendance entre le service api et mlflow, donc les 2 services démarreront si on lance:
```bash
docker compose up api
```

- historical_ingestion:
```bash
docker build -t opa-historical-ingestion:latest -f ingestion/historical/Dockerfile .
```
run sans paramètre:
```bash
docker run --rm --env-file .env opa-historical-ingestion:latest
```
run avec paramètres:
```bash
docker run --rm --env-file .env opa-historical-ingestion:latest --start-date 2025-01-01 --mode rebuild
```

- streaming_ingestion (dans docker-compose.yml):

```bash
docker compose build streaming-ingestion
docker compose up streaming-ingestion
```

- jobs spark:

```bash
docker build -t opa-spark-jobs:latest -f spark/Dockerfile .
docker run --rm --env-file .env opa-spark-jobs:latest spark/silver/silver_build.py
docker run --rm --env-file .env opa-spark-jobs:latest spark/gold/gold_build.py
```

-ml/training :

```bash
docker build -t opa-ml-training:latest -f ml/training/Dockerfile .
docker run --rm --env-file .env -e GIT_PYTHON_REFRESH=quiet --network nov25_bde_opa_default opa-ml-training:latest
```

mlflow:

```bash
docker compose build mlflow
docker compose up mlflow
```

## Résumé:

- ### BUILD:
```bash
docker compose build
docker build -t opa-historical-ingestion:latest -f ingestion/historical/Dockerfile .
docker build -t opa-spark-jobs:latest -f spark/Dockerfile .
docker build -t opa-ml-training:latest -f ml/training/Dockerfile .
```

- ### RUN:
```bash
docker compose up
docker run --rm --env-file .env opa-historical-ingestion:latest
docker run --rm --env-file .env opa-spark-jobs:latest spark/silver/silver_build.py
docker run --rm --env-file .env opa-spark-jobs:latest spark/gold/gold_build.py
docker run --rm --env-file .env -e GIT_PYTHON_REFRESH=quiet --network nov25_bde_opa_default opa-ml-training:latest
```

## URL utilisées dans le projet

API:        http://localhost:8000/docs  
Streamlit:  http://localhost:8501/  
MLflow:     http://localhost:5000/
Airflow:    http://localhost:8080/
Prometheus: http://localhost:9090/
Grafana:    http://localhost:3000/
cAdvisor:   http://localhost:8081/

## Variables d'environnement (.env)

Créez un fichier '.env' à la racine du projet NOV25_BDE_OPA qui contiendra tous les secrets personnels utilisés dans le projet.
Ce fichier est déjà dans le gitignore, il sera automatiquement ignoré par Git.
Utilisez le fichier .env.template à la racine du projet pour créer votre fichier .env.


```env
# =========================
# AWS / S3
# =========================

AWS_ACCESS_KEY_ID=XXXXXXXX
AWS_SECRET_ACCESS_KEY=XXXXXXXX
AWS_REGION=XXXXXXXX
S3_BUCKET_NAME=XXXXXXXX

# ============================
# MongoDB Atlas
# ============================

MONGODB_URI=mongodb+srv://XXXXXXXX
MONGODB_DB=XXXXXXXX

# ============================
# API KEY
# ============================

API_KEY=my-super-secret-key
```


POUR créer un utilisateur (login:admin, password:admin) afin de se connecter à l'UI d'Airflow:

$ docker exec -it opa-airflow-webserver airflow users create \
  --username admin \
  --firstname Admin \
  --lastname User \
  --role Admin \
  --email admin@opa.local \
  --password admin

-------------------OLD README version

# Prérequis

## Python

- Python ≥ 3.13
- `pip` installé

---

## Création d’un environnement virtuel

Dans le répertoire parent de la racine du projet :

```bash
python -m venv opa-env
```
Activez cet environnement :

Sur Windows :
```bash
opa-env\Scripts\activate
```

Installez les packages Python :
```bash
pip install -r requirements.txt
```

## AWS

- S3 : Créez un bucket S3 sur AWS
- IAM : Créez les clés d'accès pour votre utilisateur afin d'accéder au bucket via le script Python

## Variables d'environnement (.env)

Créez un fichier '.env' à la racine du projet NOV25_BDE_OPA qui contiendra tous les secrets personnels utilisés dans le projet.
Ce fichier est déjà dans le gitignore, il sera automatiquement ignoré par Git.

```env
AWS_ACCESS_KEY_ID=XXXXXXXX
AWS_SECRET_ACCESS_KEY=XXXXXXXX
AWS_REGION=XXXXXXXX (ex: eu-west-1)
S3_BUCKET_NAME=XXXXXXXXXX
```

# Ingestion des données historiques (Binance → S3)

## Objectif

Ce module permet de **récupérer les données historiques de cryptomonnaies** depuis l’API REST de Binance et de les stocker sur **Amazon S3** au format **Parquet**, sous forme de **fichiers annuels**.

Ces données constituent le **bronze layer** du projet OPA et serviront ensuite pour :
- des traitements batch avec Spark
- l’entraînement de modèles de Machine Learning
- des mises à jour incrémentales régulières

---

## Architecture (historique)
```
Binance REST API
↓
Python (async / httpx)
↓
Parquet (fichiers annuels)
↓
Amazon S3 (bronze layer)
```

---

## Structure du dossier
```
NOV25_BDE_OPA/
├── README.md
├── .env
├── requirements.txt
└── ingestion/
    ├── config.yaml
    └── historical/
        └── check_s3_parquet_file.py
        └── historical_ingestion.py
```

Les données sont stockées sur S3 avec la structure suivante :

bucket_name/bronze/symbol=BTCUSDT/interval=1m/year=2026/data.parquet


---

## Fichier de config (config.yaml)
```
binance
└── base_url : endpoint REST Binance pour les bougies
└── max_limit : nombre max de bougies par requête (limite Binance = 1000)
└── timeout_seconds : timeout HTTP

symbols : liste des paires de cryptomonnaies à ingérer

intervals : liste des intervalles de bougies

historical
└── default_start_date : date de départ par défaut de récupération des données historiques. Elle peut être surchargée par le paramètre '--start_date YYYY-MM-DD' de la commande d'ingestion

s3
└──template de clé S3 pour le stockage des fichiers Parquet
```

---

## Exécution du script

### Dates de récupération des données

La date de début (start-date) de récupération des données historiques utilisée par défaut est celle du fichier de config.
Elle peut être surchargée par le paramètre '--start_date YYYY-MM-DD' lors du lancement de la commande d'ingestion.
La date de fin de récupération des données est la date courante au moment ou le script est lancé.

### Mode de récupération (mode)

Il existe 2 modes de lancement du script :

└── incremental : mode par défaut, mise à jour incrémentale depuis la dernière bougie existante.
  Le mode incrémental permet également de récupérer des données plus anciennes si certains fichiers Parquet n’existent pas entre la start-date et la date courante. 
  Par exemple, on lance une première récupération avec une start-date = 2023-01-01. Si on lance une deuxième récupération en modifiant la start-date au 2021-01-01, le mode incrémental récupèrera les données de 2021 et 2022 ainsi que la mise à jour incrémentale depuis la dernière bougie existante.

└── rebuild : récupération des données historiques depuis la start-date en écrasant les données existantes. 
  Si des données à des dates antérieures que la date de début de récupération du mode rebuild existent, elles sont conservées.

Le mode incremental est celui utilisé par défaut dans la commande de lancement si rien n'est précisé.
Il peut être surchargé par le paramètre '--mode rebuild' lors du lancement de la commande d'ingestion.

### Lancement du script
```bash
python historical_ingestion.py
```
- mode : incremental
- start-date : celle du fichier de config

```bash
python historical_ingestion.py --start-date 2022-01-01
```
- mode : incremental
- start-date : 2022-01-01

backfill automatique des années manquantes
mise à jour incrémentale depuis la dernière bougie existante

```bash
python historical_ingestion.py  --mode rebuild
```
- mode : rebuild
- start-date : celle du fichier de config

```bash
python historical_ingestion.py  --mode rebuild --start-date 2024-01-01
```
- mode : rebuild
- start-date : 2024-01-01

reconstruit toutes les données à partir de 2024 en écrasant les fichiers existants sur cette période
les années antérieures restent inchangées

### Gestion du dossier temporaire (`tmp`)

Lors de l’ingestion, le script crée un dossier temporaire `tmp/` dans le dossier :

ingestion/historical/tmp/

Ce dossier est utilisé pour :
- stocker temporairement les fichiers Parquet générés localement
- uploader ces fichiers vers Amazon S3
- supprimer les fichiers locaux une fois l’upload terminé

Le dossier `tmp/` :
- est créé automatiquement si nécessaire
- est nettoyé au fur et à mesure de l’exécution
- ne contient aucune donnée persistante

### Logs

Le script affiche notamment :

[PIPELINE START] / [PIPELINE END]

[CONFIG] mode=... | start_date=...

[START] symbol - interval

[BACKFILLED] → création d’une année manquante

[UPDATED] → mise à jour incrémentale

[NO UPDATE] → aucune nouvelle donnée

Les timestamps sont stockés en UTC.

### Vérification du contenu des fichiers Parquet (debug local)

Le script utilitaire `check_s3_parquet_file.py` est disponible afin d' **inspecter le contenu des fichiers Parquet stockés sur S3**.

Le principe est le suivant :
1. Télécharger manuellement un fichier Parquet depuis S3 en local
2. Modifier le chemin du fichier en local dans le script : PARQUET_PATH 
3. Exécuter le script pour afficher les informations principales du fichier

Le script permet de :
- afficher la structure du DataFrame (`df.info()`)
- visualiser les premières et dernières lignes
- vérifier la plage temporelle (`open_time`)
- vérifier le nombre total de bougies

---

# Tests d'entraînement de modèles de ML

## Objectif

Des tests d'entraînement de différents modèles de régression ont été réalisés afin de sélectionner le modèle de prédiction le plus performant à utiliser.

---

## Structure du dossier

```
NOV25_BDE_OPA/
├── README.md
├── .env
├── requirements.txt
└── ml/
    └── test_model_training/
```

Le répertoire **ml/test_model_training** a été créé pour stocker les notebooks d'entraînement de modèles de Machine Learning.

---

## Lancement d'un notebook

- Activer votre environnement virtuel
- Mettre à jour les dépendances Python avec la commande :
```bash
pip install -r requirements.txt
```
- Lancer dans un terminal la commande suivante et Jupyter notebook doit se lancer dans le navigateur :
```bash
jupyter notebook
```

## Lancement de MLflow

1. Ouvrez un terminal et activer votre environnement virtuel
2. Mettre à jour les dépendances Python avec la commande :
```bash
pip install -r requirements.txt
```
3. Générer les runs MLflow<br>
Lancer le notebook d'entrainement des modèles. Celui-ci exécute les expériences MLflow et génère les fichiers nécessaires (dossier mlruns/) pour la visualisation.
4. Lancer l'interface MLflow<br>
Important : se placer dans le dossier parent du dossier 'mlruns' et lancer la commande suivante :
```bash
mlflow ui
```
5. Une fois la commande lancée, l’URL d’accès à l’interface MLflow est affichée dans le terminal.