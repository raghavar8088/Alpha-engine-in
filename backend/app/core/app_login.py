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

Who uses the app is kept too: one row for each visit of a signed-in device, with its browser, address, city, time, the
pages it opened, the parts of the app it read and whatever it sent (.app_login_visits.json). The owner's own devices see
the list on /login. A sign-in that turns up in another browser, in another country or without the website is marked there.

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
from collections import Counter, deque
from functools import lru_cache
from itertools import chain
from pathlib import Path
from urllib.parse import unquote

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
VISITS = 500  # rows on the disk
PAUSE_S = 15 * 60  # a pause this long ends a visit
SAVE_S = 30  # a visit that goes on is written this often
# Amazon's networks in Mumbai (ip-ranges.json, 30 Dec 2026), where the website's functions run. A caller from elsewhere only says that it is the website.
WEBSITE = [ipaddress.ip_network(net) for net in (
    "3.6.0.0/15", "3.108.0.0/14", "13.126.0.0/15", "13.162.0.0/16", "13.200.0.0/13", "13.232.0.0/14", "15.206.0.0/15", "15.252.0.0/16",
    "16.4.0.0/16", "35.154.0.0/16", "43.204.0.0/15", "52.66.0.0/16", "56.244.0.0/16", "65.0.0.0/14")]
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


@lru_cache(1000)
def from_website(address: str) -> bool:
    try:
        return any(ipaddress.ip_address(address) in net for net in WEBSITE)
    except ValueError:
        return False


def browser_kind(text: str) -> tuple[str, str]:
    """The browser and its system without versions. A phone that asks for the desktop site says Linux instead of Android,
    so the two count as one."""
    name = next((n for n in ("Edg/", "OPR/", "SamsungBrowser/", "Firefox/", "Chrome/", "Safari/") if n in text), text[:20])
    return name, next((n for n in ("Windows", "iPhone", "iPad", "Mac OS") if n in text), "Linux")


