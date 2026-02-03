FROM python:3.13-slim

WORKDIR /mlflow

COPY requirements.txt .
RUN pip install --upgrade pip && pip install --no-cache-dir -r requirements.txt

EXPOSE 5000

CMD sh -c "\
  mlflow server \
    --host 0.0.0.0 \
    --port 5000 \
    --backend-store-uri sqlite:///mlflow.db \
    --default-artifact-root ${MLFLOW_ARTIFACT_ROOT} \
    --allowed-hosts '*' \
    --cors-allowed-origins '*' \
"