"""The app login layer: who passes, who is refused, the two questions, the sign-in and the block. Run: python backend/tests/app_login/verify_app_login.py (needs starlette and httpx, no network)."""
import hashlib, hmac, importlib.util, json, os, socket, sys, tempfile, time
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
tmp = Path(tempfile.mkdtemp()); f = tmp / ".app_login.json"; tf = tmp / ".app_login_tries.json"; lf = tmp / ".app_login_log.jsonl"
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
STATE = {**al.make_state(PW), **al.new_questions(BIRTH, PAN)}
RIGHT = al.fingerprint(BIRTH, PAN, STATE["questions"]["salt"]); BAD = "0" * 64
def put(state): f.write_text(json.dumps(state)); layer._looked = 0
def fresh_start(**more):
    global layer
    for x in (tf, lf): x.unlink(missing_ok=True)
    layer = app_for(); put({**STATE, **more})
def post(c, what, **body): return c.post(f"/api/auth/{what}", json=body)
def proof(c, value=None): return post(c, "questions", proof=value or RIGHT)
def signed(key, body): return f"{body}.{hmac.new(key.encode(), body.encode(), hashlib.sha256).hexdigest()}"
def enter(ip):
    c = client(layer, ip); assert proof(c).status_code == 200 and post(c, "login", password=PW).status_code == 200; return c
def known(ip, device="phone-1"):  # one of the owner's devices: it has the device cookie, but is not signed in
    return client(layer, ip, cookies={al.DEVICE: signed(STATE["device_key"], f"device.{device}")})
TWO = {"devices": {"phone-1": "Phone (Firefox)", "laptop-1": "Laptop (Chrome)"}}

# ── without a file, switched off, switched on ──
layer = app_for()
out, own = client(layer, "52.66.1.2"), client(layer, "172.20.0.9")
r = out.get("/api/x"); check("no file: an outside call is refused", r.status_code == 401 and r.headers["x-login"] == "needed")
check("no file: the server's own call passes", own.get("/api/x").status_code == 200)
check("no file: signing in is not possible", post(out, "login", password="x").status_code == 503 and proof(out).status_code == 503)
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