def short(text: str) -> str:
    """A name for a sign-in or a key that opens nothing."""
    return hashlib.sha256(text.encode()).hexdigest()[:12]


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
        self.visits_file = self.file.with_name(".app_login_visits.json")
        self.own = _own_networks()
        self._state: dict | None = None
        self._stamp = None
        self._looked = 0.0
        self._tries: dict[str, dict] = {}
        self._tries_stamp = None
        self._noted: deque = deque(maxlen=20)
        self._visits: list[dict] | None = None  # oldest first; read from the disk once
        self._running: dict[tuple, dict] = {}  # sign-in, browser and device: the row of the visit that goes on
        self._visits_saved = 0.0
        self._visits_failed = False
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
            f.write(json.dumps(data))  # in one go: many times faster than json.dump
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
        mark, noted = self._mark(scope, self.state()), time.monotonic()

        async def out(message):
            nonlocal ended, whole, noted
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
            if not whole and time.monotonic() - noted > 60:  # a stream that stays open is a visit that goes on
                noted = time.monotonic()
                self._seen(scope)
            await send(message)

        return out

    def _past_the_website(self, scope) -> bool:
        """With "website_only" in the private file nobody from the internet reaches the server past the website, not even to sign in."""
        return bool((self.state() or {}).get("website_only")) and not self._is_own(scope) and not from_website((scope.get("client") or ("", 0))[0])

    # ── the layer ──
    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        if self._past_the_website(scope):
            if scope["type"] == "websocket":
                await receive()
                return await send({"type": "websocket.close", "code": 4401, "reason": "use the website"})
            return await self._answer(send, 404, {"detail": "Not Found"})
        path = scope.get("path") or ""
        if scope["type"] == "http" and path.startswith("/api/auth/"):
            return await self._auth(scope, receive, send, path[len("/api/auth/") :])
        if self._is_own(scope):
            return await self.app(scope, receive, send)
        if self._may(scope):
            self._seen(scope)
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

    def _new_session(self, scope, state: dict) -> list:
        body, device = f"{int(time.time()) + KEEP_S}.{secrets.token_hex(12)}", self._device(scope, state)
        self._seen(scope, body)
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
            self._seen(scope)
            if state and not until:
                _, ask, _, left = self._ask(scope, state)
                page = {"ask": ask, "left": left, **({"salt": state["questions"]["salt"]} if ask == "questions" else {})}
            return await self._answer(send, 200, {"signed_in": bool(until), "until": until or None, **page}, self._mark(scope, state))
        if method == "GET" and what == "log":
            if not self._until(scope, state):
                return await self._sign_in_first(send)
            self._seen(scope)
            return await self._answer(send, 200, self._list(scope, state), self._mark(scope, state))
        if what not in ("invite", "code", "questions", "login", "logout", "change", "device") or method != "POST":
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

        if what == "device":
            if not self._may(scope):
                return await self._sign_in_first(send)
            self._seen(scope, says=body)
            return await self._answer(send, 200, {"ok": True})
        if what == "logout":
            self._seen(scope, out=True)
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
        return await self._answer(send, 200, {"ok": True}, self._new_session(scope, state))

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

    # ── who is using the app ──
    def _rows(self) -> list[dict]:
        if self._visits is None:
            self._visits = []
            kinds = {"id": str, "key": str, "device": str, "with": str, "until": int, "first": int, "last": int, "calls": int, "says": dict,
                     **dict.fromkeys(("spots", "pages", "read", "sent", "odd"), list)}

            def sound(row) -> bool:  # one odd row would break the page that shows them all
                if not isinstance(row, dict) or not all(isinstance(row.get(k), kind) for k, kind in kinds.items()):
                    return False
                spots = chain(*(spot if isinstance(spot, list) and len(spot) == 4 else [None] for spot in row["spots"]))
                return all(isinstance(text, str) for text in (*spots, *row["pages"], *row["read"], *row["sent"], *row["odd"], *row["says"].values()))

            try:
                self._visits = [row for row in json.loads(self.visits_file.read_text(encoding="utf-8")) if sound(row)][-VISITS:]
            except FileNotFoundError:
                pass
            except (OSError, ValueError, TypeError, RecursionError) as e:
                logger.warning("app login: the visits could not be read, a new list starts: %s", e)
                try:
                    os.replace(self.visits_file, self.visits_file.with_name(self.visits_file.name + ".broken"))
                except OSError:
                    pass
        return self._visits

    def _seen(self, scope, session: str = "", says: dict | None = None, out: bool = False) -> None:
        """Notes that a signed-in device is here and what it asks for. Whatever goes wrong in it, the call itself goes on."""
        try:
            state = self.state()
            session = session or self._session(scope, state)
            if not session:
                return
            now, key = int(time.time()), (session, self._header(scope, b"user-agent")[:200], self._device(scope, state))
            row = self._running.get(key)
            if not row or now - row["last"] > PAUSE_S or ("out" in row and not out):
                if self._is_own(scope):  # a job or a test on this machine is nobody's visit
                    return
                row = self._begin(scope, state, key, now)
            row["last"], row["calls"] = now, row["calls"] + 1
            (peer, named), website = self._named(scope), self._header(scope, b"x-vercel-id")
            website, spot = website and from_website(peer), [peer, "", "", ""]
            if website:  # it says where the caller is; a browser sends these cookies nowhere else
                spot = [text[:45] for text in (named, unquote(self._header(scope, b"x-vercel-ip-city")[:120]), self._header(scope, b"x-vercel-ip-country"), self._header(scope, b"x-vercel-ip-as-number"))]
            if spot not in row["spots"]:
                home = next((old[2] for other in self._rows() if other["id"] == row["id"] for old in other["spots"] if old[2]), "")
                why = [] if website else ["direct"]
                if spot[2] and home and spot[2] != home:
                    why.append("country")
                row["odd"] = sorted({*row["odd"], *why})
                row["spots"] = [*row["spots"][:1], *row["spots"][1:][-6:], spot]  # the first one stays: it says where home is
            page = re.match(r"https?://[^/?#]{1,100}(/[\w./-]{0,60})(?:[?#]|$)", self._header(scope, b"referer")[:300], re.ASCII)
            if page and page[1] not in row["pages"] and len(row["pages"]) < 15:
                row["pages"].append(page[1])
            method, path = scope.get("method") or "GET", (scope.get("path") or "")[:200]
            if not path.startswith("/api/auth/"):
                part = re.sub(r"[^\w.-]", "", path.removeprefix("/api").strip("/").split("/")[0], flags=re.ASCII)[:40]
                if part and part not in row["read"] and len(row["read"]) < 30:
                    row["read"].append(part)
                sent = re.sub(r"[^\w /.:-]", "", f"{method} {path}", flags=re.ASCII)[:120]
                if method not in ("GET", "HEAD", "OPTIONS") and sent not in row["sent"]:  # of very many the first and the last ones stay
                    row["sent"] = [*row["sent"][:15], *row["sent"][15:][-14:], sent]
            if says:
                row["says"] = {k: re.sub(r"[^\w .,()+-]", "", str(says.get(k) or "")[:200], flags=re.ASCII)[:40] for k in ("model", "system", "platform", "screen", "touch")}
            if out:
                for other in self._rows():
                    if other["id"] == row["id"]:
                        other["out"] = now
            if row["calls"] == 1 or says or out or time.monotonic() - self._visits_saved > SAVE_S:
                self._visits_saved = time.monotonic()
                self._write(self.visits_file, self._rows())
        except Exception as e:
            if not self._visits_failed:
                logger.warning("app login: a visit was not noted (said once): %r", e)
            self._visits_failed = True

    def _begin(self, scope, state: dict, key: tuple, now: int) -> dict:
        """The row of a visit: the one from before a restart, or a new one."""
        session, browser, device = key
        rows, mine = self._rows(), short(session)
        before = [row for row in rows if row["id"] == mine]
        same = next((row for row in reversed(before) if row["with"] == browser and row["device"] == device), None)
        if len(self._running) > 200:
            self._running.clear()
        if same and now - same["last"] <= PAUSE_S and "out" not in same:
            row = same
        elif sum(row["first"] > now - 3600 for row in before) >= 10:  # one sign-in with a new browser name for every call
            row = before[-1]
            row["odd"] = sorted({*row["odd"], "browser", *(["signed out"] if row.pop("out", None) else [])})
        else:
            odd, names = [], {browser, *(row["with"] for row in before if row["last"] > now - 3600)}
            if before and (browser_kind(before[0]["with"]) != browser_kind(browser) or len(names) > 3):
                odd.append("browser")
            if not device and any(row["device"] for row in before):
                odd.append("device")
            if any("out" in row for row in before):
                odd.append("signed out")
            row = {"id": mine, "key": short(state["key"]), "until": int(session.split(".")[0]), "device": device, "with": browser,
                   "peer": self._named(scope)[0], "tls": self._header(scope, b"x-vercel-ja4-digest")[:40], "spots": [], "pages": [],
                   "read": [], "sent": [], "says": {}, "odd": odd, "first": now, "last": now, "calls": 0}
            rows.append(row)
            while len(rows) > VISITS:  # the sign-in with the most rows gives one up, so that none can push out the others
                most = Counter(old["id"] for old in rows).most_common(1)[0][0]
                theirs = [i for i, old in enumerate(rows) if old["id"] == most and old is not row]
                gone = rows.pop(min(theirs[1:] or theirs, key=lambda i: rows[i]["last"]))  # its first row stays: it says which browser signed in
                self._running = {k: old for k, old in self._running.items() if old is not gone}
        self._running[key] = row
        return row

    def _using(self, scope, state: dict) -> dict:
        """The devices that are signed in now, this one first, and the last visits, newest first."""
        def which(row: dict) -> tuple:  # a copy of a sign-in in another browser is a device of its own
            return row["id"], row["device"], browser_kind(row["with"])

        rows, names, key = self._rows(), state.get("devices") or {}, short(state["key"])
        here = which({"id": short(self._session(scope, state)), "device": self._device(scope, state), "with": self._header(scope, b"user-agent")[:200]})

        def told(row: dict) -> dict:
            return {**{k: row[k] for k in ("with", "spots", "pages", "read", "sent", "says", "odd", "first", "last", "calls")}, "name": names.get(row["device"], ""), "here": which(row) == here}

        newest = {which(row): row for row in sorted(rows, key=lambda row: row["last"])}.values()
        inside = [row for row in newest if row["key"] == key and row["until"] > time.time() and not row.get("out")]
        shown = sorted(reversed(rows), key=lambda row: -row["last"])[:80]
        return {
            "devices": [{**told(row), "since": row["until"] - KEEP_S} for row in sorted(inside, key=lambda row: (which(row) != here, -row["last"]))],
            "visits": [told(row) for row in shown],
            "kept_since": None if not rows else shown[-1]["last"] if len(rows) > len(shown) else min(row["first"] for row in rows),
        }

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
        """For the owner's own devices: who uses the app, the last sign-ins and tries. Any other signed-in device learns that it is none of them."""
        using, own = {}, bool(self._device(scope, state))
        try:
            using = self._using(scope, state) if own else {}
        except Exception as e:  # the page can still show the rest
            logger.warning("app login: no list of visits: %r", e)
        return {
            **using,
            "rows": self._last(15, 25) if own else [],
            "blocked": sum(max(t.get("questions", 0), t.get("password", 0)) >= TRIES for t in self.tries().values()),
            "closed": not state.get("questions"),
            "codes": True,  # tells the page that this server knows /api/auth/invite
            "own_device": own,
        }
