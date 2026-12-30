"""The app login layer: who passes, who is refused, the code for a new device, the two questions, the password, the block.
Run: python backend/tests/app_login/verify_app_login.py [part ...] (needs starlette and httpx, no network; without a part: all of them)."""
import asyncio, hashlib, hmac, importlib.util, json, os, re, socket, sys, tempfile, time
from collections import Counter
from pathlib import Path

here = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("app_login", os.environ.get("APP_LOGIN_CODE") or here.parents[1] / "app" / "core" / "app_login.py")
al = importlib.util.module_from_spec(spec); spec.loader.exec_module(al)

from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route, WebSocketRoute
from starlette.testclient import TestClient

seen = []
async def ok(request): seen.append(request.url.path); return JSONResponse({"ok": request.url.path})
async def stream(request):
    async def gen():
        for i in range(3): yield f"data: {i}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")
async def ws(websocket): await websocket.accept(); await websocket.send_text("hello"); await websocket.close()

_name = socket.gethostbyname
socket.gethostbyname = lambda h: "172.20.0.8"  # the address of the app's container on the server
OWN = al._own_networks(); socket.gethostbyname = _name
tmp = Path(tempfile.mkdtemp()); f = tmp / ".app_login.json"; tf = tmp / ".app_login_tries.json"; lf = tmp / ".app_login_log.jsonl"; vf = tmp / ".app_login_visits.json"
def app_for(file=f):
    a = Starlette(routes=[Route("/api/x", ok, methods=["GET", "POST"]), Route("/docs", ok), Route("/health", ok), Route("/api/stream", stream), WebSocketRoute("/ws/market-data", ws)])
    a.add_middleware(BaseHTTPMiddleware, dispatch=lambda r, n: n(r))
    layer = al.AppLoginMiddleware(a, file); layer.own = OWN; return layer
def client(layer, ip, cookies=None):
    async def from_ip(scope, receive, send):  # this version of the test client has a fixed caller address
        if scope["type"] in ("http", "websocket"): scope = {**scope, "client": (ip, 5000) if ip else None}
        await layer(scope, receive, send)
    c = TestClient(from_ip, base_url="https://app.test")
    for name, value in (cookies or {}).items(): c.cookies.set(name, value, domain="app.test", path="/")  # as if the server had set them
    return c

n = 0
def check(name, cond, extra=""):
    global n; n += 1
    print(("ok   " if cond else "FAIL ") + name, extra if not cond else "")
    if not cond: sys.exit(1)

PW, BIRTH, PAN = "correct horse 42 battery", "05091988", "ABCPD1234F"
STATE = {**al.make_state(PW), **al.new_questions(BIRTH, PAN), "devices": {"phone-1": "Phone (Firefox)", "laptop-1": "Laptop (Chrome)"}}
RIGHT = al.fingerprint(BIRTH, PAN, STATE["questions"]["salt"]); BAD = "0" * 64
K, D, now = STATE["key"], STATE["device_key"], int(time.time())
def put(state): f.write_text(json.dumps(state)); layer._looked = 0
def fresh_start(**more):
    global layer
    for x in (tf, lf, vf): x.unlink(missing_ok=True)
    layer = app_for(); put({**STATE, **more})
def post(c, what, **body): return c.post(f"/api/auth/{what}", json=body)
def proof(c, value=None): return post(c, "questions", proof=value or RIGHT)
def signed(key, body): return f"{body}.{hmac.new(key.encode(), body.encode(), hashlib.sha256).hexdigest()}"
def known(ip, device="phone-1"): return client(layer, ip, cookies={al.DEVICE: signed(D, f"device.{device}")})  # an own device, not signed in
def owner(device="laptop-1"):  # an own device, signed in
    return client(layer, "61.0.0.1", cookies={al.DEVICE: signed(D, f"device.{device}"), al.COOKIE: signed(json.loads(f.read_text())["key"], f"{now + 9999}.abc")})
def code(): return post(owner(), "invite").json()["code"]
def let_in(ip): c = client(layer, ip); assert post(c, "code", code=code()).status_code == 200; return c  # a new device with the right code
def answered(ip): c = let_in(ip); assert proof(c).status_code == 200; return c  # and the right answers
def enter(ip): c = answered(ip); assert post(c, "login", password=PW).status_code == 200; return c  # and the right password
def ask(c, **headers): return c.get("/api/auth/me", headers=headers).json().get("ask")
J = {"content-type": "application/json"}
layer = app_for()


def basics():
    """without a file, switched off, switched on"""
    out, own = client(layer, "52.66.1.2"), client(layer, "172.20.0.9")
    r = out.get("/api/x"); check("no file: an outside call is refused", r.status_code == 401 and r.headers["x-login"] == "needed")
    check("no file: the server's own call passes", own.get("/api/x").status_code == 200)
    check("no file: signing in is not possible", post(out, "login", password="x").status_code == proof(out).status_code == post(out, "code", code="x").status_code == 503)
    check("no file: me answers", out.get("/api/auth/me").json() == {"signed_in": False, "until": None})
    put({**STATE, "enabled": False}); check("switched off: outside calls pass as today", out.get("/api/x").status_code == 200)
    put(STATE)
    for p in ("/api/x", "/docs", "/health", "/api/stream", "/nothing"): check(f"on: outside {p} is refused", out.get(p).status_code == 401)
    check("on: an outside POST is refused before the route runs", out.post("/api/x", json={"a": 1}).status_code == 401 and seen.count("/api/x") == 2)
    for ip in ("172.20.0.1", "172.20.0.9", "127.0.0.1", "::ffff:172.20.0.9"): check(f"on: own caller {ip} passes", client(layer, ip).get("/api/x").status_code == 200)
    for ip in ("172.26.12.9", "10.0.0.5", "192.168.1.4", "::1.2.3.4", "testclient", ""): check(f"on: caller {ip!r} is refused", client(layer, ip).get("/api/x").status_code == 401)
    check("a made-up header does not help", out.get("/api/x", headers={"x-forwarded-for": "172.20.0.9", "x-real-ip": "127.0.0.1", "host": "localhost:8000"}).status_code == 401)
    try:
        with out.websocket_connect("/ws/market-data") as w: w.receive_text(); refused = False
    except Exception: refused = True
    check("on: an outside websocket is refused", refused)
    with own.websocket_connect("/ws/market-data") as w: check("on: the server's own websocket works", w.receive_text() == "hello")
    check("a form from another website is refused", all(out.post(f"/api/auth/{x}", data={"a": 1}).status_code == 415 for x in ("code", "questions", "login", "logout", "invite")))
    for name, junk in (("broken JSON", b"{"), ("too long a body", b"{" + b" " * 5000), ("a deep body", b"[" * 4090), ("half a character", b'{"password":"\\ud800"}'), ("half a character in a code", b'{"code":"\\ud800"}'), ("a list", b"[1]")):
        check(f"{name} is refused, not an error", all(out.post(f"/api/auth/{x}", content=junk, headers=J).status_code == 400 for x in ("login", "code")))
    for name, junk in (("cookie", b";" * 1_000_000), ("cookie", f"{al.COOKIE}=a.b; ".encode() * 60_000), ("cookie", b"a;" * 500_000), ("x-forwarded-for", b"," * 1_000_000)):
        sc = {"headers": [(name.encode(), junk)], "client": ("9.9.9.9", 1)}; t0 = time.perf_counter(); layer._ask(sc, layer.state()); layer._until(sc, layer.state()); layer._named(sc); t0 = time.perf_counter() - t0
        check(f"a megabyte of junk in {name} costs next to nothing", t0 < 0.1, t0)


