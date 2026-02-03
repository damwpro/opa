FROM python:3.13-slim

WORKDIR /app

COPY ingestion/streaming/requirements.txt ./requirements.txt

RUN pip install --upgrade pip && pip install --no-cache-dir -r requirements.txt

COPY common /app/common
COPY ingestion/streaming /app/ingestion/streaming

ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

ENTRYPOINT ["python", "-m", "ingestion.streaming.streaming_ingestion"]