# ── a new device: the questions, then the password ──
me = out.get("/api/auth/me").json(); check("new device: the questions come first", me == {"signed_in": False, "until": None, "ask": "questions", "left": 5, "salt": STATE["questions"]["salt"]}, me)
r = post(out, "login", password=PW); check("new device: the right password alone is refused", r.status_code == 403 and r.json()["ask"] == "questions" and "set-cookie" not in r.headers)
check("that is noted, but costs no try", "password without the two questions" in lf.read_text() and out.get("/api/auth/me").json()["left"] == 5)
r = proof(out, BAD); check("a wrong answer", r.status_code == 401 and r.json()["ask"] == "questions" and r.json()["left"] == 4 and "set-cookie" not in r.headers, r.text)
for x in ("", "xyz", "0" * 63, "0" * 65, "G" * 64, "0" * 64 + "\n", 5, None, ["a"], {"a": 1}): check(f"no fingerprint at all: {str(x)[:12]!r}", post(out, "questions", proof=x).status_code == 400)
check("and that costs no try", out.get("/api/auth/me").json()["left"] == 4)
r = proof(out); check("the right answers open the password step", r.status_code == 200 and r.json() == {"ok": True, "ask": "password", "left": 5} and al.STEP in out.cookies)
c = r.headers.get_list("set-cookie"); check("the step cookie: hidden, ten minutes", len(c) == 1 and all(x in c[0] for x in ("HttpOnly", "Secure", "SameSite=Lax", "Max-Age=600")))
check("the step cookie opens nothing else", out.get("/api/x").status_code == 401 and out.get("/api/auth/me").json()["ask"] == "password")
r = post(out, "login", password="wrong"); check("wrong password", r.status_code == 401 and r.json()["left"] == 4 and "set-cookie" not in r.headers)
check("a form from another website is refused", out.post("/api/auth/login", data={"password": PW}).status_code == 415 and out.post("/api/auth/questions", data={"proof": RIGHT}).status_code == 415)
J = {"content-type": "application/json"}
check("broken JSON", out.post("/api/auth/login", content=b"{", headers=J).status_code == 400)
check("too long a body", out.post("/api/auth/login", content=b"{" + b" " * 5000, headers=J).status_code == 400)
check("a deep body is refused, not an error", out.post("/api/auth/login", content=b"[" * 4090, headers=J).status_code == 400)
check("half a character is refused, not an error", out.post("/api/auth/login", content=b'{"password":"\\ud800"}', headers=J).status_code == 400)
r = post(out, "login", password=PW); cs = r.headers.get_list("set-cookie")
check("right password signs in", r.status_code == 200 and [x.split("=")[0] for x in cs] == [al.COOKIE, al.FLAG, al.STEP])
check("cookie marks", "HttpOnly" in cs[0] and all("Secure" in x and "SameSite=Lax" in x for x in cs) and all("Max-Age=2592000" in x for x in cs[:2]) and "HttpOnly" not in cs[1] and "Max-Age=0" in cs[2])
check("signing in clears the wrong tries", layer.tries() == {} and json.loads(tf.read_text()) == {})
check("signed in: calls pass", out.get("/api/x").status_code == 200 and out.get("/docs").status_code == 200)
check("signed in: a live stream passes whole", out.get("/api/stream").text.count("data:") == 3)
with out.websocket_connect("/ws/market-data", headers={"cookie": f"{al.COOKIE}={out.cookies[al.COOKIE]}"}) as w: check("signed in: websocket passes", w.receive_text() == "hello")
check("me: signed in for 30 days", abs(out.get("/api/auth/me").json()["until"] - time.time() - al.KEEP_S) < 5)
check("a new device does not become one of the owner's own", al.DEVICE not in out.cookies and post(out, "logout").status_code == 200 and out.get("/api/auth/me").json()["ask"] == "questions")
out = enter("52.66.1.2")

# ── cookies nobody can make up ──
tok = out.cookies[al.COOKIE]; body, _, sig = tok.rpartition(".")
other = client(layer, "9.9.9.9")
for name, t in (("another signature", body + "." + "0" * 64), ("a longer end date", str(int(body.split('.')[0]) + 9999) + "." + body.split('.')[1] + "." + sig), ("no signature", body), ("empty", ""), ("odd signs", "é.é.é")):
    check(f"a cookie with {name} is refused", other.get("/api/x", headers=[(b"cookie", f"{al.COOKIE}={t}".encode("latin-1"))]).status_code == 401)
K, D, now = STATE["key"], STATE["device_key"], int(time.time())
check("a cookie past its end is refused", other.get("/api/x", headers={"cookie": f"{al.COOKIE}={signed(K, f'{now - 5}.abc')}"}).status_code == 401)
check("the cookie also works beside others", other.get("/api/x", headers={"cookie": f"a=b; {al.COOKIE}=bad.1.2; {al.COOKIE}={tok}; z=1"}).status_code == 200)
def ask_with(name, value): return other.get("/api/auth/me", headers={"cookie": f"{name}={value}"}).json().get("ask")
put({**STATE, **TWO})
check("a step cookie: signed and in time", ask_with(al.STEP, signed(D, f"step.{now + 60}.a")) == "password")
for name, t in (("past its end", signed(D, f"step.{now - 1}.a")), ("signed with the session's key", signed(K, f"step.{now + 60}.a")), ("that is a device cookie", signed(D, "device.phone-1")), ("without a signature", f"step.{now + 60}.a")): check(f"a step cookie {name} is refused", ask_with(al.STEP, t) == "questions")
check("a device cookie: signed and listed", ask_with(al.DEVICE, signed(D, "device.phone-1")) == "password")
for name, t in (("of a device that is not listed", signed(D, "device.nobody")), ("signed with the session's key", signed(K, "device.phone-1")), ("that is a step cookie", signed(D, f"step.{now + 60}.a")), ("without a signature", "device.phone-1")): check(f"a device cookie {name} is refused", ask_with(al.DEVICE, t) == "questions")
check("a step or device cookie is no sign-in", all(other.get("/api/x", headers={"cookie": f"{al.COOKIE}={t}"}).status_code == 401 for t in (signed(D, f"step.{now + 60}.a"), signed(D, "device.phone-1"), signed(D, f"{now + 60}.a"))))