def new_device():
    """the code, then the questions, then the password"""
    fresh_start(); out = client(layer, "52.66.1.2")
    me = out.get("/api/auth/me").json(); check("a new device is asked for the code and told nothing else", me == {"signed_in": False, "until": None, "ask": "code", "left": 5}, me)
    r = post(out, "login", password=PW); check("the right password alone is refused", r.status_code == 403 and r.json()["ask"] == "code" and "set-cookie" not in r.headers)
    r = proof(out); check("the right answers alone are refused", r.status_code == 403 and r.json()["ask"] == "code" and "set-cookie" not in r.headers)
    r = proof(out, BAD); check("wrong answers get the very same reply", r.status_code == 403 and r.json() == proof(out).json())
    none = post(out, "code", code="ABCDEFGH"); check("no code was made: every code is wrong", none.status_code == 401 and "set-cookie" not in none.headers)
    check("only an own device can make one", post(out, "invite").status_code == 401 and post(known("5.5.5.5"), "invite").status_code == 401)
    one = code(); check("a code looks like a code", re.fullmatch("[A-HJKMNP-Z2-9]{4}-[A-HJKMNP-Z2-9]{4}", one) is not None and one != code(), one)
    one = code(); wrong = post(out, "code", code="ABCDEFGH" if one != "ABCD-EFGH" else "ABCDEFGJ")
    check("a wrong code gets the same reply whether there is one or not", (wrong.status_code, wrong.json()) == (none.status_code, none.json()))
    for x in ("", None, 5, True, ["a"], {"a": 1}, "\u00e9\u0131\u00df", one[:-1], one + "A", "A" * 3000, one.replace("-", "0")): check(f"not the code: {str(x)[:14]!r}", post(out, "code", code=x).status_code == 401)
    check("no code at all", post(out, "code").status_code == 401 and post(out, "code", password=PW).status_code == 401)
    r = post(out, "code", code=f" {one[:3].lower()} {one[3:].lower()} "); check("the right code, small letters and spaces do not matter", r.status_code == 200 and r.json() == {"ok": True, "ask": "questions", "left": 5}, r.text)
    c = r.headers.get_list("set-cookie"); check("its cookie: hidden, ten minutes", len(c) == 1 and c[0].startswith(al.STEP + "=code.") and all(x in c[0] for x in ("HttpOnly", "Secure", "SameSite=Lax", "Max-Age=600")))
    check("a code works once", post(client(layer, "52.66.1.3"), "code", code=one).status_code == 401)
    old = code(); code(); check("a new code ends the one before", post(client(layer, "52.66.1.3"), "code", code=old).status_code == 401)
    late = code(); layer._code = (layer._code[0], time.time() - 1); check("a code ends after ten minutes", post(client(layer, "52.66.1.3"), "code", code=late).status_code == 401)
    late = code(); check("it says so itself", 598 < layer._code[1] - time.time() <= 600)
    check("the code opens nothing but the questions", out.get("/api/x").status_code == 401 and post(out, "invite").status_code == 401 and post(out, "login", password=PW).json()["ask"] == "questions")
    me = out.get("/api/auth/me").json(); check("then come the questions", me == {"signed_in": False, "until": None, "ask": "questions", "left": 5, "salt": STATE["questions"]["salt"]}, me)
    check("the code again: go on", post(out, "code", code="x").json() == {"ok": True, "ask": "questions", "left": 5})
    r = proof(out, BAD); check("a wrong answer", r.status_code == 401 and r.json()["ask"] == "questions" and r.json()["left"] == 4 and "set-cookie" not in r.headers, r.text)
    for x in ("", "xyz", "0" * 63, "0" * 65, "G" * 64, "0" * 64 + "\n", 5, None, ["a"], {"a": 1}): check(f"no fingerprint at all: {str(x)[:12]!r}", post(out, "questions", proof=x).status_code == 400)
    check("and that costs no try", out.get("/api/auth/me").json()["left"] == 4)
    r = proof(out); check("the right answers open the password step", r.status_code == 200 and r.json() == {"ok": True, "ask": "password", "left": 5})
    c = r.headers.get_list("set-cookie"); check("its cookie: hidden, ten minutes", len(c) == 1 and c[0].startswith(al.STEP + "=answers.") and all(x in c[0] for x in ("HttpOnly", "Secure", "SameSite=Lax", "Max-Age=600")))
    check("that opens nothing else", out.get("/api/x").status_code == 401 and ask(out) == "password")
    r = post(out, "login", password="wrong"); check("a wrong password", r.status_code == 401 and r.json()["left"] == 4 and "set-cookie" not in r.headers)
    check("no password", post(out, "login").status_code == post(out, "login", password=5).status_code == 400)
    r = post(out, "login", password=PW); cs = r.headers.get_list("set-cookie")
    check("the right password signs in", r.status_code == 200 and [x.split("=")[0] for x in cs] == [al.COOKIE, al.FLAG, al.STEP])
    check("cookie marks", "HttpOnly" in cs[0] and all("Secure" in x and "SameSite=Lax" in x for x in cs) and all("Max-Age=2592000" in x for x in cs[:2]) and "HttpOnly" not in cs[1] and "Max-Age=0" in cs[2])
    check("signing in clears the wrong tries", layer.tries() == {} and json.loads(tf.read_text()) == {})
    check("signed in: calls pass", out.get("/api/x").status_code == 200 and out.get("/docs").status_code == 200)
    check("signed in: a live stream passes whole", out.get("/api/stream").text.count("data:") == 3)
    with out.websocket_connect("/ws/market-data", headers={"cookie": f"{al.COOKIE}={out.cookies[al.COOKIE]}"}) as w: check("signed in: websocket passes", w.receive_text() == "hello")
    check("me: signed in for 30 days", abs(out.get("/api/auth/me").json()["until"] - time.time() - al.KEEP_S) < 5)
    check("a new device does not become one of the owner's own", al.DEVICE not in out.cookies and post(out, "invite").status_code == 403 and post(out, "logout").status_code == 200 and ask(out) == "code")
    text = lf.read_text(); check("the list has each step, no code, no answer, no password", all(x in text for x in ("made a code for a new device", "right code for a new device", "wrong code for a new device", "no code for a new device, refused", "date of birth and PAN number right", '"signed in"')) and not any(x in text for x in (one, one.replace("-", ""), old, late, PW, RIGHT)))


