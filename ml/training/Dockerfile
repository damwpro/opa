FROM python:3.13-slim

WORKDIR /app

COPY ml/training/requirements.txt ./requirements.txt
RUN pip install --upgrade pip && pip install --no-cache-dir -r requirements.txt

COPY common /app/common
COPY ml/training /app/ml/training

ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

ENTRYPOINT ["python", "ml/training/train_model.py"]