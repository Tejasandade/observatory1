"""Owner-managed access to one private workspace; never a market-data identity.

Local mode stays loopback-only. Private mode is intended behind an HTTPS reverse
proxy and an identity gateway, with a separate instance for each client.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import os
import re
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import urlsplit

from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse


ROLES = ("owner", "trader", "viewer")
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
LOGIN_ASSETS = {"/login", "/status", "/static/runtime-status.js", "/static/login.css", "/static/login.js", "/static/login-client.js"}
MAX_BODY = 8192
SESSION_SECONDS = 8 * 3600
PASSWORD_PARAMETERS = (1 << 17, 8, 1)
DUMMY_HASH = "scrypt-v1$" + "00" * 16 + "$" + "00" * 32
# Exact stylesheet injected by the bundled Lightweight Charts attribution logo.
# Allow this hash, never arbitrary inline CSS or inline script. Verified in tests.
CHART_STYLE_HASH = "sha256-3pRED1tOXas1FXFoPb9TGCjmYe9XQsmO9OV23khV2nY="


def username(value: str) -> str:
    result = value.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9@._+\-]{2,127}", result):
        raise ValueError("Use 3–128 characters: letters, numbers or @ . _ + -")
    return result


def password_hash(password: str, salt: bytes | None = None) -> str:
    if not 15 <= len(password) <= 128:
        raise ValueError("Use a unique password or passphrase of 15–128 characters")
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt,
                            n=PASSWORD_PARAMETERS[0], r=8, p=1,
                            maxmem=256 << 20, dklen=32)
    return f"scrypt-v1${salt.hex()}${digest.hex()}"


def password_matches(password: str, encoded: str) -> bool:
    try:
        version, salt, _ = encoded.split("$")
        if version != "scrypt-v1" or len(salt) != 32:
            return False
        return hmac.compare_digest(password_hash(password, bytes.fromhex(salt)), encoded)
    except (ValueError, TypeError):
        return False


def session_hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


@dataclass(frozen=True)
class AccessSettings:
    mode: str = "local"
    origin: str = ""
    database: str = ".secrets/access.sqlite3"
    workspace: str = "Private trader workspace"
    live_transport: str = "sse"
    local_origin: str = ""
    origin_file: str = ""

    def __post_init__(self):
        if self.mode not in ("local", "private"):
            raise ValueError("GOLD_ACCESS_MODE must be local or private")
        if not 1 <= len(self.workspace) <= 80:
            raise ValueError("Workspace label must contain 1–80 characters")
        if self.live_transport not in ('sse', 'poll'):
            raise ValueError('GOLD_LIVE_TRANSPORT must be sse or poll')
        if self.local_origin:
            local = urlsplit(self.local_origin)
            if local.scheme != 'http' or local.hostname != '127.0.0.1' or not local.port or local.path or local.query or local.fragment or local.username or local.password:
                raise ValueError('The optional local origin must be exact HTTP loopback on 127.0.0.1 with a port')
        if self.mode == "private":
            parsed = urlsplit(self.origin)
            try:
                port = parsed.port
            except ValueError:
                raise ValueError("Invalid access origin") from None
            if (parsed.scheme not in ("http", "https") or not parsed.hostname
                    or parsed.username or parsed.password or parsed.path
                    or parsed.query or parsed.fragment or "*" in parsed.netloc
                    or parsed.netloc != parsed.netloc.lower() or port == 0):
                raise ValueError("Provide one exact origin, without a trailing slash or path")
            if parsed.scheme == "http" and parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
                raise ValueError("Remote private access requires HTTPS")

    @property
    def enabled(self):
        return self.mode == "private"

    @property
    def secure(self):
        return self.origin.startswith("https://")

    @property
    def cookie(self):
        return "__Host-observatory_session" if self.secure else "observatory_local_session"

    def for_host(self, host):
        if self.local_origin and host == urlsplit(self.local_origin).netloc:
            return replace(self, origin=self.local_origin, local_origin='', origin_file='')
        if self.enabled and self.origin_file:
            try:
                with Path(self.origin_file).open(encoding='utf-8') as handle:
                    current=handle.read(2049).strip()
                if len(current)>2048 or not current.startswith('https://'):
                    raise ValueError('Invalid managed origin')
                return replace(self, origin=current, origin_file='')
            except (OSError, ValueError):
                # Missing/malformed managed files never broaden allowed hosts.
                return replace(self, origin='https://unavailable.invalid', origin_file='')
        return self

    @classmethod
    def from_environment(cls):
        return cls(mode=os.getenv("GOLD_ACCESS_MODE", "local"),
                   origin=os.getenv("GOLD_ACCESS_ORIGIN", ""),
                   database=os.getenv("GOLD_ACCESS_DB", ".secrets/access.sqlite3"),
                   workspace=os.getenv("GOLD_WORKSPACE_LABEL", "Private trader workspace"),
                   live_transport=os.getenv('GOLD_LIVE_TRANSPORT', 'sse'),
                   local_origin=os.getenv('GOLD_ACCESS_LOCAL_ORIGIN', ''),
                   origin_file=os.getenv('GOLD_ACCESS_ORIGIN_FILE',''))


class AccessStore:
    def __init__(self, path: str, clock=time.time):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=5, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY, password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('owner','trader','viewer')),
            enabled INTEGER NOT NULL DEFAULT 1, updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES users(username),
            created REAL NOT NULL, expires REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS session_user ON sessions(username);
        CREATE TABLE IF NOT EXISTS login_attempts (identity TEXT NOT NULL, at REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS attempt_time ON login_attempts(at);
        CREATE TABLE IF NOT EXISTS access_audit (
            seq INTEGER PRIMARY KEY, at REAL NOT NULL, subject TEXT NOT NULL,
            action TEXT NOT NULL, result TEXT NOT NULL);
        """)
        self.lock = threading.RLock()
        self.clock = clock

    def close(self):
        self.db.close()

    def _audit(self, subject, action, result):
        self.db.execute("INSERT INTO access_audit(at,subject,action,result) VALUES(?,?,?,?)",
                        (self.clock(), subject, action, str(result)))

    def audit(self, subject, action, result):
        with self.lock, self.db:
            self._audit(subject, action, result)

    def users(self):
        with self.lock:
            return [dict(row) for row in self.db.execute("SELECT username,role,enabled,updated FROM users ORDER BY username")]

    def has_owner(self):
        with self.lock:
            return bool(self.db.execute("SELECT 1 FROM users WHERE enabled=1 AND role='owner'").fetchone())

    def _protect_last_owner(self, prior, role, enabled):
        if prior and prior["enabled"] and prior["role"] == "owner" and (role != "owner" or not enabled):
            count = self.db.execute("SELECT COUNT(*) FROM users WHERE role='owner' AND enabled=1").fetchone()[0]
            if count <= 1:
                raise ValueError("Create another owner before disabling or demoting the last owner")

    def grant(self, name, password, role, replace=False, actor=None):
        name = username(name)
        if role not in ROLES:
            raise ValueError("Invalid role")
        encoded = password_hash(password)
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            prior = self.db.execute("SELECT * FROM users WHERE username=?", (name,)).fetchone()
            if prior and not replace:
                raise ValueError("User exists; use reset to rotate credentials or change role")
            self._protect_last_owner(prior, role, True)
            self.db.execute("INSERT INTO users VALUES(?,?,?,1,?) ON CONFLICT(username) DO UPDATE SET password_hash=excluded.password_hash,role=excluded.role,enabled=1,updated=excluded.updated",
                            (name, encoded, role, self.clock()))
            self.db.execute("DELETE FROM sessions WHERE username=?", (name,))
            self._audit(name, "reset" if prior else "grant", role)
            if actor:
                self._audit(actor, 'manage_user', ('reset ' if prior else 'grant ') + name)

    def revoke(self, name, disable=False, actor=None):
        name = username(name)
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            prior = self.db.execute("SELECT * FROM users WHERE username=?", (name,)).fetchone()
            if not prior:
                raise ValueError("User does not exist")
            if disable:
                self._protect_last_owner(prior, prior["role"], False)
                self.db.execute("UPDATE users SET enabled=0,updated=? WHERE username=?", (self.clock(), name))
            self.db.execute("DELETE FROM sessions WHERE username=?", (name,))
            self._audit(name, "disable" if disable else "revoke_sessions", "ok")
            if actor:
                self._audit(actor, 'manage_user', ('disable ' if disable else 'revoke ') + name)

    def audit_history(self):
        with self.lock:
            return [dict(row) for row in self.db.execute('SELECT * FROM access_audit ORDER BY seq DESC LIMIT 80')]

    def login(self, name: str, password: str):
        try:
            name = username(name)
        except ValueError:
            name = "" # Cannot collide with any grantable username.
        identity = hashlib.sha256(name.encode()).hexdigest()
        now = self.clock()
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute("DELETE FROM login_attempts WHERE at<? OR at>?", (now-900, now+60))
            counts = self.db.execute("SELECT SUM(identity=?),SUM(at>=?) FROM login_attempts", (identity, now-300)).fetchone()
            if (counts[0] or 0) >= 6 or (counts[1] or 0) >= 30:
                return None, "limited"
            self.db.execute("INSERT INTO login_attempts VALUES(?,?)", (identity, now))
            row = self.db.execute("SELECT * FROM users WHERE username=?", (name,)).fetchone()
        encoded = row["password_hash"] if row else DUMMY_HASH
        valid = password_matches(password, encoded)
        # Recheck after the expensive hash, atomically with session creation. A
        # concurrent disable/reset must never issue a session using old rights.
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            current = self.db.execute("SELECT * FROM users WHERE username=?", (name,)).fetchone()
            if not valid or not current or not current["enabled"] or current["password_hash"] != encoded:
                self._audit(name if row else "unknown", "login", "denied")
                return None, "denied"
            token = secrets.token_urlsafe(32)
            self.db.execute("DELETE FROM sessions WHERE username=? OR expires<=?", (name, now))
            self.db.execute("INSERT INTO sessions VALUES(?,?,?,?)", (session_hash(token), name, now, now+SESSION_SECONDS))
            self._audit(name, "login", "ok")
            return token, "ok"

    def authenticate(self, token):
        if not token or not re.fullmatch(r"[A-Za-z0-9_\-]{43}", token):
            return None
        return self.authenticate_hash(session_hash(token))

    def authenticate_hash(self, digest):
        with self.lock:
            row = self.db.execute("SELECT u.username,u.role,s.created,s.expires FROM sessions s JOIN users u USING(username) WHERE s.token_hash=? AND u.enabled=1",
                                  (digest,)).fetchone()
            now = self.clock()
            if not row or not row["created"]-60 <= now < row["expires"]:
                return None
            return dict(row)

    def logout(self, token):
        user = self.authenticate(token)
        if user:
            with self.lock, self.db:
                self.db.execute("DELETE FROM sessions WHERE token_hash=?", (session_hash(token),))
                self._audit(user["username"], "logout", "ok")