def cookies():
    """cookies nobody can make up"""
    fresh_start(); tok = enter("52.66.1.2").cookies[al.COOKIE]; body, _, sig = tok.rpartition(".")
    other = client(layer, "9.9.9.9")
    for name, t in (("another signature", body + "." + "0" * 64), ("a longer end date", str(int(body.split('.')[0]) + 9999) + "." + body.split('.')[1] + "." + sig), ("no signature", body), ("empty", ""), ("odd signs", "\u00e9.\u00e9.\u00e9")):
        check(f"a cookie with {name} is refused", other.get("/api/x", headers=[(b"cookie", f"{al.COOKIE}={t}".encode("latin-1"))]).status_code == 401)
    check("a cookie past its end is refused", other.get("/api/x", headers={"cookie": f"{al.COOKIE}={signed(K, f'{now - 5}.abc')}"}).status_code == 401)
    check("the cookie also works beside others", other.get("/api/x", headers={"cookie": f"a=b; {al.COOKIE}=bad.1.2; {al.COOKIE}={tok}; z=1"}).status_code == 200)
    def asked(name, value): return ask(other, cookie=f"{name}={value}")
    check("the step cookies: signed and in time", asked(al.STEP, signed(D, f"code.{now + 60}.a")) == "questions" and asked(al.STEP, signed(D, f"answers.{now + 60}.a")) == "password")
    for name, t in (("past its end", signed(D, f"answers.{now - 1}.a")), ("signed with the session's key", signed(K, f"answers.{now + 60}.a")), ("that is a device cookie", signed(D, "device.phone-1")), ("without a signature", f"answers.{now + 60}.a"), ("of the version before", signed(D, f"step.{now + 60}.a")), ("without a time", signed(D, "answers")), ("with an odd time", signed(D, "answers.x.a"))): check(f"a step cookie {name} is refused", asked(al.STEP, t) == "code")
    check("a device cookie: signed and listed", asked(al.DEVICE, signed(D, "device.phone-1")) == "password")
    for name, t in (("of a device that is not listed", signed(D, "device.nobody")), ("signed with the session's key", signed(K, "device.phone-1")), ("that is a step cookie", signed(D, f"answers.{now + 60}.a")), ("without a signature", "device.phone-1")): check(f"a device cookie {name} is refused", asked(al.DEVICE, t) == "code")
    check("a step or device cookie is no sign-in", all(other.get("/api/x", headers={"cookie": f"{al.COOKIE}={t}"}).status_code == 401 for t in (signed(D, f"code.{now + 60}.a"), signed(D, f"answers.{now + 60}.a"), signed(D, "device.phone-1"), signed(D, f"{now + 60}.a"))))


def limits():
    """five tries, then blocked; strangers can neither get in nor shut anybody out"""
    fresh_start(); s = let_in("3.3.3.3"); r = [proof(s, BAD) for _ in range(7)]
    check("questions: five tries, then blocked", [x.status_code for x in r] == [401] * 4 + [403] * 3 and [x.json()["left"] for x in r[:5]] == [4, 3, 2, 1, 0] and r[4].json()["ask"] == "blocked", [x.text for x in r])
    check("blocked: the right answers do not help any more", proof(s).status_code == 403 and post(s, "login", password=PW).status_code == 403 and ask(s) == "blocked")
    moved = client(layer, "4.4.4.4", cookies={al.STEP: s.cookies[al.STEP]}); check("blocked: another address or a made-up one does not help", ask(moved) == ask(moved, **{"x-real-ip": "1.2.3.4"}) == "blocked" and proof(moved).status_code == 403)
    layer2 = app_for(); check("blocked: a restart does not help", ask(client(layer2, "4.4.4.4", cookies={al.STEP: s.cookies[al.STEP]})) == "blocked")
    s = answered("3.3.3.4"); r = [s.post("/api/auth/login", json={"password": "no"}, headers={"x-real-ip": f"9.9.{i}.1"}) for i in range(7)]
    check("password: five tries, then blocked, with a new made-up address each", [x.status_code for x in r] == [401] * 4 + [403] * 3 and r[4].json()["ask"] == "blocked", [x.text for x in r])
    check("blocked: the right password does not help any more", post(s, "login", password=PW).status_code == 403)
    check("blocked: a new code from an own device does", owner().get("/api/auth/log").json()["blocked"] == 1 and bool(code()) and owner().get("/api/auth/log").json()["blocked"] == 0 and ask(s) == "password")
    s = answered("3.3.3.5"); [post(s, "login", password="no") for _ in range(3)]; again = client(layer, "3.3.3.5", cookies={al.STEP: s.cookies[al.STEP]}); [proof(again) for _ in range(3)]
    check("answering again brings no more passwords", again.get("/api/auth/me").json()["left"] == 2 and post(again, "code", code=code()).json()["ask"] == "password")
    fresh_start(); one = code(); before = lf.read_text().count("\n"); t0 = time.perf_counter()
    r = [client(layer, f"40.{i >> 8}.{i & 255}.1").post(f"/api/auth/{w}", json={"password": PW, "proof": RIGHT, "code": f"AAAA-{i:04d}"}, headers={"x-real-ip": f"9.{i >> 8}.{i & 255}.1"}).status_code for i in range(150) for w in ("code", "questions", "login")]
    check("450 calls of 150 strangers who know the answers and the password: nobody gets on", r == [401, 403, 403] * 150)
    check("they leave no count behind and at most twenty lines", layer.tries() == {} and lf.read_text().count("\n") - before <= 20)
    s = client(layer, "3.3.3.6"); check("and the owner's new device still gets in", post(s, "code", code=one).status_code == 200 and proof(s).status_code == 200 and post(s, "login", password=PW).status_code == 200)
    fresh_start(); tf.write_text(json.dumps({**{f"1.2.3.{i}": {"password": 1} for i in range(21)}, "closed by hand": {"password": 4}})); one = code()
    check("the count of the version before closes nothing here", post(client(layer, "3.3.3.7"), "code", code=one).status_code == 200)
    one = code(); again = app_for(); check("a restart ends a code", post(client(again, "3.3.3.8"), "code", code=one).status_code == 401)


