FROM python:3.12.10-slim-bookworm@sha256:fd95fa221297a88e1cf49c55ec1828edd7c5a428187e67b5d1805692d11588db
WORKDIR /app
COPY requirements.lock ./
RUN --mount=type=secret,id=build_ca \
    if [ -f /run/secrets/build_ca ]; then \
      PIP_CERT=/run/secrets/build_ca pip install --no-cache-dir --require-hashes -r requirements.lock; \
    else \
      pip install --no-cache-dir --require-hashes -r requirements.lock; \
    fi
COPY adr ./adr
COPY content ./content
COPY templates ./templates
RUN useradd --uid 10001 --create-home adr && mkdir /app/data && chown adr:adr /app/data
USER adr
ENV ADR_DB=/app/data/projects.sqlite3 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "-m", "uvicorn", "adr.api:app", "--host", "127.0.0.1", "--port", "8000"]

