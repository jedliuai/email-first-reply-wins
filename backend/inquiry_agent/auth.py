"""Single-admin password auth with an HMAC-signed session cookie."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time

from .settings import SettingsStore

COOKIE = "ia_session"
SESSION_DAYS = 30


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _algo, salt_b64, digest_b64 = stored.split("$")
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
    except (ValueError, AttributeError):
        return False
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=len(expected))
    return hmac.compare_digest(digest, expected)


class Auth:
    def __init__(self, settings: SettingsStore):
        self.settings = settings
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _secret(self) -> bytes:
        secret = self.settings.get_internal("session_secret")
        if not secret:
            secret = secrets.token_hex(32)
            self.settings.set_internal("session_secret", secret)
        return secret.encode()

    @property
    def setup_required(self) -> bool:
        return not self.settings.get_internal("admin_password_hash")

    def set_password(self, password: str) -> None:
        self.settings.set_internal("admin_password_hash", hash_password(password))

    def _fingerprint(self) -> str:
        # Changing the password invalidates every existing session.
        return hashlib.sha256((self.settings.get_internal("admin_password_hash") or "").encode()).hexdigest()[:16]

    def issue(self) -> str:
        payload = base64.urlsafe_b64encode(
            json.dumps({"exp": int(time.time()) + SESSION_DAYS * 86400, "fp": self._fingerprint()}).encode()
        ).decode()
        sig = hmac.new(self._secret(), payload.encode(), hashlib.sha256).hexdigest()
        return f"{payload}.{sig}"

    def valid(self, token: str | None) -> bool:
        if not token or "." not in token:
            return False
        payload, sig = token.rsplit(".", 1)
        expected = hmac.new(self._secret(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return False
        try:
            data = json.loads(base64.urlsafe_b64decode(payload.encode()))
        except ValueError:
            return False
        return data.get("exp", 0) > time.time() and data.get("fp") == self._fingerprint()

    def throttled(self, client: str) -> bool:
        with self._lock:
            now = time.time()
            recent = [t for t in self._failures.get(client, []) if now - t < 600]
            self._failures[client] = recent
            return len(recent) >= 8

    def record_failure(self, client: str) -> None:
        with self._lock:
            self._failures.setdefault(client, []).append(time.time())

    def login(self, password: str) -> bool:
        stored = self.settings.get_internal("admin_password_hash")
        return bool(stored) and verify_password(password, stored)
