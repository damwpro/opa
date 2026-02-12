import os
from datetime import datetime, timedelta
from airflow import DAG
from airflow.providers.docker.operators.docker import DockerOperator


# =========================================================
# ENV VARIABLES
# =========================================================

AWS_ENV = {
    "AWS_ACCESS_KEY_ID": os.getenv("AWS_ACCESS_KEY_ID"),
    "AWS_SECRET_ACCESS_KEY": os.getenv("AWS_SECRET_ACCESS_KEY"),
    "AWS_REGION": os.getenv("AWS_REGION"),
    "S3_BUCKET_NAME": os.getenv("S3_BUCKET_NAME"),
}

MLFLOW_URI = os.getenv("MLFLOW_URI")

default_args = {
    "owner": "opa",
    "depends_on_past": False,
    "start_date": datetime(2024, 1, 1),
    "retries": 1,
    "retry_delay": timedelta(minutes=1),
}


# =========================================================
# DAG DEFINITION
# =========================================================

with DAG(
    dag_id="pipeline_model_training",
    description="OPA Pipeline Bronze → Silver → Gold → ML",
    schedule=None,
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["bronze", "silver", "gold", "training", "ml"],
    params={
        # Optionnels — si None → rien n'est passé au script
        "mode": None,
        "start_date": None
    }
) as dag:

    # =====================================================
    # HISTORICAL INGESTION (BRONZE)
    # =====================================================

    bronze_task = DockerOperator(
        task_id="opa_historical_ingestion",
        image="opa-historical-ingestion:latest",
        api_version="auto",
        auto_remove="success",
        docker_url="unix://var/run/docker.sock",
        network_mode="opa-network",
        mount_tmp_dir=False,
        # Arguments injectés seulement si fournis
        command="""
        {% if params.mode %}
            --mode {{ params.mode }}
        {% endif %}
        {% if params.start_date %}
            --start-date {{ params.start_date }}
        {% endif %}
        """,
        environment=AWS_ENV,
        execution_timeout=timedelta(minutes=30),
    )

    # =====================================================
    # SPARK SILVER
    # =====================================================

    silver_task = DockerOperator(
        task_id="opa_spark_silver",
        image="opa-spark-jobs:latest",
        api_version="auto",
        auto_remove="success",
        docker_url="unix://var/run/docker.sock",
        network_mode="opa-network",
        mount_tmp_dir=False,
        # ENTRYPOINT = spark-submit
        command="/app/spark/silver/silver_build.py",
        environment=AWS_ENV,
        execution_timeout=timedelta(hours=1),
    )

    # =====================================================
    # SPARK GOLD
    # =====================================================

    gold_task = DockerOperator(
        task_id="opa_spark_gold",
        image="opa-spark-jobs:latest",
        api_version="auto",
        auto_remove="success",
        docker_url="unix://var/run/docker.sock",
        network_mode="opa-network",
        mount_tmp_dir=False,
        command="/app/spark/gold/gold_build.py",
        environment=AWS_ENV,
        execution_timeout=timedelta(hours=1),
    )

    # =====================================================
    # ML TRAINING
    # =====================================================

    ml_task = DockerOperator(
        task_id="opa_ml_training",
        image="opa-ml-training:latest",
        api_version="auto",
        auto_remove="success",
        docker_url="unix://var/run/docker.sock",
        network_mode="opa-network",
        mount_tmp_dir=False,
        environment={
            **AWS_ENV,
            "MLFLOW_TRACKING_URI": MLFLOW_URI,
            "GIT_PYTHON_REFRESH": "quiet",
        },
        execution_timeout=timedelta(hours=2),
    )

    # =====================================================
    # PIPELINE FLOW
    # =====================================================

    bronze_task >> silver_task >> gold_task >> ml_task
