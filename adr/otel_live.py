"""Opt-in single-process OTLP JSON receiver. No raw payload persistence."""
import secrets
import time
from threading import RLock

from adr.otel import import_otel


class LiveReceiver:
    def __init__(self):
        self.lock = RLock()
        self.stop()

    def stop(self):
        with self.lock:
            self.token = None
            self.project = None
            self.report = None
            self.expires = 0
            self.sequence = 0

    def start(self, project):
        with self.lock:
            self.stop()
            self.project = project.model_copy(deep=True)
            self.token = secrets.token_urlsafe(32)
            self.expires = time.monotonic() + 900
            return {'token': self.token, 'expires_in': 900, 'endpoint': '/v1/traces'}

    def active(self):
        if time.monotonic() >= self.expires:
            self.stop()
        return self.token is not None

    def snapshot(self):
        with self.lock:
            return {'active': self.active(), 'sequence': self.sequence, 'report': self.report}

    def authorize(self, token):
        if not self.active() or not token or not token.isascii() or not secrets.compare_digest(self.token, token):
            raise PermissionError('Receiver disabled or invalid token')

    def session_snapshot(self, token):
        with self.lock:
            self.authorize(token)
            return self.snapshot()

    def stop_session(self, token):
        with self.lock:
            self.authorize(token)
            self.stop()

    def ingest(self, token, text):
        with self.lock:
            self.authorize(token)
            # Serialize bounded batches; retain only the latest sanitized report.
            report = import_otel(text, self.project, 'none')
            self.report = report
            self.sequence += 1


receiver = LiveReceiver()
