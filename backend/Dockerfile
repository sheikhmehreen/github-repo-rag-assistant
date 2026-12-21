# syntax=docker/dockerfile:1

ARG PYTHON_VERSION=3.12
ARG EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
ARG RERANK_MODEL=cross-encoder/ms-marco-MiniLM-L-6-v2

FROM python:${PYTHON_VERSION}-slim AS builder
ARG EMBEDDING_MODEL
ARG RERANK_MODEL

ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends build-essential && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

WORKDIR /build
RUN pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install -r requirements.txt
RUN pip install fastapi uvicorn pydantic-settings

ENV HF_HOME=/opt/hf
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('${EMBEDDING_MODEL}')"
RUN python -c "from sentence_transformers import CrossEncoder; CrossEncoder('${RERANK_MODEL}')"

FROM python:${PYTHON_VERSION}-slim AS runtime
ARG EMBEDDING_MODEL
ARG RERANK_MODEL
ARG APP_UID=10001

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/opt/venv/bin:$PATH
ENV HF_HOME=/opt/hf HF_HUB_OFFLINE=1 EMBEDDING_MODEL_NAME=${EMBEDDING_MODEL} RERANK_MODEL_NAME=${RERANK_MODEL}
ENV ANONYMIZED_TELEMETRY=False TOKENIZERS_PARALLELISM=false MALLOC_ARENA_MAX=2
ENV DATA_DIR=/data CHROMA_PERSIST_DIR=/data/chroma SQLITE_PATH=/data/sqlite/repos.db INGESTION_TEMP_DIR=/data/tmp
ENV PORT=8000

RUN groupadd --gid ${APP_UID} app && useradd --uid ${APP_UID} --gid app --create-home --shell /usr/sbin/nologin app

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /opt/hf /opt/hf

WORKDIR /srv
COPY --chown=app:app backend/app ./app
COPY --chown=app:app backend/healthcheck.py backend/docker-entrypoint.sh ./

RUN sed -i 's/\r$//' docker-entrypoint.sh && chmod 0755 docker-entrypoint.sh \
    && mkdir -p /data/chroma /data/sqlite /data/tmp && chown -R app:app /data

USER app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 CMD python healthcheck.py
ENTRYPOINT ["./docker-entrypoint.sh"]
