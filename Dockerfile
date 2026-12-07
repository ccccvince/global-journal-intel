FROM python:3.12-slim

ARG GIT_SHA=dev

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GPI_DATA_DIR=/app/data \
    GPI_GIT_SHA=${GIT_SHA}

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

RUN mkdir -p /app/data/pdfs

EXPOSE 8000

# Single worker keeps RAM usage ~70-90MB, ideal for GCP Always Free e2-micro (1GB RAM)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
