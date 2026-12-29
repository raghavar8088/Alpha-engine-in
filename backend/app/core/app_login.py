"""App login: one password for the whole app.

Calls from the server itself (its own jobs and the containers beside this one) pass as before. Every other call needs the
signed cookie that POST /api/auth/login sets after the right password. This is plain ASGI and the outermost layer, so it
also covers the websocket routes, /docs and the response cache, and it never buffers a stream.

The password itself is stored nowhere. A private file beside this container's other private files holds its scrypt hash and
the key that signs the cookies; it is not part of the repository. No file, or one that cannot be read: outside calls are
refused, and the server's own calls still pass. A change to the file counts within a second, without a restart.
"""

import asyncio
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import secrets
import socket
import time
from collections import deque
from pathlib import Path

logger = logging.getLogger("app_login")

FILE = Path(os.environ.get("APP_LOGIN_FILE") or Path(__file__).resolve().parents[2] / ".app_login.json")
COOKIE = "ta_session"  # signed, HttpOnly
FLAG = "ta_in"  # readable by the page: only says "try the app first, not the sign-in form"
KEEP_S = 30 * 24 * 3600
MIN_LENGTH = 10
WINDOW_S, PER_CALLER, PER_PEER = 600, 10, 40  # wrong tries in ten minutes: one named caller, one connecting address
WAITING = 20  # password checks in the queue; more are told to come back, so a flood never fills the memory
SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}


def make_state(password: str, enabled: bool = True) -> dict:
    """What the private file holds for a password. A new signing key, so every older sign-in ends."""
    salt = secrets.token_bytes(16)
    return {
        "enabled": enabled,
        "salt": salt.hex(),
        "hash": hashlib.scrypt(password.encode(), salt=salt, **SCRYPT).hex(),
        "key": secrets.token_hex(32),
        "changed_at": int(time.time()),
    }


def _own_networks() -> list:
    """This machine and the container network it sits in. Not every private range: other machines of the data centre use those."""
    nets = [ipaddress.ip_network("127.0.0.0/8"), ipaddress.ip_network("::1/128")]
    try:
        own = ipaddress.ip_address(socket.gethostbyname(socket.gethostname()))
        if own.version == 4 and own.is_private and not own.is_loopback:
            nets.append(ipaddress.ip_network(f"{own}/16", strict=False))
    except (OSError, ValueError):
        pass
    return nets


