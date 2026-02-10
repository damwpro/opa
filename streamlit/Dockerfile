FROM python:3.13-slim

WORKDIR /app

# Dépendances
COPY streamlit/requirements.txt ./requirements.txt
RUN pip install --upgrade pip && pip install --no-cache-dir -r requirements.txt

# Copier le code
COPY common /app/common
COPY streamlit/src /app/src

# Racine Python
ENV PYTHONPATH=/app

EXPOSE 8501

CMD ["streamlit", "run", "src/app.py", "--server.port=8501", "--server.address=0.0.0.0"]
