"""Password-protected entry point for the hosted judge demo. Synthetic data only.

Local use stays on `muraqib.main:app`, which has no login and must never be hosted.
This module refuses to start without a judge password, so a missing setting stops the
server instead of leaving it open.

Every login gets its own sandbox: a full, separate copy of the demo app (cases, AP
stub, commit gate and ledger). Judges cannot see or change each other's work. Each
request goes to that sandbox unchanged, so every CommitGate and separation-of-duties
rule is exactly the one the local app runs. The login proves "this is a judge". It does
not prove a role: one judge plays both demo identities, and the gate still refuses an
approval from the identity that made the proposal.

Sandboxes live in memory. A server restart or sleep ends every login.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from threading import RLock

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .main import build_app

MIN_PASSWORD_LENGTH = 16
MAX_SESSIONS = 40
SESSION_TTL_SECONDS = 12 * 60 * 60
MAX_BODY_BYTES = 64 * 1024


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@dataclass
class _Session:
    app: FastAPI
    expires_at: float
    last_used: float


class SessionStore:
    """Login tokens are random; only their SHA-256 is kept."""

    def __init__(self, factory: Callable[[], FastAPI], clock: Callable[[], float] = time.monotonic):
        self._factory = factory
        self._clock = clock
        self._sessions: dict[str, _Session] = {}
        self._lock = RLock()

    def create(self) -> str:
        with self._lock:
            now = self._clock()
            self._sessions = {k: s for k, s in self._sessions.items() if s.expires_at > now}
            while len(self._sessions) >= MAX_SESSIONS:
                del self._sessions[min(self._sessions, key=lambda k: self._sessions[k].last_used)]
            token = secrets.token_urlsafe(32)
            self._sessions[_digest(token)] = _Session(self._factory(), now + SESSION_TTL_SECONDS, now)
            return token

    def get(self, token: str | None) -> _Session | None:
        if not token:
            return None
        with self._lock:
            key, now = _digest(token), self._clock()
            session = self._sessions.get(key)
            if session is None:
                return None
            if session.expires_at <= now:
                del self._sessions[key]
                return None
            session.last_used = now
            return session

    def reset(self, session: _Session) -> None:
        session.app = self._factory()

    def delete(self, token: str) -> None:
        with self._lock:
            self._sessions.pop(_digest(token), None)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)


def _bearer(headers) -> str | None:
    scheme, _, token = (headers.get("authorization") or "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" else None


def _unauthorized() -> JSONResponse:
    return JSONResponse({"detail": "login required"}, status_code=401,
                        headers={"WWW-Authenticate": "Bearer"})


class _LimitBody:
    """Refuse large bodies before anything reads them, also when no length is declared."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.lower(): v for k, v in scope["headers"]}
        length = headers.get(b"content-length")
        if b"transfer-encoding" in headers:
            response = JSONResponse({"detail": "content-length required"}, status_code=411)
        elif length is not None and (not length.isdigit() or int(length) > MAX_BODY_BYTES):
            response = JSONResponse({"detail": "request too large"}, status_code=413)
        else:
            return await self.app(scope, receive, send)
        await response(scope, receive, send)


def create_hosted_app(
    username: str,
    password: str,
    *,
    factory: Callable[[], FastAPI] = build_app,
    clock: Callable[[], float] = time.monotonic,
) -> FastAPI:
    if not username or len(password) < MIN_PASSWORD_LENGTH:
        raise RuntimeError(
            f"MURAQIB_JUDGE_PASSWORD must be set to at least {MIN_PASSWORD_LENGTH} characters; "
            "the hosted demo does not start without it"
        )
    expected = _digest(username), _digest(password)
    store = SessionStore(factory, clock)
    # No public API docs on the hosted demo.
    app = FastAPI(title="Muraqib hosted demo", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(_LimitBody)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/session")
    async def login(request: LoginRequest):
        user_ok = hmac.compare_digest(_digest(request.username.strip()), expected[0])
        password_ok = hmac.compare_digest(_digest(request.password), expected[1])
        if not (user_ok and password_ok):
            return JSONResponse({"detail": "wrong username or password"}, status_code=401)
        return {"token": store.create(), "expires_in": SESSION_TTL_SECONDS}

    @app.post("/v1/session/reset")
    async def reset(request: Request):
        session = store.get(_bearer(request.headers))
        if session is None:
            return _unauthorized()
        store.reset(session)
        return {"status": "reset"}

    @app.delete("/v1/session")
    async def logout(request: Request):
        token = _bearer(request.headers)
        if store.get(token) is None:
            return _unauthorized()
        store.delete(token)
        return {"status": "logged out"}

    async def sandbox(scope, receive, send):
        """Default deny: everything else needs a login and then goes to that login's own app."""
        request = Request(scope)
        session = store.get(_bearer(request.headers))
        if session is None:
            return await _unauthorized()(scope, receive, send)
        if not scope["path"].startswith("/v1/"):
            return await JSONResponse({"detail": "Not Found"}, status_code=404)(scope, receive, send)
        await session.app(scope, receive, send)

    app.mount("/", sandbox)
    return app


def __getattr__(name: str):
    # Built only when the server asks for `muraqib.hosted:app`, so importing this module is safe.
    if name == "app":
        built = create_hosted_app(
            os.environ.get("MURAQIB_JUDGE_USERNAME", "judge"),
            os.environ.get("MURAQIB_JUDGE_PASSWORD", ""),
        )
        globals()["app"] = built
        return built
    raise AttributeError(name)
