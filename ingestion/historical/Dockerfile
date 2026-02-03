FROM python:3.13-slim

WORKDIR /app

COPY ingestion/historical/requirements.txt ./requirements.txt

RUN pip install --upgrade pip && pip install --no-cache-dir -r requirements.txt

COPY common /app/common
COPY ingestion/historical /app/ingestion/historical

ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

ENTRYPOINT ["python", "-m", "ingestion.historical.historical_ingestion"]
CMD []