FROM python:3.13-slim

WORKDIR /app

COPY api/requirements.txt ./requirements.txt
RUN pip install --upgrade pip && pip install --no-cache-dir -r requirements.txt

COPY common /app/common
COPY api/src /app/api

ENV PYTHONPATH=/app

ENTRYPOINT ["uvicorn"]
CMD ["api.main:app", "--host", "0.0.0.0", "--port", "8000"]