# ── five tries, then blocked ──
fresh_start(**TWO); s = client(layer, "3.3.3.3")
r = [proof(s, BAD) for _ in range(7)]; check("questions: five tries, then blocked", [x.status_code for x in r] == [401] * 4 + [403] * 3 and [x.json()["left"] for x in r[:5]] == [4, 3, 2, 1, 0] and r[4].json()["ask"] == "blocked", [x.text for x in r])
check("blocked: the right answers do not help any more", proof(s).status_code == 403 and post(s, "login", password=PW).status_code == 403 and s.get("/api/auth/me").json()["ask"] == "blocked")
check("blocked: new cookies do not help", client(layer, "3.3.3.3").get("/api/auth/me").json()["ask"] == "blocked")
s2 = client(layer, "3.3.3.4"); proof(s2); r = [post(s2, "login", password="no") for _ in range(6)]
check("password: five tries, then blocked", [x.status_code for x in r] == [401] * 4 + [403] * 2 and r[4].json()["ask"] == "blocked", [x.text for x in r])
check("blocked: the right password does not help any more", post(s2, "login", password=PW).status_code == 403)
check("the others are not blocked", client(layer, "3.3.3.5").get("/api/auth/me").json()["ask"] == "questions")
layer = app_for(); layer.state(); check("a restart frees nobody", client(layer, "3.3.3.3").get("/api/auth/me").json()["ask"] == "blocked" and client(layer, "3.3.3.4").get("/api/auth/me").json()["ask"] == "blocked")
web = client(layer, "13.204.1.1"); r = [web.post("/api/auth/questions", json={"proof": BAD}, headers={"x-real-ip": "8.8.4.4"}) for _ in range(5)]
check("through the website the caller's own address counts, not the website's", web.get("/api/auth/me", headers={"x-real-ip": "8.8.4.4"}).json()["ask"] == "blocked" and web.get("/api/auth/me", headers={"x-real-ip": "8.8.8.8"}).json()["ask"] == "questions")
v6 = client(layer, "13.204.1.1"); [v6.post("/api/auth/questions", json={"proof": BAD}, headers={"x-real-ip": f"2001:db8:1:2:{i}::7"}) for i in range(5)]
check("version 6: one connection is one caller", v6.get("/api/auth/me", headers={"x-real-ip": "2001:db8:1:2:9:9:9:9"}).json()["ask"] == "blocked" and v6.get("/api/auth/me", headers={"x-real-ip": "2001:db8:1:3::1"}).json()["ask"] == "questions")
all_q = lambda: layer._strangers(layer.tries(), TWO["devices"]); have = all_q()["questions"]
r = [client(layer, f"20.0.{i}.1").post("/api/auth/questions", json={"proof": BAD}).status_code for i in range(104 - have)]
check("100 wrong answers from anywhere: closed for all new devices", have == 15 and r == [401] * 84 + [403] * 5, (have, r))
c = client(layer, "30.0.0.1"); check("closed: the right answers do not help", c.get("/api/auth/me").json()["ask"] == "closed" and proof(c).status_code == 403 and post(c, "login", password=PW).status_code == 403)
check("closed: a made-up address does not help", c.post("/api/auth/questions", json={"proof": RIGHT}, headers={"x-real-ip": "phone-1"}).status_code == 403)
check("the count stands still at 100", all_q() == {"questions": 100, "password": 5} and len(tf.read_text()) < 5000, all_q())
before = lf.read_text().count("\n"); flood = [post(client(layer, f"40.0.{i}.1"), "login", password="x").status_code for i in range(60)]
check("a flood of refused calls: all refused, at most 20 lines an hour", flood == [403] * 60 and lf.read_text().count("\n") - before <= 20)

