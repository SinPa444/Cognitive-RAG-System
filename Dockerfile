# syntax=docker/dockerfile:1
FROM python:3.11-slim AS runtime

# The image includes the Ollama integration rather than heavyweight Torch.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000 \
    COGNITIVE_RAG_EMBEDDING_PROVIDER=ollama \
    COGNITIVE_RAG_EMBEDDING_MODEL=nomic-embed-text

WORKDIR /app

# Native libraries used by common PDF/office parsers. Add OCR system packages only
# when building the optional `unstructured` image variant.
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --upgrade pip && pip install ".[vector,documents,rss,ollama]"

COPY . .
RUN useradd --create-home --uid 10001 appuser && mkdir -p /app/data && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"

CMD ["uvicorn", "cognitive_rag.api:app", "--host", "0.0.0.0", "--port", "8000"]
