import os
import json
import pandas as pd
import mlflow
import mlflow.sklearn

from sklearn.tree import DecisionTreeClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix
)

from common.utils.config import load_config
from common.utils.features import FEATURE_COLS
from common.utils.horizon import compute_horizon_steps


# =====================================================
# Config & env
# =====================================================

config = load_config()

S3_BUCKET = os.getenv("S3_BUCKET_NAME")
if not S3_BUCKET:
    raise RuntimeError("S3_BUCKET_NAME not set")

SYMBOLS = config["symbols"]
INTERVALS = config["intervals"]
HORIZON = config["ml"]["horizon"]
BUY_THRESHOLD = config["ml"]["buy_threshold"]
SELL_THRESHOLD = config["ml"]["sell_threshold"]
gold_template = config["s3"]["gold_key_template"]
EXPERIMENT_NAME = config["mlflow"]["experiment_name"]

MLFLOW_URI = os.getenv("MLFLOW_URI", "http://mlflow:5000")

CLASS_LABELS = ["BUY", "HOLD", "SELL"]


# =====================================================
# MLflow
# =====================================================

mlflow.set_tracking_uri(MLFLOW_URI)
mlflow.set_experiment(EXPERIMENT_NAME)


# =====================================================
# Training loop
# 1 run par (symbol, interval)
# =====================================================

for symbol in SYMBOLS:
    for interval in INTERVALS:

        horizon_steps = compute_horizon_steps(HORIZON, interval)

        print(
            f"\n=== Training DecisionTree for {symbol} "
            f"{interval} horizon={HORIZON} "
            f"=> {interval} x {horizon_steps} ==="
        )

        gold_path = (
            f"s3://{S3_BUCKET}/" +
            gold_template.format(symbol=symbol, interval=interval)
        )

        # ----- Load data from S3 -----
        df = pd.read_parquet(gold_path)

        X = df[FEATURE_COLS]
        y = df["target"]

        # ----- Train / test split (time-series safe) -----
        X_train, X_test, y_train, y_test = train_test_split(
            X,
            y,
            test_size=0.2,
            shuffle=False
        )

        # ----- Model config -----
        models_cfg = config["ml"].get("models", {})
        symbol_cfg = models_cfg.get(symbol, {})
        default_cfg = models_cfg.get("default", {})

        class_weight = (
            symbol_cfg.get("class_weight")
            or default_cfg.get("class_weight")
            or "balanced"
        )

        model = DecisionTreeClassifier(
            max_depth=10,
            min_samples_leaf=200,
            class_weight=class_weight,
            random_state=42
        )

        # ----- Train -----
        model.fit(X_train, y_train)

        # ----- Predictions -----
        y_train_pred = model.predict(X_train)
        y_test_pred = model.predict(X_test)

        # ----- Metrics -----
        acc_train = accuracy_score(y_train, y_train_pred)
        acc_test = accuracy_score(y_test, y_test_pred)

        report = classification_report(
            y_test,
            y_test_pred,
            labels=CLASS_LABELS,
            output_dict=True,
            zero_division=0
        )

        cm = confusion_matrix(
            y_test,
            y_test_pred,
            labels=CLASS_LABELS
        )

        # =================================================
        # MLflow logging
        # =================================================

        with mlflow.start_run(
            run_name=f"DecisionTree_{symbol}_{interval}_h{HORIZON}"
        ):

            # ----- Params -----
            mlflow.log_param("model_type", "DecisionTreeClassifier")
            mlflow.log_param("symbol", symbol)
            mlflow.log_param("interval", interval)
            mlflow.log_param("horizon_time", HORIZON)
            mlflow.log_param("horizon_steps", horizon_steps)
            mlflow.log_param("max_depth", model.max_depth)
            mlflow.log_param("min_samples_leaf", model.min_samples_leaf)
            mlflow.log_param("class_weight", class_weight)
            mlflow.log_param("buy_threshold", BUY_THRESHOLD)
            mlflow.log_param("sell_threshold", SELL_THRESHOLD)

            # ----- Metrics (global) -----
            mlflow.log_metric("accuracy_train", acc_train)
            mlflow.log_metric("accuracy_test", acc_test)
            mlflow.log_metric("macro_f1", report["macro avg"]["f1-score"])
            mlflow.log_metric("weighted_f1", report["weighted avg"]["f1-score"])

            # ----- Metrics par classe -----
            for label in CLASS_LABELS:
                mlflow.log_metric(
                    f"precision_{label.lower()}",
                    report[label]["precision"]
                )
                mlflow.log_metric(
                    f"recall_{label.lower()}",
                    report[label]["recall"]
                )
                mlflow.log_metric(
                    f"f1_{label.lower()}",
                    report[label]["f1-score"]
                )

            # ----- Confusion matrix -----
            cm_df = pd.DataFrame(
                cm,
                index=CLASS_LABELS,
                columns=CLASS_LABELS
            )

            cm_path = "confusion_matrix.csv"
            cm_df.to_csv(cm_path)
            mlflow.log_artifact(cm_path)

            # ----- Classification report -----
            report_path = "classification_report.json"
            with open(report_path, "w") as f:
                json.dump(report, f, indent=2)

            mlflow.log_artifact(report_path)

            # ----- Model -----
            mlflow.sklearn.log_model(
                model,
                artifact_path=f"{symbol}_{interval}_h{HORIZON}",
                serialization_format="cloudpickle"
            )

        print(f"Finished training for {symbol} {interval}")