fresh_start(**TWO)
def step_only(ip): return client(layer, ip, cookies={al.STEP: signed(D, f"step.{int(time.time()) + 60}.a")})
r = [post(step_only(f"21.0.{i}.1"), "login", password="no").status_code for i in range(27)]
check("25 wrong passwords from anywhere: closed too", r == [401] * 24 + [403] * 3 and client(layer, "30.0.0.1").get("/api/auth/me").json()["ask"] == "closed", r)
for name, junk in (("cookie", b";" * 1_000_000), ("cookie", f"{al.COOKIE}=a.b; ".encode() * 60_000), ("cookie", b"a;" * 500_000), ("x-forwarded-for", b"," * 1_000_000)):
    sc = {"headers": [(name.encode(), junk)], "client": ("9.9.9.9", 1)}; t0 = time.perf_counter(); layer._ask(sc, layer.state()); layer._until(sc, layer.state()); t0 = time.perf_counter() - t0
    check(f"a megabyte of junk in {name} costs next to nothing", t0 < 0.06, t0)
fresh_start(**TWO); s = client(layer, "3.3.3.3"); [proof(s, BAD) for _ in range(5)]; [client(layer, f"20.0.{i}.1").post("/api/auth/questions", json={"proof": BAD}) for i in range(100)]

# ── the owner's own devices ──
p = known("30.0.0.2"); check("own device: only the password, also while closed", p.get("/api/auth/me").json()["ask"] == "password" and post(p, "login", password=PW).status_code == 200 and p.get("/api/x").status_code == 200)
check("own device: from a blocked address too", post(known("3.3.3.3", "laptop-1"), "login", password=PW).status_code == 200)
check("the list needs a sign-in", client(layer, "30.0.0.9").get("/api/auth/log").status_code == 401 and post(client(layer, "30.0.0.9"), "open").status_code == 401)
j = p.get("/api/auth/log").json(); check("the list: newest first, what is blocked, which device", j["blocked"] == 1 and j["wrong"] == 100 and j["closed"] and j["own_device"] and j["rows"][0]["device"] == "Laptop (Chrome)" and j["rows"][0]["what"] == "signed in" and len(j["rows"]) == 27 and sum(x["what"] == "signed in" for x in j["rows"]) == 2, (j["blocked"], j["wrong"], len(j["rows"])))
r = post(p, "open"); check("an own device lets new ones try again", r.status_code == 200 and client(layer, "3.3.3.3").get("/api/auth/me").json()["ask"] == "questions" and json.loads(tf.read_text()) == {})
guest = enter("50.0.0.1"); check("another signed-in device cannot do that", guest.get("/api/auth/log").json()["own_device"] is False and post(guest, "open").status_code == 403)
p = known("60.0.0.1"); r = [post(p, "login", password="no") for _ in range(5)]
check("own device: five wrong passwords, then the questions", [x.json()["ask"] for x in r] == ["password"] * 4 + ["questions"] and [x.json()["left"] for x in r] == [4, 3, 2, 1, 5] and post(p, "login", password=PW).status_code == 403, [x.text for x in r])
check("own device: the questions, then the password again", proof(p).status_code == 200 and post(p, "login", password=PW).status_code == 200 and layer.tries() == {})
p = known("60.0.0.1"); [post(p, "login", password="no") for _ in range(5)]; r = [proof(p, BAD).status_code for _ in range(5)]
check("own device: ten wrong answers block it too, but close nothing for the others", r == [401] * 4 + [403] and p.get("/api/auth/me").json()["ask"] == "blocked" and all_q() == {"questions": 0, "password": 0})
lap = known("60.0.0.1", "laptop-1"); check("the other own device is not touched and frees it", post(lap, "login", password=PW).status_code == 200 and post(lap, "open").status_code == 200 and p.get("/api/auth/me").json()["ask"] == "password")