def own_devices():
    """the owner's phone and laptop"""
    fresh_start(); p = known("30.0.0.2"); check("only the password", ask(p) == "password" and post(p, "login", password=PW).status_code == 200 and p.get("/api/x").status_code == 200)
    check("the list needs a sign-in", client(layer, "30.0.0.9").get("/api/auth/log").status_code == 401 and known("30.0.0.9").get("/api/auth/log").status_code == 401)
    j = p.get("/api/auth/log").json(); check("the list: newest first, which device", j["rows"][0]["device"] == "Phone (Firefox)" and j["rows"][0]["what"] == "signed in" and {k: v for k, v in j.items() if k not in ("rows", "devices", "visits", "kept_since")} == {"blocked": 0, "closed": False, "codes": True, "own_device": True}, j)
    guest = enter("50.0.0.1"); check("another signed-in device sees no list and makes no code", guest.get("/api/auth/log").json()["own_device"] is False and post(guest, "invite").status_code == 403)
    p = known("60.0.0.1"); r = [post(p, "login", password="no") for _ in range(5)]
    check("five wrong passwords, then the questions, no code", [x.json()["ask"] for x in r] == ["password"] * 4 + ["questions"] and [x.json()["left"] for x in r] == [4, 3, 2, 1, 5] and post(p, "login", password=PW).status_code == 403, [x.text for x in r])
    check("the questions, then the password again", proof(p).status_code == 200 and post(p, "login", password=PW).status_code == 200 and layer.tries() == {})
    p = known("60.0.0.1"); [post(p, "login", password="no") for _ in range(5)]; r = [proof(p, BAD).status_code for _ in range(5)]
    check("ten wrong answers block it too", r == [401] * 4 + [403] and ask(p) == "blocked")
    lap = known("60.0.0.1", "laptop-1"); check("the other own device is not touched and frees it", post(lap, "login", password=PW).status_code == 200 and post(lap, "invite").status_code == 200 and ask(p) == "password")
    code(); lf.unlink(); thief = known("66.0.0.1"); tried = [post(thief, "login", password="no").status_code for _ in range(5)]
    for _ in range(4):  # a copy of an own device's cookies, in the hands of somebody who knows both answers
        proof(thief); alone = client(layer, "66.0.0.2", cookies={al.STEP: thief.cookies[al.STEP]}) if al.STEP in thief.cookies else client(layer, "66.0.0.2")
        tried += [post(c, "login", password="no").status_code for c in (thief, alone) for _ in range(3)]
    check("a copy of an own device's cookies brings ten passwords, not more", lf.read_text().count('"wrong password"') == 10 and ask(alone) == "code" and ask(thief) == "blocked" and 200 not in tried, tried)
    [post(lap, "login", password=PW) for _ in range(3)]; stranger = {"headers": [(b"user-agent", b"x" * 140)], "client": ("1.1.1.1", 1)}; turned = 0
    for _ in range(3):  # somebody fills the list file three times over
        with open(lf, "a", encoding="utf-8") as f: f.write((json.dumps({"at": "2026-12-30 00:00:00", "what": "wrong password", "device": "", "from": "1.1.1.1", "with": "x" * 140}) + "\n") * 1900)
        big = lf.stat().st_size; layer._log("wrong password", stranger); turned += big > 400_000 and lf.stat().st_size < 100_000
    now_rows = lap.get("/api/auth/log").json()["rows"]; check("a full list file never pushes a sign-in out of the list", turned == 3 and sum(x["what"] == "signed in" for x in now_rows) == 3 and sum(x["what"] == "wrong password" for x in now_rows) == 25 and now_rows[0]["what"] == "wrong password", turned)
    put({**STATE, "devices": {"laptop-1": "Laptop (Chrome)"}}); check("a device taken off the list is a new one", ask(known("60.0.0.1")) == "code" and ask(lap) is None)
    for i in range(40): layer._log("wrong password", {"headers": [], "client": ("1.1.1.1", 1)})
    j = lap.get("/api/auth/log").json()["rows"]; check("many wrong tries never hide the sign-ins", len(j) <= 40 and sum(x["what"] == "signed in" for x in j) >= 3 and sum(x["what"] == "wrong password" for x in j) == 25)


FOX, DROID = "Mozilla/5.0 (X11; Linux x86_64; rv:162.0) Gecko/20100101 Firefox/162.0", "Mozilla/5.0 (Android 16; Mobile; rv:162.0) Gecko/162.0 Firefox/162.0"
WIN = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"
def web(c, **more):  # as the website hands a call on
    c.headers.update({"x-vercel-id": "bom1::a", "x-real-ip": "203.0.113.2", "x-vercel-ip-city": "New%20Delhi", "x-vercel-ip-country": "IN", "x-vercel-ip-as-number": "55836", "user-agent": FOX, "referer": "https://app.test/premium-strategies?private=1", **{k.replace("_", "-"): v for k, v in more.items()}}); return c
def listed(c): return c.get("/api/auth/log").json()
def copied(c, *leave, **more): return web(client(layer, "3.109.9.9", cookies={k: v for k, v in c.cookies.items() if k not in leave}), **more)  # somebody else with a copy of its cookies