class AppLoginMiddleware:
    def __init__(self, app, file: Path | str | None = None):
        self.app = app
        self.file = Path(file) if file else FILE
        self.own = _own_networks()
        self._state: dict | None = None
        self._stamp = None
        self._looked = 0.0
        self._wrong: dict[str, deque] = {}
        self._busy = asyncio.Semaphore(1)  # one at a time: the desks run on the same processors
        self._waiting = 0

    # ── the private file ──
    def state(self) -> dict | None:
        now = time.monotonic()
        if self._looked and now - self._looked < 1.0:
            return self._state
        self._looked = now
        try:
            stat = self.file.stat()
            stamp = (stat.st_mtime_ns, stat.st_size)
            if stamp != self._stamp:
                data = json.loads(self.file.read_text(encoding="utf-8"))
                ok = isinstance(data, dict) and all(isinstance(data.get(k), str) and data[k] for k in ("salt", "hash", "key"))
                self._state = data if ok else None
                self._stamp = stamp
        except (OSError, ValueError):
            self._state, self._stamp = None, None
        return self._state

    def _save(self, state: dict) -> None:
        part = self.file.with_name(self.file.name + ".new")
        fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f)
        os.replace(part, self.file)
        self._looked = 0.0

    # ── who is calling ──
    def _is_own(self, scope) -> bool:
        try:
            ip = ipaddress.ip_address((scope.get("client") or ("", 0))[0])
        except ValueError:
            return False
        ip = getattr(ip, "ipv4_mapped", None) or ip
        return any(ip in net for net in self.own if net.version == ip.version)

    @staticmethod
    def _header(scope, name: bytes) -> str:
        return next((v.decode("latin-1") for k, v in scope.get("headers") or [] if k == name), "")

    def _until(self, scope, state: dict | None) -> int:
        """When this caller's sign-in ends (unix time), 0 without a valid one."""
        if not state:
            return 0
        for part in self._header(scope, b"cookie").split(";"):
            name, _, value = part.strip().partition("=")
            if name != COOKIE:
                continue
            body, _, sig = value.rpartition(".")
            good = hmac.new(state["key"].encode(), body.encode(), hashlib.sha256).hexdigest()
            if hmac.compare_digest(good.encode(), sig.encode()):
                until = body.split(".")[0]
                if until.isdigit() and int(until) > time.time():
                    return int(until)
        return 0

    def _caller(self, scope) -> str:
        """For counting wrong tries and for the log only, never for letting anybody in: the connecting address, which
        nobody can make up, and the one the website names behind it, which somebody calling the server directly can."""
        peer = (scope.get("client") or ("?", 0))[0]
        named = self._header(scope, b"x-real-ip") or self._header(scope, b"x-forwarded-for").split(",")[0]
        return f"{peer} {named.strip() or peer}"[:100]

    def _may(self, scope) -> bool:
        state = self.state()
        return bool(state) and (state.get("enabled") is False or self._until(scope, state) > 0)

    def _while_allowed(self, scope, send):
        """A stream or websocket that is already open ends too when its sign-in ends. An answer with a known length does
        not: the server has done the work, and a cut answer would look like a failure."""
        ended = whole = False

        async def out(message):
            nonlocal ended, whole
            if ended:
                return
            if message["type"] == "http.response.start":
                whole = any(k.lower() == b"content-length" for k, _ in message.get("headers") or [])
            if not whole and message["type"] in ("http.response.body", "websocket.send") and not self._may(scope):
                ended = True
                if scope["type"] == "websocket":
                    return await send({"type": "websocket.close", "code": 4401})
                return await send({"type": "http.response.body", "body": b""})
            await send(message)

        return out

    # ── the layer ──
    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        path = scope.get("path") or ""
        if scope["type"] == "http" and path.startswith("/api/auth/"):
            return await self._auth(scope, receive, send, path[len("/api/auth/") :])
        if self._is_own(scope):
            return await self.app(scope, receive, send)
        if self._may(scope):
            return await self.app(scope, receive, self._while_allowed(scope, send))
        if scope["type"] == "websocket":
            await receive()
            return await send({"type": "websocket.close", "code": 4401, "reason": "sign in first"})
        return await self._answer(send, 401, {"detail": "Sign in to use the app."}, [(b"x-login", b"needed")])

    @staticmethod
    async def _answer(send, status: int, body: dict, more: list | None = None):
        raw = json.dumps(body).encode()
        headers = [(b"content-type", b"application/json"), (b"content-length", str(len(raw)).encode()), (b"cache-control", b"no-store")]
        await send({"type": "http.response.start", "status": status, "headers": headers + (more or [])})
        await send({"type": "http.response.body", "body": raw})

    @staticmethod
    def _cookies(value: str, keep: int) -> list:
        end = f"; Path=/; Max-Age={keep}; Secure; SameSite=Lax"
        return [
            (b"set-cookie", f"{COOKIE}={value}{end}; HttpOnly".encode()),
            (b"set-cookie", f"{FLAG}={'1' if keep else ''}{end}".encode()),
        ]

    def _new_session(self, state: dict) -> list:
        body = f"{int(time.time()) + KEEP_S}.{secrets.token_hex(12)}"
        return self._cookies(f"{body}.{hmac.new(state['key'].encode(), body.encode(), hashlib.sha256).hexdigest()}", KEEP_S)

    async def _auth(self, scope, receive, send, what: str):
        method, state = scope["method"], self.state()
        if what == "me" and method == "GET":
            until = self._until(scope, state)
            return await self._answer(send, 200, {"signed_in": bool(until), "until": until or None})
        if what not in ("login", "logout", "change") or method != "POST":
            return await self._answer(send, 404, {"detail": "Not Found"})
        # A form on another website cannot send this type without asking first, so it cannot sign anybody out or in.
        if not self._header(scope, b"content-type").startswith("application/json"):
            return await self._answer(send, 415, {"detail": "Send JSON."})
        try:
            body = await asyncio.wait_for(self._json(receive), 10)
        except TimeoutError:
            body = None
        if body is None:
            return await self._answer(send, 400, {"detail": "That request could not be read."}, [(b"connection", b"close")])
        state = self.state()  # read again: the password may have changed while the body was held back
        if state is None:
            return await self._answer(send, 503, {"detail": "The sign-in is not set up on the server."})
        if what == "logout":
            if body.get("everywhere"):
                if not self._until(scope, state):
                    return await self._answer(send, 401, {"detail": "Sign in first."}, [(b"x-login", b"needed")])
                self._save({**state, "key": secrets.token_hex(32)})
                self._log("signed out everywhere", scope)
            return await self._answer(send, 200, {"ok": True}, self._cookies("", 0))
        if what == "change" and not self._until(scope, state):
            return await self._answer(send, 401, {"detail": "Sign in first."}, [(b"x-login", b"needed")])

        given = body.get("password")
        if not isinstance(given, str) or not given:
            return await self._answer(send, 400, {"detail": "Type the password."})
        caller, now = self._caller(scope), time.monotonic()
        for who in [w for w, tries in self._wrong.items() if not tries or now - tries[-1] > WINDOW_S]:
            del self._wrong[who]
        for tries in self._wrong.values():
            while tries and now - tries[0] > WINDOW_S:
                tries.popleft()
        peer = caller.split(" ")[0] + " "
        same = sum(len(tries) for who, tries in self._wrong.items() if who.startswith(peer))
        if len(self._wrong.get(caller, ())) >= PER_CALLER or same >= PER_PEER:
            return await self._answer(send, 429, {"detail": "Too many wrong tries. Wait 10 minutes, then try again."})
        if self._waiting >= WAITING:
            return await self._answer(send, 503, {"detail": "The server is busy. Try again in a few seconds."})
        # Counted before the check, so that many tries at once cannot slip past the limit.
        mine = self._wrong.setdefault(caller, deque())
        mine.append(now)
        self._waiting += 1
        try:
            async with self._busy:
                found = await asyncio.to_thread(hashlib.scrypt, given.encode()[:1024], salt=bytes.fromhex(state["salt"]), **SCRYPT)
        finally:
            self._waiting -= 1
        if not hmac.compare_digest(found.hex(), state["hash"]):
            self._log("wrong password", scope)
            return await self._answer(send, 401, {"detail": "Wrong password."})
        if now in mine:
            mine.remove(now)
        fresh = None
        if what == "change":
            new = body.get("new")
            if not isinstance(new, str) or not MIN_LENGTH <= len(new) <= 200:
                return await self._answer(send, 400, {"detail": f"The new password needs at least {MIN_LENGTH} characters, at most 200."})
            fresh = await asyncio.to_thread(make_state, new)
        if self.state() != state:  # changed by somebody else while this request waited for its check
            return await self._answer(send, 409, {"detail": "The sign-in was just changed. Try again."})
        if fresh:
            state = {**fresh, "enabled": state.get("enabled", True)}
            self._save(state)
            self._log("password changed", scope)
        else:
            self._log("signed in", scope)
        return await self._answer(send, 200, {"ok": True}, self._new_session(state))

    @staticmethod
    async def _json(receive) -> dict | None:
        raw = b""
        while True:
            part = await receive()
            if part["type"] != "http.request":
                return None
            raw += part.get("body", b"")
            if len(raw) > 4096:
                return None
            if not part.get("more_body"):
                break
        try:
            data = json.loads(raw or b"{}")
            json.dumps(data, ensure_ascii=False).encode()  # half a character pair could not be hashed
        except (ValueError, RecursionError):
            return None
        return data if isinstance(data, dict) else None

    def _log(self, what: str, scope) -> None:
        line = {"at": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() + 19800)), "what": what, "from": self._caller(scope),
                "with": self._header(scope, b"user-agent")[:140]}
        logger.warning("app login: %s", json.dumps(line))
        try:
            log = self.file.with_name(".app_login_log.jsonl")
            if log.exists() and log.stat().st_size > 400_000:
                os.replace(log, log.with_name(log.name + ".old"))
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps(line) + "\n")
        except OSError:
            pass
