FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GPI_DATA_DIR=/app/data

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN mkdir -p /app/data/pdfs

EXPOSE 8000

# Keep dynamic code & GIT_SHA at the very end so the pip layer stays 100% cached across deploys
COPY app ./app
ARG GIT_SHA=dev
ENV GPI_GIT_SHA=${GIT_SHA}

# Single worker keeps RAM usage ~70-90MB, ideal for GCP Always Free e2-micro (1GB RAM)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
