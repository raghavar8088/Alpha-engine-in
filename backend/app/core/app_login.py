"""App login: one password for the whole app. A device that is not known needs a code and two answers first.

Calls from the server itself (its own jobs and the containers beside this one) pass as before. Every other call needs the
signed cookie that POST /api/auth/login sets after the right password. This is plain ASGI and the outermost layer, so it
also covers the websocket routes, /docs and the response cache, and it never buffers a stream.

The owner's own devices carry a second signed cookie and are asked for the password only. Every other device starts with a
code (POST /api/auth/code) that only an own device can show (POST /api/auth/invite): good for ten minutes and for one
device. Then it answers two questions (POST /api/auth/questions). The browser turns both answers into one slow fingerprint
and sends only that, so the answers never reach this server. The password comes last. Five wrong answers in a step block
the device until an own one makes a new code. Without a code nobody gets as far as an answer, so nothing depends on a
caller's address, which can be changed or made up for every try.

Neither the password nor the answers are stored. A private file beside this container's other private files holds the
password's scrypt hash, a hash of the fingerprint and the keys that sign the cookies; it is not part of the repository.
No file, or one that cannot be read: outside calls are refused, and the server's own calls still pass. A change to the
file counts within a second, without a restart.
"""

import asyncio
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import re
import secrets
import socket
import time
from collections import deque
from pathlib import Path

logger = logging.getLogger("app_login")

FILE = Path(os.environ.get("APP_LOGIN_FILE") or Path(__file__).resolve().parents[2] / ".app_login.json")
COOKIE = "ta_session"  # signed, HttpOnly
FLAG = "ta_in"  # readable by the page: only says "try the app first, not the sign-in form"
DEVICE = "ta_device"  # signed, HttpOnly: one of the owner's devices
STEP = "ta_step"  # signed, HttpOnly: what a new device has passed so far
KEEP_S = 30 * 24 * 3600
DEVICE_S = 400 * 24 * 3600  # the longest a browser keeps a cookie
INSIDE = ("signed in", "password changed", "signed out everywhere", "made a code for a new device", "right code for a new device")
STEP_S = 600
MIN_LENGTH = 10
TRIES = 5  # wrong answers of one device in one step
LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # of a code, none that looks like another; eight are too many to guess in ten minutes
WAITING = 20  # password checks in the queue; more are told to come back, so a flood never fills the memory
SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}
SHUT = {
    "blocked": "This device is blocked.",
    "closed": "New devices cannot sign in at the moment.",
}


def fingerprint(birth: str, pan: str, salt: str) -> str:
    """What the browser makes of the two answers (frontend/app/login/Questions.tsx), DDMMYYYY and capital letters."""
    return hashlib.pbkdf2_hmac("sha256", f"{birth}|{pan}".encode(), salt.encode(), 600_000).hex()


def new_password(password: str) -> dict:
    """The part of the private file that belongs to the password. A new signing key, so every older sign-in ends."""
    salt = secrets.token_bytes(16)
    return {
        "salt": salt.hex(),
        "password_hash": hashlib.scrypt(password.encode(), salt=salt, **SCRYPT).hex(),
        "key": secrets.token_hex(32),
        "changed_at": int(time.time()),
    }


def new_questions(birth: str, pan: str) -> dict:
    """The part that belongs to the two questions. Made on the owner's computer, never on the server."""
    salt = secrets.token_hex(16)
    return {"questions": {"salt": salt, "hash": hashlib.sha256(bytes.fromhex(fingerprint(birth, pan, salt))).hexdigest()}}