def visits():
    """who uses the app: one row for each visit"""
    fresh_start(); web(client(layer, "3.108.1.1")).get("/api/x"); known("3.108.1.1").get("/api/x"); check("a refused call is no visit", layer._rows() == [] and not vf.exists())
    p = web(known("3.108.1.1")); post(p, "login", password=PW); j = listed(p); d = j["devices"][0]
    check("signing in begins a visit: device, browser, address, place, page", len(j["devices"]) == len(j["visits"]) == 1 and d["name"] == "Phone (Firefox)" and d["here"] and d["with"] == FOX and d["spots"] == [["203.0.113.2", "New Delhi", "IN", "55836"]] and d["pages"] == ["/premium-strategies"] and d["odd"] == d["read"] == d["sent"] == [] and d["calls"] == 2, d)
    check("since when it is signed in", abs(d["since"] - time.time()) < 5 and abs(d["first"] - time.time()) < 5 and abs(j["kept_since"] - time.time()) < 5)
    for page in ("https://app.test/delta-live#x", "https://app.test/delta-live", "https://app.test/<script>", "https://app.test/" + "a" * 200, "no address", ""): p.get("/api/x", headers={"referer": page})
    p.get("/api/x", headers={"x-real-ip": "198.51.100.1", "x-vercel-ip-city": "S%C3%A3o%20Paulo"}); d = listed(p)["devices"][0]
    check("the same visit goes on: more pages, another address, every call counted", d["pages"] == ["/premium-strategies", "/delta-live"] and [x[1] for x in d["spots"]] == ["New Delhi", "S\u00e3o Paulo"] and d["calls"] == 10 and len(listed(p)["visits"]) == 1, d)
    [p.post("/api/x", json={}) for _ in range(2)]; d = listed(p)["devices"][0]; check("what it read and what it sent, each once", d["read"] == ["x"] and d["sent"] == ["POST /api/x"], d)
    layer._rows()[0]["last"] -= al.PAUSE_S + 5; p.get("/api/x"); check("after a pause a new visit begins", len(listed(p)["visits"]) == 2 and len(listed(p)["devices"]) == 1 and len(json.loads(vf.read_text())) == 2)
    again = app_for(); q = web(client(again, "3.108.1.1", cookies=dict(p.cookies.items()))); before = json.loads(vf.read_text())[-1]["calls"]; j = listed(q); check("a restart does not cut a visit in two", len(j["visits"]) == 2 and j["visits"][0]["calls"] == before + 1, j)
    g = web(answered("3.110.0.1"), user_agent=WIN); post(g, "login", password=PW); j = listed(p); check("another device: no name, its own browser, both are signed in", [(x["name"], x["here"], x["odd"]) for x in j["devices"]] == [("Phone (Firefox)", True, []), ("", False, [])] and j["devices"][1]["with"] == WIN, j["devices"])
    j = listed(g); check("a device that is not the owner's own is not told where the others are", not {"devices", "visits", "kept_since"} & set(j) and j["own_device"] is False and j["rows"] == [], j)
    seen_by = lambda c: (c.get("/api/x").status_code, layer._rows()[-1]["odd"])
    def again_later(): [row.update(last=row["last"] - al.PAUSE_S - 5) for row in layer._rows()]
    fresh_start(); p = web(known("3.108.1.1")); post(p, "login", password=PW)
    check("the phone's own switch between mobile and desktop site is nothing special", seen_by(copied(p, user_agent=DROID)) == (200, []))
    j = listed(copied(p, user_agent=WIN)); check("a copy of a sign-in in another browser is a device of its own, marked", [(x["with"], x["odd"], x["here"]) for x in j["devices"]] == [(WIN, ["browser"], True), (DROID, [], False)], j["devices"])
    check("the same sign-in in another browser is marked", seen_by(copied(p, user_agent=WIN)) == (200, ["browser"]) and seen_by(copied(p, user_agent="curl/8")) == (200, ["browser"]))
    fresh_start(); p = web(known("3.108.1.1")); post(p, "login", password=PW)
    check("without the device's own cookie: marked", seen_by(copied(p, al.DEVICE)) == (200, ["device"]))
    bare = client(layer, "38.1.1.1", cookies=dict(p.cookies.items())); bare.headers["user-agent"] = FOX + " "; check("past the website: marked, with the address nobody can make up", seen_by(bare) == (200, ["direct"]) and layer._rows()[-1]["peer"] == "38.1.1.1", layer._rows()[-1])
    fake = web(client(layer, "38.1.1.5", cookies=dict(p.cookies.items())), user_agent=DROID); check("a caller from elsewhere that only says it is the website: marked, with its real address", seen_by(fake) == (200, ["direct"]) and layer._rows()[-1]["spots"] == [["38.1.1.5", "", "", ""]], layer._rows()[-1])
    def from_there(ip, land): copied(p, x_real_ip=ip, x_vercel_ip_country=land).get("/api/x"); return next(x["odd"] for x in layer._rows() if any(y[0] == ip for y in x["spots"]))
    check("from another country: marked, an unknown one is not", from_there("5.5.5.5", "") == [] and from_there("38.1.1.2", "DE") == ["country"])
    again_later(); check("the next visit from there is marked too", from_there("38.1.1.3", "DE") == ["country"]); again_later(); check("one from home is not", from_there("203.0.113.9", "IN") == [])
    text = vf.read_text(); check("no cookie and no key in the file", all(x not in text for x in (p.cookies[al.COOKIE], p.cookies[al.COOKIE].split(".")[1], p.cookies[al.DEVICE], K, D, PW)) and (os.name == "nt" or oct(vf.stat().st_mode)[-3:] == "600"))
    old = copied(p); post(p, "logout"); post(p, "login", password=PW); j = listed(p); check("signed out: not among the devices any more, its visits stay", len(j["devices"]) == 1 and j["devices"][0]["odd"] == [] and len(j["visits"]) >= 6, j["devices"])
    j = (old.get("/api/x"), listed(old))[1]; check("a sign-in that is used after its sign-out shows up again, marked", len(j["devices"]) == 2 and j["devices"][0]["here"] and "signed out" in j["devices"][0]["odd"], j["devices"])
    post(p, "logout", everywhere=True); post(p, "login", password=PW); check("signed out everywhere: only the new sign-in is left", [x["here"] for x in listed(p)["devices"]] == [True] and old.get("/api/x").status_code == 401)
    post(p, "change", password=PW, new="a new pass 123"); check("after a new password too", [x["here"] for x in listed(p)["devices"]] == [True])
    fresh_start(); p = web(known("3.108.1.1")); post(p, "login", password=PW); both = client(layer, "38.1.1.9", cookies=dict(p.cookies.items())); both.headers.update({"user-agent": FOX, "x-real-ip": "203.0.113.2", "x-vercel-ip-city": "New%20Delhi", "x-vercel-ip-country": "IN"}); both.get("/api/x"); d = listed(p)["visits"]
    check("a perfect copy straight to the server, during a visit: marked, with its real address, a made-up place does not count", len(d) == 1 and d[0]["odd"] == ["direct"] and d[0]["spots"] == [["203.0.113.2", "New Delhi", "IN", "55836"], ["38.1.1.9", "", "", ""]], d)
    both.headers["x-vercel-id"] = "bom1::a"; both.get("/api/x"); d = listed(p)["visits"]; check("the same with the website's sign made up: its real address stays", len(d) == 1 and d[0]["odd"] == ["direct"] and len(d[0]["spots"]) == 2, d)
    for i in range(12): copied(p, x_real_ip=f"7.7.7.{i}", x_vercel_ip_country="DE").get("/api/x")
    d = listed(p)["visits"][0]["spots"]; check("many addresses: the first one and the last ones stay", len(d) == 8 and d[0][0] == "203.0.113.2" and d[-1][0] == "7.7.7.11", d)


