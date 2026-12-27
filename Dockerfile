FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GPI_DATA_DIR=/app/data

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 app \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /app/data/pdfs \
    && chown -R 10001:10001 /app/data

EXPOSE 8000

# Keep dynamic code & GIT_SHA at the very end so the pip layer stays cached.
COPY --chown=10001:10001 app ./app
ARG GIT_SHA=dev
LABEL org.opencontainers.image.revision=${GIT_SHA}
ENV GPI_GIT_SHA=${GIT_SHA}

USER 10001:10001

# Single worker keeps RAM usage ~70-90MB, ideal for GCP Always Free e2-micro.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