def allowed_write(role, method, path):
    if role == "owner":
        return True
    if path == "/api/access/logout":
        return True
    if (method=='POST' and path in ('/api/telegram/pair','/api/telegram/unlink','/api/telegram/test')) or (method=='PUT' and path=='/api/telegram/preferences'):
        return role in ('trader','viewer')  # Self-only preferences/pairing; username comes from the session.
    if method=='POST' and path=='/api/replay':
        return role in ('owner','trader','viewer')  # isolated read-only computation
    if method == 'POST' and path == '/api/quant/risk-preview':
        return role in ('owner','trader','viewer')  # isolated calculation, no state or orders
    if (method=='PUT' and path=='/api/signal-policy') or (method=='POST' and path in ('/api/signal-policy/account','/api/signal-policy/account/import','/api/signal-policy/calendar-preview')):
        return role in ('trader','viewer')  # Session-owned settings; never shared execution controls.
    if role != "trader":
        return False
    if method in ('POST','PUT') and re.fullmatch(r'/api/workspace/(layouts|risk|sessions)(/[A-Za-z0-9\-]+(/archive)?)?', path):
        return True  # Per-user settings only; server determines ownership.
    # Explicit allowlist: adding a future administrative API cannot accidentally
    # make it writable by a client. All users in an instance share ONE workspace.
    if method == "POST":
        return bool(re.fullmatch(r"/api/(levels|drawings|theses|chart-alerts|setup-watches)(/[A-Za-z0-9\-]+/archive)?", path))
    return method == "PUT" and bool(re.fullmatch(r"/api/(drawings|theses)/[A-Za-z0-9\-]+", path))