def visits_junk():
    """visits: what a device says about itself, floods, broken files, the server's own calls"""
    fresh_start(); p = web(known("3.108.1.1")); check("what a device says needs a sign-in", post(p, "device", touch=5).status_code == 401 and layer._rows() == [])
    post(p, "login", password=PW); r = post(p, "device", touch=5, screen="412x915", platform="Linux armv81", model="<b>SM-S918B</b>", system={"a": 1}, other="x"); d = listed(p)["devices"][0]
    check("it is kept, without odd signs", r.status_code == 200 and d["says"] == {"model": "bSM-S918Bb", "system": "a 1", "platform": "Linux armv81", "screen": "412x915", "touch": "5"}, d["says"])
    layer._rows()[0]["last"] -= al.PAUSE_S + 5; p.get("/api/x"); check("the next visit has to say it again: a copied sign-in never looks like the phone", [x["says"] == {} for x in listed(p)["visits"]] == [True, False] and len(layer._rows()) == 2)
    for ref in ("http://[", "https://", "https://a", "//x/y", "https://a/b c", "https://a/\u00e9", "javascript:1"): p.get("/api/x", headers={"referer": ref.encode()})
    check("a broken referer does no harm", not layer._visits_failed and listed(p)["visits"][0]["pages"] == ["/premium-strategies"], listed(p)["visits"][0]["pages"])
    check("odd words about it do no harm", all(post(p, "device", **{k: v}).status_code == 200 for k in ("touch", "model") for v in (None, True, [1], {"a": {}}, "x" * 3000, "\u00e9")) and max(len(x) for x in layer._rows()[-1]["says"].values()) <= 40)
    junk = {b"referer": b"/" * 1_000_000, b"x-vercel-ip-city": b"%ff\xff" * 100_000, b"x-real-ip": b"9" * 1_000_000, b"user-agent": b"\xff" * 1_000_000}; ck = "; ".join(f"{k}={v}" for k, v in p.cookies.items()).encode()
    sc = {"type": "http", "headers": [*junk.items(), (b"cookie", ck)], "client": ("9.9.9.9", 1)}; t0 = time.perf_counter(); layer._seen(sc); t0 = time.perf_counter() - t0; row = layer._rows()[-1]
    check("a megabyte of junk in each header is cut short", t0 < 0.1 and row["peer"] == "9.9.9.9" and len(json.dumps(row)) < 2500 and not layer._visits_failed, (t0, len(json.dumps(row))))
    fresh_start(); p = web(known("3.108.1.1")); post(p, "login", password=PW); g = web(enter("3.110.0.1")); n0 = len(layer._rows()); t0 = time.perf_counter()
    r = {copied(g, user_agent=f"x{i}").get("/api/x").status_code for i in range(80)}; rows = layer._rows(); check("a new browser name for every call: ten rows in an hour, then the last one is marked", r == {200} and len(rows) - n0 <= 10 and rows[-1]["calls"] > 60 and "browser" in rows[-1]["odd"], (len(rows), n0))
    r = [(copied(p, user_agent=f"{FOX} {i}").get("/api/x"), layer._rows()[-1]["odd"])[1] for i in range(5)]; check("the phone's own browser name with another number each time: marked from the third on", r == [[], [], *[["browser"]] * 3], r)
    one = dict(rows[0]); layer._visits = [{**one, "id": "a"}, *({**one, "id": "b", "last": one["last"] - 9999 + i} for i in range(al.VISITS - 1))]; layer._running = {}; web(enter("3.110.0.2")); left = Counter(x["id"] for x in layer._rows())
    check("a full list: the sign-in with the most rows gives them up, its first one stays, the new visit too", sum(left.values()) == al.VISITS and left["a"] == 1 and len(left) == 3 and left[layer._rows()[-1]["id"]] == 1 and [x["last"] - one["last"] + 9999 for x in layer._rows() if x["id"] == "b"][:3] == [0, 2, 3], left)
    fresh_start(); p = web(known("3.108.1.1")); post(p, "login", password=PW); wrote = []; write = al.AppLoginMiddleware._write
    al.AppLoginMiddleware._write = staticmethod(lambda file, data: (wrote.append(file.name), write(file, data))[1]); [p.get("/api/x") for _ in range(40)]; check("forty calls: at most one is written", len(wrote) <= 1, wrote)
    layer._visits_saved -= al.SAVE_S + 1; p.get("/api/x"); check("half a minute later the next one is", wrote[-1:] == [vf.name] and json.loads(vf.read_text())[-1]["calls"] == layer._rows()[-1]["calls"])
    def full(file, data): raise OSError("no space left")
    al.AppLoginMiddleware._write = staticmethod(full); layer._visits_saved -= al.SAVE_S + 1; r = p.get("/api/x").status_code; al.AppLoginMiddleware._write = staticmethod(write); check("a full disk does not stop a call", r == 200 and layer._visits_failed)
    for name, text in (("a broken file", "{broken"), ("a file with something else", '{"a": 1}'), ("rows that are no visits", '[1, {"id": "x"}, null]'), ("a row without a place", json.dumps([{**json.loads(vf.read_text())[0], "spots": [1, [2]]}])), *((f"a row with odd {k}", json.dumps([{**json.loads(vf.read_text())[0], k: v}])) for k, v in (("spots", [["a", "b", "c", 5]]), ("pages", [5]), ("sent", [None]), ("says", {"touch": 5}), ("read", None))), ("a deep file", "[" * 100_000), ("an empty file", "")):
        vf.write_text(text); again = app_for(); q = web(client(again, "3.108.1.1", cookies=dict(p.cookies.items()))); r = q.get("/api/x"); check(f"{name}: the call passes, a new list starts", r.status_code == 200 and len(listed(q)["visits"]) == 1 and not again._visits_failed, r.text)
    check("a broken file is kept beside it", vf.with_name(vf.name + ".broken").exists())
    layer._using = lambda *a: 1 / 0; j = listed(p); del layer._using; check("if the visits fail, the rest of the list is still there", "visits" not in j and j["own_device"] is True and len(j["rows"]) > 0, j)
    fresh_start(); own = web(client(layer, "172.20.0.9", cookies=dict(p.cookies.items()))); own.get("/api/x"); own.get("/api/auth/me"); check("the server's own calls are nobody's visit", listed(own)["visits"] == [] and not vf.exists())
    with web(client(layer, "3.108.1.1")).websocket_connect("/ws/market-data", headers={"cookie": f"{al.COOKIE}={p.cookies[al.COOKIE]}"}) as w: w.receive_text()
    check("a websocket is one", len(layer._rows()) == 1); put({**STATE, "enabled": False}); off = web(client(layer, "3.108.1.7")); check("switched off: strangers leave no visit", off.get("/api/x").status_code == 200 and len(layer._rows()) == 1)
    r = post(off, "device", touch=1); check("switched off: saying what it is needs no sign-in, so no page asks for one", r.status_code == 200 and "x-login" not in r.headers and len(layer._rows()) == 1); put(STATE)
    sc = {"type": "http", "client": ("3.108.1.1", 1), "headers": [(k.encode(), v.encode()) for k, v in web(client(layer, "1.1.1.1")).headers.items()] + [(b"cookie", ck)]}; layer._seen(sc); t = time.perf_counter()
    for _ in range(20000): layer._seen(sc)
    t = time.perf_counter() - t; row = layer._rows()[-1]; [layer._seen({**sc, "method": "POST", "path": f"/api/thing/{i}<b>"}) for i in range(40)]; layer._seen({**sc, "method": "POST", "path": "/api/auth/change"}); check("of very many things sent the first and the last ones stay", len(row["sent"]) == 30 and row["sent"][0] == "POST /api/thing/0b" and row["sent"][-1] == "POST /api/thing/39b" and row["read"] == ["thing"], row["sent"])
    c0, real, gone, out = row["calls"], time.monotonic, [0.0], []
    async def long():
        async def send(m): out.append(m)
        say = layer._while_allowed({**sc, "method": "GET", "path": "/api/stream"}, send); await say({"type": "http.response.start", "status": 200, "headers": []})
        for wait in (10, 10, 45, 10, 55): gone[0] += wait; await say({"type": "http.response.body", "body": b"x", "more_body": True})
    time.monotonic = lambda: real() + gone[0]
    try: asyncio.run(long())
    finally: time.monotonic = real
    check("a stream that stays open is noted once a minute", row["calls"] - c0 == 2 and len(out) == 6 and all(m.get("body", b"x") == b"x" for m in out), (row["calls"] - c0, len(out)))
    check("an iPhone is no Mac", al.browser_kind("Mozilla/5.0 (iPhone; CPU iPhone OS 19_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.2 Mobile/15E148 Safari/604.1") == ("Safari/", "iPhone"))
    fresh_start(); p = web(known("3.108.1.1")); post(p, "login", password=PW); one = layer._rows()[0]; t0 = one["first"]; layer._visits = [*({**one, "id": f"o{i}", "first": t0 - 9000 + i * 50 - 30, "last": t0 - 9000 + i * 50} for i in range(100)), one]
    j = listed(p); check("more visits than the page shows: it says since when the list is complete", len(j["visits"]) == 80 and j["kept_since"] == j["visits"][-1]["last"] == t0 - 9000 + 21 * 50, (len(j["visits"]), j["kept_since"] - t0))
    print(f"time to note one call: {t / 20000 * 1e6:.0f} microseconds")


