FROM python:3.12.10-slim-bookworm
WORKDIR /app
COPY requirements.lock ./
RUN pip install --no-cache-dir --require-hashes -r requirements.lock
COPY adr ./adr
COPY content ./content
COPY templates ./templates
RUN useradd --uid 10001 --create-home adr && mkdir /app/data && chown adr:adr /app/data
USER adr
ENV ADR_DB=/app/data/projects.sqlite3 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "-m", "uvicorn", "adr.api:app", "--host", "127.0.0.1", "--port", "8000"]

