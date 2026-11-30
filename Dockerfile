# ---------- base: dependências + código + dados ----------
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app app
COPY scripts scripts
COPY data/sample data/sample
COPY data/ml-latest-small data/ml-latest-small

# O MovieLens oficial já está incluído no projeto; o build não depende de download externo.

# ---------- test: roda com `docker compose --profile test run --rm tests` ----------
FROM base AS test
COPY requirements-dev.txt pytest.ini ./
RUN pip install -r requirements-dev.txt
COPY tests tests
CMD ["pytest", "-q"]

# ---------- runtime (padrão) ----------
FROM base AS runtime
RUN useradd --create-home appuser && mkdir -p /app/storage && chown -R appuser /app/storage
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