def marks():
    """the devices that were signed in before the questions came"""
    ends = now + 1000; mine = {al.COOKIE: signed(K, f"{ends}.abc")}; fresh_start(mark={str(ends): "phone-1"}); first = client(layer, "70.0.0.1", cookies=mine)
    r = first.get("/api/x"); c = r.headers.get_list("set-cookie"); check("they get their device cookie with the next answer", r.status_code == 200 and len(c) == 1 and c[0].startswith(al.DEVICE + "=device.phone-1.") and all(x in c[0] for x in ("HttpOnly", "Secure", "Max-Age=34560000")))
    check("only once", "set-cookie" not in first.get("/api/x").headers)
    copy = client(layer, "70.0.0.9", cookies=mine); check("a copy of that sign-in gets none after that", copy.get("/api/x").status_code == 200 and al.DEVICE not in copy.cookies and json.loads(f.read_text())["mark"] == {})
    fresh_start(mark={str(ends): "phone-1", str(now + 2000): "laptop-1"}); first = client(layer, "70.0.0.1", cookies=mine); first.get("/api/x"); first.get("/api/x"); check("the other device's mark stays", json.loads(f.read_text())["mark"] == {str(now + 2000): "laptop-1"})
    fresh_start(mark={str(ends): "phone-1"}); check("on a stream too, and the same cookie each time", len({client(layer, "70.0.0.1", cookies=mine).get(p).headers["set-cookie"] for p in ("/api/stream", "/api/x", "/api/x")}) == 1)
    first = client(layer, "70.0.0.1", cookies=mine); first.get("/api/x"); first.get("/api/x")
    check("another sign-in gets none", "set-cookie" not in client(layer, "70.0.0.1", cookies={al.COOKIE: signed(K, f"{ends + 1}.abc")}).get("/api/x").headers)
    check("nor does a made-up one", client(layer, "70.0.0.1", cookies={al.COOKIE: f"{ends}.abc.{'0' * 64}"}).get("/api/x").status_code == 401)
    check("it can make a code at once", post(first, "invite").status_code == 200)
    post(first, "logout"); check("after signing out it still is an own device", first.get("/api/x").status_code == 401 and ask(first) == "password")


def change():
    """a new password, signing out"""
    fresh_start(); out = known("52.66.1.2"); post(out, "login", password=PW); second = enter("7.7.7.7"); other = client(layer, "9.9.9.9"); tok = out.cookies[al.COOKIE]
    check("change needs the sign-in", post(other, "change", password=PW, new="0123456789ab").status_code == 401)
    check("change needs the old password", post(out, "change", password="no", new="0123456789ab").status_code == 401)
    check("change: too short", post(out, "change", password=PW, new="short").status_code == 400)
    check("change works", post(out, "change", password=PW, new="a new pass 123").status_code == 200 and out.get("/api/x").status_code == 200)
    check("change signs the other device out", second.get("/api/x").status_code == 401)
    check("change keeps the questions, the devices and the lock for the old version", (lambda s: s["questions"] == STATE["questions"] and s["devices"] == STATE["devices"] and s["device_key"] == D and s["hash"] == "locked" and s["enabled"] is True)(json.loads(f.read_text())))
    post(out, "logout"); check("the old password is dead, the new one works", post(out, "login", password=PW).status_code == 401 and post(out, "login", password="a new pass 123").status_code == 200)
    r = [post(out, "change", password="no", new="0123456789ab").status_code for _ in range(7)]; check("change: five wrong tries, then no more", r == [401] * 5 + [403] * 2 and out.get("/api/x").status_code == 200, r)
    g = answered("8.8.8.1"); post(g, "login", password="a new pass 123"); r = [g.post("/api/auth/change", json={"password": "no", "new": "0123456789ab"}, headers={"x-real-ip": f"9.9.{i}.1"}).status_code for i in range(8)]
    check("change: made-up addresses give no more tries", r == [401] * 5 + [403] * 3, r)
    check("the password and the answers are not in the files", all(x not in f.read_text() + lf.read_text() + tf.read_text() for x in ("a new pass", PW, BIRTH, PAN, RIGHT)) and (os.name == "nt" or all(oct(x.stat().st_mode)[-3:] == "600" for x in (f, tf))))
    check("sign out everywhere needs the sign-in", post(other, "logout", everywhere=True).status_code == 401)
    check("sign out everywhere", post(out, "logout", everywhere=True).status_code == 200 and client(layer, "5.5.5.5", cookies={al.COOKIE: tok}).get("/api/x").status_code == 401 and out.get("/api/auth/me").json()["signed_in"] is False and ask(out) == "password")


