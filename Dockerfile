FROM python:3.13-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu \
      torch==2.8.0 torchaudio==2.8.0 \
    && pip install --no-cache-dir -r requirements.txt \
    && mkdir -p /models/gigaam \
    && chown -R 10001:10001 /models

COPY callbot ./callbot
ENV PYTHONUNBUFFERED=1 HOME=/models GIGAAM_CACHE_DIR=/models/gigaam
USER 10001:10001
ENTRYPOINT ["python", "-m", "callbot"]