# ── the devices that were signed in before the questions came ──
ends = now + 1000; fresh_start(**TWO, mark={str(ends): "phone-1"}); first = client(layer, "70.0.0.1", cookies={al.COOKIE: signed(K, f"{ends}.abc")})
r = first.get("/api/x"); c = r.headers.get_list("set-cookie"); check("they get their device cookie with the next answer", r.status_code == 200 and len(c) == 1 and c[0].startswith(al.DEVICE + "=device.phone-1.") and all(x in c[0] for x in ("HttpOnly", "Secure", "Max-Age=34560000")))
check("only once", "set-cookie" not in first.get("/api/x").headers)
copy = client(layer, "70.0.0.9", cookies={al.COOKIE: signed(K, f"{ends}.abc")}); check("a copy of that sign-in gets none after that", copy.get("/api/x").status_code == 200 and al.DEVICE not in copy.cookies and json.loads(f.read_text())["mark"] == {})
fresh_start(**TWO, mark={str(ends): "phone-1", str(now + 2000): "laptop-1"}); first = client(layer, "70.0.0.1", cookies={al.COOKIE: signed(K, f"{ends}.abc")}); first.get("/api/x"); first.get("/api/x"); check("the other device's mark stays", json.loads(f.read_text())["mark"] == {str(now + 2000): "laptop-1"}); layer._looked = 0
fresh_start(**TWO, mark={str(ends): "phone-1"}); first = client(layer, "70.0.0.1", cookies={al.COOKIE: signed(K, f"{ends}.abc")}); check("many answers at once: the same cookie each time", len({client(layer, "70.0.0.1", cookies={al.COOKIE: signed(K, f"{ends}.abc")}).get("/api/x").headers["set-cookie"] for _ in range(4)}) == 1); first.get("/api/x")
check("on a stream too", "set-cookie" in client(layer, "70.0.0.1", cookies={al.COOKIE: signed(K, f"{ends}.abc")}).get("/api/stream").headers)
check("another sign-in gets none", "set-cookie" not in client(layer, "70.0.0.1", cookies={al.COOKIE: signed(K, f"{ends + 1}.abc")}).get("/api/x").headers)
check("nor does a made-up one", client(layer, "70.0.0.1", cookies={al.COOKIE: f"{ends}.abc.{'0' * 64}"}).get("/api/x").status_code == 401)
post(first, "logout"); check("after signing out it still is an own device", first.get("/api/x").status_code == 401 and first.get("/api/auth/me").json()["ask"] == "password")

# ── change the password, sign out ──
fresh_start(**TWO); out = known("52.66.1.2"); post(out, "login", password=PW); second = enter("7.7.7.7"); other = client(layer, "9.9.9.9"); tok = out.cookies[al.COOKIE]
check("change needs the sign-in", post(other, "change", password=PW, new="0123456789ab").status_code == 401)
check("change needs the old password", post(out, "change", password="no", new="0123456789ab").status_code == 401)
check("change: too short", post(out, "change", password=PW, new="short").status_code == 400)
check("change works", post(out, "change", password=PW, new="a new pass 123").status_code == 200 and out.get("/api/x").status_code == 200)
check("change signs the other device out", second.get("/api/x").status_code == 401)
check("change keeps the questions, the devices and the lock for the old version", (lambda s: s["questions"] == STATE["questions"] and s["devices"] == TWO["devices"] and s["device_key"] == D and s["hash"] == "locked" and s["enabled"] is True)(json.loads(f.read_text())))
post(out, "logout"); check("the old password is dead, the new one works", post(out, "login", password=PW).status_code == 401 and post(out, "login", password="a new pass 123").status_code == 200)
r = [post(out, "change", password="no", new="0123456789ab").status_code for _ in range(7)]; check("change: five wrong tries, then no more", r == [401] * 5 + [403] * 2 and out.get("/api/x").status_code == 200, r)
g = client(layer, "8.8.8.1"); proof(g); post(g, "login", password="a new pass 123"); r = [g.post("/api/auth/change", json={"password": "no", "new": "0123456789ab"}, headers={"x-real-ip": f"9.9.{i}.1"}).status_code for i in range(8)]
check("change: made-up addresses give no more tries", r == [401] * 5 + [403] * 3, r)
check("the password and the answers are not in the files", all(x not in f.read_text() + lf.read_text() + tf.read_text() for x in ("a new pass", PW, BIRTH, PAN, RIGHT)) and (os.name == "nt" or all(oct(x.stat().st_mode)[-3:] == "600" for x in (f, tf))))
check("sign out everywhere needs the sign-in", post(other, "logout", everywhere=True).status_code == 401)
check("sign out everywhere", post(out, "logout", everywhere=True).status_code == 200 and client(layer, "5.5.5.5", cookies={al.COOKIE: tok}).get("/api/x").status_code == 401 and out.get("/api/auth/me").json()["signed_in"] is False)