def broken():
    """when something is broken"""
    fresh_start(); own = client(layer, "172.20.0.9"); s = let_in("81.0.0.1"); put({k: v for k, v in STATE.items() if k != "questions"}); check("no questions set: no new device gets in", ask(s) == "closed" and proof(s).status_code == 403 and ask(client(layer, "81.0.0.2")) == "code" and owner().get("/api/auth/log").json()["closed"] is True)
    for gone in ("device_key", "key", "password_hash", "salt"):
        put({**STATE, gone: ""}); check(f"a file without {gone} refuses outside calls", client(layer, "4.4.4.4").get("/api/x").status_code == 401 and own.get("/api/x").status_code == 200)
    f.write_text("{broken"); layer._looked = 0; check("a broken file refuses outside calls", client(layer, "4.4.4.4").get("/api/x").status_code == 401 and own.get("/api/x").status_code == 200)
    fresh_start(); write = al.AppLoginMiddleware._write
    def full(file, data): raise OSError("no space left")
    al.AppLoginMiddleware._write = staticmethod(full); s = let_in("3.3.3.3"); r = [proof(s, BAD).status_code for _ in range(6)]
    check("a full disk: the tries still count, and an own device still gets in", r == [401] * 4 + [403] * 2 and post(known("5.5.5.5"), "login", password=PW).status_code == 200, r); al.AppLoginMiddleware._write = staticmethod(write)
    tf.write_text("{broken"); check("a broken tries file does not free anybody", ask(s) == "blocked")
    tf.write_text("{}"); check("an emptied one does", ask(s) == "questions")


def at_once():
    """many at the same moment, and the time of one check"""
    async def many(path, body, k, cookie):
        async def one(i):
            sent = []; raw = json.dumps(body).encode()
            async def receive(): return {"type": "http.request", "body": raw, "more_body": False}
            async def send(m): sent.append(m)
            await layer({"type": "http", "method": "POST", "path": path, "client": (f"6.6.6.{i}", 1), "headers": [(b"content-type", b"application/json"), (b"cookie", cookie.encode())]}, receive, send)
            return sent[0]["status"]
        return await asyncio.gather(*(one(i) for i in range(k)))
    fresh_start(); layer._busy = asyncio.Semaphore(1); r = asyncio.run(many("/api/auth/login", {"password": "no"}, 30, f"{al.STEP}={signed(D, f'answers.{int(time.time()) + 60}.a')}"))
    check("thirty tries at the same moment: five are checked", layer.tries()["new a"]["password"] == 5 and lf.read_text().count('"wrong password"') == 5, r)
    r = asyncio.run(many("/api/auth/code", {"code": code()}, 30, "a=b")); check("the same code thirty times at the same moment: one gets on", sorted(r) == [200] + [401] * 29, r)
    state = layer.state(); scope = {"headers": [(b"cookie", f"{al.COOKIE}={signed(K, f'{now + 999}.a')}; {al.DEVICE}={signed(D, 'device.phone-1')}".encode())]}; t = time.perf_counter()
    for _ in range(20000): layer._until(scope, layer.state()); layer._mark(scope, state)
    print(f"time of one check: {(time.perf_counter() - t) / 20000 * 1e6:.0f} microseconds")


def fence():
    """nobody past the website, when the private file says so"""
    paths = ("/api/x", "/health", "/docs", "/api/auth/me", "/api/auth/log", "/api/nothing"); fresh_start(); far = client(layer, "38.1.1.1"); check("off, as it is without the word in the file: the sign-in decides", [far.get(p).status_code for p in paths] == [401, 401, 401, 200, 401, 401])
    p = web(known("3.108.1.1")); post(p, "login", password=PW); past = web(client(layer, "38.1.1.1", cookies=dict(p.cookies.items()))); check("off: a sign-in works straight too", past.get("/api/x").status_code == 200)
    put({**STATE, "website_only": True}); check("on: a caller past the website finds nothing, also with a sign-in", [c.get(x).status_code for c in (far, past) for x in paths] == [404] * 12 and [post(c, x, password=PW, code="AAAA-BBBB", proof=RIGHT).status_code for c in (far, past, known("38.1.1.1")) for x in ("login", "code", "questions", "invite", "logout", "device")] == [404] * 18, [far.get(x).status_code for x in paths])
    check("on: it gets no cookie and leaves no line", all("set-cookie" not in past.get(x).headers for x in paths) and "38.1.1.1" not in lf.read_text() and all(row["peer"] != "38.1.1.1" for row in layer._rows()[1:]))
    try:
        with past.websocket_connect("/ws/market-data"): check("on: no websocket", False)
    except Exception as e: check("on: no websocket", getattr(e, "code", None) == 4401, repr(e))
    check("on: through the website everything goes on", p.get("/api/x").status_code == 200 and web(client(layer, "52.66.1.1")).get("/api/auth/me").json()["ask"] == "code" and web(client(layer, "52.66.1.1")).get("/api/x").status_code == 401)
    q = web(known("65.1.2.3")); check("on: signing in through the website", post(q, "login", password=PW).status_code == 200 and q.get("/api/x").status_code == 200)
    check("on: the server's own calls pass", [client(layer, ip).get("/api/x").status_code for ip in ("127.0.0.1", "172.20.0.1", "172.20.0.9")] == [200] * 3)
    check("on: no address or a strange one is no website", [client(layer, ip).get("/api/auth/me").status_code for ip in (None, "x", "::ffff:3.108.1.1", "3.112.0.1")] == [404] * 4)
    put({**STATE, "website_only": True, "enabled": False}); check("on, but the login switched off: only the website", (web(client(layer, "3.108.1.1")).get("/api/x").status_code, client(layer, "38.1.1.1").get("/api/x").status_code) == (200, 404)); put(STATE)


parts = [basics, new_device, cookies, limits, own_devices, visits, visits_junk, marks, change, broken, at_once, fence]
for part in parts:
    if len(sys.argv) < 2 or part.__name__ in sys.argv[1:]: print(f"-- {part.__name__}: {part.__doc__}"); part()
print(n, "checks passed")