def make_state(password: str, enabled: bool = True) -> dict:
    """The private file for a new start: no device is known and, without new_questions(), none can become a new one."""
    return {
        "enabled": enabled,
        "hash": "locked",  # only the version before this one reads it: going back to that one opens nothing
        **new_password(password),
        "device_key": secrets.token_hex(32),
        "devices": {},  # id: name
        "mark": {},  # the end of a sign-in (unix time): the id of the device that made it, which then gets its cookie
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
        self.log_file = self.file.with_name(".app_login_log.jsonl")
        self.tries_file = self.file.with_name(".app_login_tries.json")
        self.own = _own_networks()
        self._state: dict | None = None
        self._stamp = None
        self._looked = 0.0
        self._tries: dict[str, dict] = {}
        self._tries_stamp = None
        self._noted: deque = deque(maxlen=20)
        self._code = ("", 0.0)  # for one new device, and when it ends (unix time); a restart ends it too
        self._busy = asyncio.Semaphore(1)  # one at a time: the desks run on the same processors
        self._waiting = 0

    # ── the private files ──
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
                needed = ("salt", "password_hash", "key", "device_key")
                ok = isinstance(data, dict) and all(isinstance(data.get(k), str) and data[k] for k in needed)
                self._state = data if ok else None
                self._stamp = stamp
        except (OSError, ValueError):
            self._state, self._stamp = None, None
        return self._state

    @staticmethod
    def _write(file: Path, data: dict) -> None:
        part = file.with_name(file.name + ".new")
        fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(part, file)

    def _save(self, state: dict) -> None:
        self._write(self.file, state)
        self._looked = 0.0

    def tries(self) -> dict:
        """Wrong answers so far, by device. On the disk, so that a restart frees nobody; deleting the file frees everybody."""
        try:
            stat = self.tries_file.stat()
            stamp = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            stamp = None
        if stamp != self._tries_stamp:
            self._tries_stamp = stamp
            try:
                data = json.loads(self.tries_file.read_text(encoding="utf-8")) if stamp else {}
                if isinstance(data, dict):
                    self._tries = data
            except (OSError, ValueError):
                pass  # what is in memory still counts
        return self._tries

    def _keep_tries(self) -> None:
        try:
            self._write(self.tries_file, self._tries)
            stat = self.tries_file.stat()
            self._tries_stamp = (stat.st_mtime_ns, stat.st_size)
        except OSError as e:  # a full disk: the count in memory goes on
            logger.warning("app login: wrong answers not saved: %s", e)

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

    def _signed(self, scope, name: str, key: str) -> list[str]:
        """What the cookies of that name say, only those with the right signature."""
        said, start = [], f"{name}="
        # A browser sends a handful of cookies. A megabyte of them would hold up everything else in this process.
        parts = [part.strip() for part in self._header(scope, b"cookie").split(";", 40)]
        for value in [part[len(start) :] for part in parts if part.startswith(start)][:4]:
            body, _, sig = value.rpartition(".")
            good = hmac.new(key.encode(), body.encode(), hashlib.sha256).hexdigest()
            if hmac.compare_digest(good.encode(), sig.encode()):
                said.append(body)
        return said

    def _session(self, scope, state: dict | None) -> str:
        """This caller's sign-in: when it ends (unix time), a dot and a random part. "" without a valid one."""
        for body in self._signed(scope, COOKIE, state["key"]) if state else ():
            until = body.split(".")[0]
            if until.isdigit() and int(until) > time.time():
                return body
        return ""

    def _until(self, scope, state: dict | None) -> int:
        """When this caller's sign-in ends (unix time), 0 without a valid one."""
        return int(self._session(scope, state).split(".")[0] or 0)

    def _device(self, scope, state: dict | None) -> str:
        """The id of the owner's device that is calling, "" for every other one."""
        for body in self._signed(scope, DEVICE, state["device_key"]) if state else ():
            kind, _, device = body.partition(".")
            if kind == "device" and device in (state.get("devices") or {}):
                return device
        return ""

    def _passed(self, scope, state: dict) -> tuple[str, str]:
        """The last step a new device has passed in the last ten minutes, "code" or "answers", and the number it got then."""
        for body in self._signed(scope, STEP, state["device_key"]):
            kind, until, number = (body.split(".") + ["", ""])[:3]
            if kind in ("code", "answers") and until.isdigit() and int(until) > time.time():
                return kind, number
        return "", ""

    def _named(self, scope) -> tuple[str, str]:
        """The connecting address, which nobody can make up, and the one the website names behind it, which somebody
        calling the server directly can. For the list only."""
        peer = (scope.get("client") or ("?", 0))[0]
        named = self._header(scope, b"x-real-ip") or self._header(scope, b"x-forwarded-for").split(",", 1)[0]
        return peer, named.strip() or peer

    def _may(self, scope) -> bool:
        state = self.state()
        return bool(state) and (state.get("enabled") is False or self._until(scope, state) > 0)

    def _while_allowed(self, scope, send):
        """A stream or websocket that is already open ends too when its sign-in ends. An answer with a known length does
        not: the server has done the work, and a cut answer would look like a failure."""
        ended = whole = False
        mark = self._mark(scope, self.state())

        async def out(message):
            nonlocal ended, whole
            if ended:
                return
            if message["type"] == "http.response.start":
                whole = any(k.lower() == b"content-length" for k, _ in message.get("headers") or [])
                if mark:
                    message = {**message, "headers": [*(message.get("headers") or []), *mark]}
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
        return await self._sign_in_first(send)

    @staticmethod
    async def _answer(send, status: int, body: dict, more: list | None = None):
        raw = json.dumps(body).encode()
        headers = [(b"content-type", b"application/json"), (b"content-length", str(len(raw)).encode()), (b"cache-control", b"no-store")]
        await send({"type": "http.response.start", "status": status, "headers": headers + (more or [])})
        await send({"type": "http.response.body", "body": raw})

    async def _sign_in_first(self, send):
        await self._answer(send, 401, {"detail": "Sign in to use the app."}, [(b"x-login", b"needed")])

    # ── the cookies ──
    @staticmethod
    def _cookie(name: str, value: str, keep: int, hidden: bool = True) -> tuple[bytes, bytes]:
        return b"set-cookie", f"{name}={value}; Path=/; Max-Age={keep}; Secure; SameSite=Lax{'; HttpOnly' if hidden else ''}".encode()

    def _set(self, name: str, body: str, key: str, keep: int) -> tuple[bytes, bytes]:
        return self._cookie(name, f"{body}.{hmac.new(key.encode(), body.encode(), hashlib.sha256).hexdigest()}", keep)

    def _new_session(self, state: dict, device: str) -> list:
        body = f"{int(time.time()) + KEEP_S}.{secrets.token_hex(12)}"
        cookies = [self._set(COOKIE, body, state["key"], KEEP_S), self._cookie(FLAG, "1", KEEP_S, hidden=False), self._cookie(STEP, "", 0)]
        return cookies + ([self._set(DEVICE, f"device.{device}", state["device_key"], DEVICE_S)] if device else [])

    def _mark(self, scope, state: dict | None) -> list:
        """The owner's devices were signed in before the questions came: each gets its cookie with its next answer, once."""
        marks = (state or {}).get("mark") or {}
        device = marks.get(str(self._until(scope, state))) if marks else None
        if not device or device not in (state.get("devices") or {}):
            return []
        if self._device(scope, state) != device:
            return [self._set(DEVICE, f"device.{device}", state["device_key"], DEVICE_S)]
        try:  # the cookie has arrived: a copy of that sign-in gets none any more
            self._save({**state, "mark": {end: other for end, other in marks.items() if other != device}})
        except OSError:
            pass
        return []

    # ── the sign-in ──
    def _ask(self, scope, state: dict) -> tuple[str, str, str, int]:
        """Who is calling, what this caller has to answer now, the name a wrong answer counts under, how many are left."""
        device, (passed, number) = self._device(scope, state), self._passed(scope, state)
        who = device or f"new {number}"
        mine = self.tries().get(who) or {}
        if device and mine.get("own", 0) < TRIES:
            return who, "password", "own", TRIES - mine.get("own", 0)
        if not device and (not passed or number in (state.get("devices") or {})):
            return "", "code", "", TRIES
        # From here on: a new device that had the right code, or a known one that got the password wrong five times.
        if max(mine.get("questions", 0), mine.get("password", 0)) >= TRIES:
            return who, "blocked", "", 0
        if not state.get("questions"):
            return who, "closed", "", 0
        step = "password" if passed == "answers" else "questions"
        return who, step, step, TRIES - mine.get(step, 0)

    def _count(self, who: str, kind: str) -> None:
        mine = self.tries().setdefault(who, {})
        mine[kind] = mine.get(kind, 0) + 1
        self._keep_tries()

    async def _wrong(self, scope, state: dict, send, what: str):
        """After a wrong answer: notes it, says what comes next and how many tries are left."""
        self._log(what, scope)
        _, ask, _, left = self._ask(scope, state)
        if ask in SHUT:
            self._log(ask, scope)
            return await self._answer(send, 403, {"detail": f"That was wrong. {SHUT[ask]}", "ask": ask, "left": 0})
        if what == "wrong password" and ask == "questions":
            text = "Wrong password, five times. Now this device has to answer the two questions first."
        else:
            text = f"{what[0].upper()}{what[1:]}. {left} {'try' if left == 1 else 'tries'} left."
        return await self._answer(send, 401, {"detail": text, "ask": ask, "left": left})

    async def _auth(self, scope, receive, send, what: str):
        method, state = scope["method"], self.state()
        if method == "GET" and what == "me":
            until, page = self._until(scope, state), {}
            if state and not until:
                _, ask, _, left = self._ask(scope, state)
                page = {"ask": ask, "left": left, **({"salt": state["questions"]["salt"]} if ask == "questions" else {})}
            return await self._answer(send, 200, {"signed_in": bool(until), "until": until or None, **page}, self._mark(scope, state))
        if method == "GET" and what == "log":
            if not self._until(scope, state):
                return await self._sign_in_first(send)
            return await self._answer(send, 200, self._list(scope, state), self._mark(scope, state))
        if what not in ("invite", "code", "questions", "login", "logout", "change") or method != "POST":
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
        inside = self._until(scope, state)
        if not inside and (what in ("change", "invite") or (what == "logout" and body.get("everywhere"))):
            return await self._sign_in_first(send)

        if what == "logout":
            if body.get("everywhere"):
                self._save({**state, "key": secrets.token_hex(32)})
                self._log("signed out everywhere", scope)
            ended = [self._cookie(COOKIE, "", 0), self._cookie(FLAG, "", 0, hidden=False), self._cookie(STEP, "", 0)]
            return await self._answer(send, 200, {"ok": True}, ended)
        if what == "invite":
            if not self._device(scope, state):
                return await self._answer(send, 403, {"detail": "This is possible only on one of your own devices."})
            self._tries = {}  # whoever is blocked may try again, with this code
            self._keep_tries()
            code = "".join(secrets.choice(LETTERS) for _ in range(8))
            self._code = (code, time.time() + STEP_S)
            self._log("made a code for a new device", scope)
            return await self._answer(send, 200, {"ok": True, "code": f"{code[:4]}-{code[4:]}"})

        who, ask, kind, left = self._ask(scope, state)
        if what == "change":  # by device or sign-in: the address could be made up anew for every guess
            device = self._device(scope, state)
            who, kind = (device, "own") if device else (f"sign-in {self._session(scope, state)}"[:60], "password")
            if (self.tries().get(who) or {}).get(kind, 0) >= TRIES:
                return await self._answer(send, 403, {"detail": "Too many wrong tries on this device."})
        elif ask in SHUT:
            self._note(f"tried again, {ask}", scope)
            return await self._answer(send, 403, {"detail": SHUT[ask], "ask": ask, "left": 0})
        elif what == "code" and ask == "code":
            given = re.sub("[^A-Z0-9]", "", str(body.get("code")).upper())
            code, until = self._code
            if not code or time.time() > until or not hmac.compare_digest(given, code):
                self._note("wrong code for a new device", scope)
                return await self._answer(send, 401, {"detail": "That code is wrong or too old. Your own device can make a new one.", "ask": ask, "left": left})
            self._code = ("", 0.0)
            self._log("right code for a new device", scope)
            step = self._set(STEP, f"code.{int(time.time()) + STEP_S}.{secrets.token_hex(8)}", state["device_key"], STEP_S)
            return await self._answer(send, 200, {"ok": True, "ask": "questions", "left": TRIES}, [step])
        elif ask == "code":
            self._note("no code for a new device, refused", scope)
            return await self._answer(send, 403, {"detail": "First the code from one of your own devices.", "ask": ask, "left": left})
        elif what == "code" or (what == "questions" and ask == "password"):
            return await self._answer(send, 200, {"ok": True, "ask": ask, "left": left})
        elif what == "questions":
            given = body.get("proof")
            if not isinstance(given, str) or not re.fullmatch("[0-9a-f]{64}", given):
                return await self._answer(send, 400, {"detail": "Type the date of birth and the PAN number."})
            if not hmac.compare_digest(hashlib.sha256(bytes.fromhex(given)).hexdigest(), state["questions"]["hash"]):
                self._count(who, kind)
                return await self._wrong(scope, state, send, "wrong date of birth or PAN number")
            self._log("date of birth and PAN number right", scope)
            number = self._passed(scope, state)[1] or who  # of an own device its id, which takes nobody else any further
            step = self._set(STEP, f"answers.{int(time.time()) + STEP_S}.{number}", state["device_key"], STEP_S)
            left = TRIES - (self.tries().get(who) or {}).get("password", 0)
            return await self._answer(send, 200, {"ok": True, "ask": "password", "left": left}, [step])
        elif ask == "questions":
            self._note("password without the two questions, refused", scope)
            return await self._answer(send, 403, {"detail": "First the date of birth and the PAN number.", "ask": ask, "left": left})

        given = body.get("password")
        if not isinstance(given, str) or not given:
            return await self._answer(send, 400, {"detail": "Type the password."})
        if self._waiting >= WAITING:
            return await self._answer(send, 503, {"detail": "The server is busy. Try again in a few seconds."})
        self._count(who, kind)  # before the check, so that many tries at once cannot slip past the limit
        self._waiting += 1
        try:
            async with self._busy:
                found = await asyncio.to_thread(hashlib.scrypt, given.encode()[:1024], salt=bytes.fromhex(state["salt"]), **SCRYPT)
        finally:
            self._waiting -= 1
        if not hmac.compare_digest(found.hex(), state["password_hash"]):
            if what == "change":
                self._log("wrong password", scope)
                return await self._answer(send, 401, {"detail": "Wrong password."})
            return await self._wrong(scope, state, send, "wrong password")
        self.tries().pop(who, None)
        self._keep_tries()
        fresh = None
        if what == "change":
            new = body.get("new")
            if not isinstance(new, str) or not MIN_LENGTH <= len(new) <= 200:
                return await self._answer(send, 400, {"detail": f"The new password needs at least {MIN_LENGTH} characters, at most 200."})
            fresh = await asyncio.to_thread(new_password, new)
        if self.state() != state:  # changed by somebody else while this request waited for its check
            return await self._answer(send, 409, {"detail": "The sign-in was just changed. Try again."})
        if fresh:
            state = {**state, **fresh}
            self._save(state)
        self._log("password changed" if fresh else "signed in", scope)
        return await self._answer(send, 200, {"ok": True}, self._new_session(state, self._device(scope, state)))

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

    # ── the list ──
    def _log(self, what: str, scope) -> None:
        state = self.state()
        line = {"at": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() + 19800)), "what": what,
                "device": ((state or {}).get("devices") or {}).get(self._device(scope, state), ""),
                "from": " ".join(self._named(scope))[:100], "with": self._header(scope, b"user-agent")[:140]}
        logger.warning("app login: %s", json.dumps(line))
        try:
            if self.log_file.exists() and self.log_file.stat().st_size > 400_000:  # a new file starts with the last sign-ins and tries of the full one
                fresh = self.log_file.with_name(self.log_file.name + ".new")
                fresh.write_text("".join(json.dumps(row) + "\n" for row in reversed(self._last(200, 50))), encoding="utf-8")
                os.replace(self.log_file, self.log_file.with_name(self.log_file.name + ".old"))
                os.replace(fresh, self.log_file)
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(line) + "\n")
        except OSError:
            pass

    def _note(self, what: str, scope) -> None:
        """A line for a call that was refused without a check: at most twenty in an hour, so that nobody floods the list."""
        now = time.monotonic()
        if len(self._noted) < self._noted.maxlen or now - self._noted[0] > 3600:
            self._noted.append(now)
            self._log(what, scope)

    def _last(self, inside: int, others: int) -> list:
        """The last sign-ins and the last tries, newest first. Each kind has its own places, so that a stranger's tries never push out a sign-in."""
        try:
            lines = self.log_file.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []
        rows, room = [], {True: inside, False: others}
        for line in reversed(lines):
            try:
                row = json.loads(line)
                kind = row["what"] in INSIDE
            except (ValueError, KeyError, TypeError):
                continue
            if room[kind]:
                room[kind] -= 1
                rows.append(row)
            if not any(room.values()):
                break
        return rows

    def _list(self, scope, state: dict) -> dict:
        """For a signed-in device: the last sign-ins and tries, and what is blocked."""
        return {
            "rows": self._last(15, 25),
            "blocked": sum(max(t.get("questions", 0), t.get("password", 0)) >= TRIES for t in self.tries().values()),
            "closed": not state.get("questions"),
            "codes": True,  # tells the page that this server knows /api/auth/invite
            "own_device": bool(self._device(scope, state)),
        }