# ── when something is broken ──
put({k: v for k, v in STATE.items() if k != "questions"}); check("no questions set: no new device gets in", proof(client(layer, "81.0.0.1")).status_code == 403 and client(layer, "81.0.0.1").get("/api/auth/me").json()["ask"] == "closed")
for gone in ("device_key", "key", "password_hash", "salt"):
    put({**STATE, gone: ""}); check(f"a file without {gone} refuses outside calls", client(layer, "4.4.4.4").get("/api/x").status_code == 401 and own.get("/api/x").status_code == 200)
f.write_text("{broken"); layer._looked = 0; check("a broken file refuses outside calls", client(layer, "4.4.4.4").get("/api/x").status_code == 401 and client(layer, "172.20.0.9").get("/api/x").status_code == 200)
fresh_start(**TWO); write = al.AppLoginMiddleware._write
def full(file, data): raise OSError("no space left")
al.AppLoginMiddleware._write = staticmethod(full); s = client(layer, "3.3.3.3"); r = [proof(s, BAD).status_code for _ in range(6)]
check("a full disk: the tries still count, and an own device still gets in", r == [401] * 4 + [403] * 2 and post(known("5.5.5.5"), "login", password=PW).status_code == 200, r); al.AppLoginMiddleware._write = staticmethod(write)
tf.write_text("{broken"); check("a broken tries file does not free anybody", s.get("/api/auth/me").json()["ask"] == "blocked")
tf.write_text("{}"); check("an emptied one does", s.get("/api/auth/me").json()["ask"] == "questions")

# ── many at once ──
import asyncio
async def many(k):
    async def one(i):
        sent = []; raw = json.dumps({"password": "no"}).encode()
        async def receive(): return {"type": "http.request", "body": raw, "more_body": False}
        async def send(m): sent.append(m)
        await layer({"type": "http", "method": "POST", "path": "/api/auth/login", "client": ("6.6.6.6", 1), "headers": [(b"content-type", b"application/json"), (b"cookie", f"{al.STEP}={signed(D, f'step.{int(time.time()) + 60}.a')}".encode())]}, receive, send)
        return sent[0]["status"]
    return await asyncio.gather(*(one(i) for i in range(k)))
fresh_start(**TWO); layer._busy = asyncio.Semaphore(1); r = asyncio.run(many(30)); check("thirty tries at the same moment: five are checked", layer.tries()["6.6.6.6"]["password"] == 5 and lf.read_text().count('"wrong password"') == 5, r)

fresh_start(**TWO); state = layer.state(); scope = {"headers": [(b"cookie", f"{al.COOKIE}={signed(K, f'{now + 999}.a')}; {al.DEVICE}={signed(D, 'device.phone-1')}".encode())]}
t = time.perf_counter()
for _ in range(20000): layer._until(scope, layer.state()); layer._mark(scope, state)
print(f"time of one check: {(time.perf_counter() - t) / 20000 * 1e6:.0f} microseconds"); print(n, "checks passed")
