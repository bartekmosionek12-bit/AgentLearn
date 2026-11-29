FROM python:3.12.10-slim-bookworm@sha256:fd95fa221297a88e1cf49c55ec1828edd7c5a428187e67b5d1805692d11588db
COPY requirements.lock /tmp/requirements.lock
RUN --mount=type=secret,id=build_ca \
    if [ -f /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca; fi; \
    pip install --no-cache-dir --only-binary=:all: --require-hashes -r /tmp/requirements.lock
ENV SAFELOADAI_HOME=/tmp/safeloadai PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
ENTRYPOINT ["safeloadai"]
