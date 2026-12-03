FROM python:3.12.10-slim-bookworm@sha256:fd95fa221297a88e1cf49c55ec1828edd7c5a428187e67b5d1805692d11588db
WORKDIR /app
COPY common.py runtime.py simulator.py model_runner.py telemetry.py ./
RUN useradd --uid 10001 --create-home demo && mkdir /state && chown demo:demo /state
USER demo
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "runtime.py"]
