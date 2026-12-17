# Imatge del servei de Cloud Run (news-religio-cat): FastAPI amb /healthz i
# /run-daily. La configuració arriba per variables d'entorn des de Secret Manager.
FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/src

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY main.py .
COPY src ./src
COPY scripts ./scripts

RUN useradd --create-home app
USER app

# Cloud Run passa el port per $PORT (8080 per defecte).
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]
