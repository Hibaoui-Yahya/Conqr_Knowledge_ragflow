# Conqr Knowledge Gateway — production image (the ONLY public service).
# Stateless FastAPI/uvicorn app. Holds per-tenant RAGFlow credentials and
# injects mandatory isolation filters; nothing else may call RAGFlow.
FROM python:3.11-slim

# Non-root runtime user.
RUN useradd --create-home --uid 10001 appuser
WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    CK_ENV=production \
    PORT=8000

# Install deps first for layer caching. Only the package metadata + source are
# needed (no dev/test extras in the production image).
COPY pyproject.toml ./
COPY conqr_knowledge ./conqr_knowledge
RUN pip install ".[gateway]"

USER appuser
EXPOSE 8000

# Secrets are mounted at runtime (Railway file mounts / env), never baked in:
#   CK_TENANTS_FILE, CK_PRINCIPALS_FILE, CK_CORS_ALLOW_ORIGINS, CK_ENV=production
# Single worker by default; scale via Railway replicas (Gateway is stateless, no volume).
CMD ["sh", "-c", "uvicorn conqr_knowledge.gateway.main:app --host 0.0.0.0 --port ${PORT}"]