def security_headers(settings,calendar=False):
    headers = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
               "X-Observatory-Response": "1",
               "Cache-Control": "no-store", "X-Frame-Options": "DENY",
               "Content-Security-Policy": f"default-src 'self'; script-src 'self'; style-src 'self' '{CHART_STYLE_HASH}'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"}
    # Only the chart may display the official calendar's cross-origin iframe.
    # Scripts/connect remain self-only; the app itself remains unframeable.
    if calendar:headers['Content-Security-Policy']+='; frame-src https://www.tradingview-widget.com/embed-widget/events/'
    if settings.enabled and settings.secure:
        headers["Strict-Transport-Security"] = "max-age=31536000"
    return headers


class WorkstationSecurity:
    """Bounded JSON bodies, CSRF/origin checks, sessions and route permissions.

    Pure ASGI keeps streaming/disconnect semantics intact. No proxy identity,
    forwarded host, or purported Cloudflare email header is trusted.
    """
    def __init__(self, app, settings: AccessSettings):
        self.app, self.settings = app, settings

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        cfg = self.settings.for_host(request.headers.get('host'))
        scope.setdefault('state', {})['access_settings'] = cfg
        method, path = request.method, request.url.path
        unsafe = method not in SAFE_METHODS
        status = None

        async def protected_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                names = {k.encode() for k in security_headers(cfg,calendar=path=='/')}
                headers = [(k,v) for k,v in message.get("headers", []) if k.decode().title().encode() not in names]
                headers += [(k.lower().encode(),v.encode()) for k,v in security_headers(cfg,calendar=path=='/').items()]
                message = {**message, "headers": headers}
            await send(message)

        async def reject(code, detail):
            # Diagnose origin-side rejection without recording request bodies,
            # cookies, credentials or query strings. Gateway rejections do not
            # reach this middleware and are handled separately by the browser.
            logging.getLogger('gold_observatory.access').warning('Private request rejected: status=%s method=%s path=%s', code, method, path[:160])
            await JSONResponse({"detail": detail}, code)(scope, receive, protected_send)

        if cfg.enabled and request.headers.get("host") != urlsplit(cfg.origin).netloc:
            await reject(400, "Unexpected workspace host")
            return
        if unsafe:
            origin = request.headers.get("origin")
            if cfg.enabled:
                origin_ok = origin == cfg.origin
            else:
                try:
                    parsed = urlsplit(origin or "")
                    origin_ok = not origin or (parsed.netloc == request.headers.get("host") and parsed.scheme in ("http", "https"))
                except ValueError:
                    origin_ok = False
            if not origin_ok or request.headers.get("sec-fetch-site") == "cross-site":
                await reject(403, "Same-origin writes are required")
                return
            if request.headers.get("content-type", "").split(";")[0] != "application/json":
                await reject(415, "JSON required")
                return
            try:
                length = int(request.headers.get("content-length", "0"))
            except ValueError:
                await reject(400, "Invalid content length")
                return
            if length < 0 or length > MAX_BODY:
                await reject(413, "Request too large")
                return
        store = getattr(request.app.state, "access", None)
        user = None
        if cfg.enabled:
            token = request.cookies.get(cfg.cookie)
            user = store.authenticate(token) if store else None
            public = path in LOGIN_ASSETS or (path == "/api/access/login" and method == "POST")
            if not public and not user:
                if path == "/" and method in ("GET", "HEAD"):
                    await RedirectResponse("/login", status_code=303)(scope, receive, protected_send)
                else:
                    await reject(401, "Sign in required")
                return
            if user:
                scope.setdefault("state", {}).update(access_user=user, access_session_hash=session_hash(token))
                if (path == '/owner' or path.startswith('/api/access/admin/')) and user['role'] != 'owner':
                    await reject(403, 'Owner access required')
                    return
                if unsafe and not public and not allowed_write(user["role"], method, path):
                    store.audit(user["username"], f"{method} {path[:160]}", "forbidden")
                    await reject(403, "Only the owner can change this setting")
                    return
        if unsafe:
            # Check actual received bytes as well as Content-Length. Do not let a
            # chunked upload or a dishonest length bypass the request bound.
            body = bytearray()
            try:
                async with asyncio.timeout(5):
                    while True:
                        message = await receive()
                        if message["type"] == "http.disconnect":
                            return
                        body.extend(message.get("body", b""))
                        if len(body) > MAX_BODY:
                            await reject(413, "Request too large")
                            return
                        if not message.get("more_body", False):
                            break
            except TimeoutError:
                await reject(408, "Request body timed out")
                return
            delivered = False
            original_receive = receive

            async def bounded_receive():
                nonlocal delivered
                if not delivered:
                    delivered = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}
                return await original_receive()

            receive = bounded_receive
        await self.app(scope, receive, protected_send)
        if cfg.enabled and unsafe and user and path not in ("/api/access/login", "/api/access/logout"):
            store.audit(user["username"], f"{method} {path[:160]}", status)
