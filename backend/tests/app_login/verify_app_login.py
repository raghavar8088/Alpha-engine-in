"""The app login layer: who passes, who is refused, and the sign-in itself. Run: python backend/tests/app_login/verify_app_login.py (needs starlette and httpx, no network)."""
import json, os, sys, tempfile, time, importlib.util
from pathlib import Path

here = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("app_login", here.parents[1] / "app" / "core" / "app_login.py")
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

import socket
_name = socket.gethostbyname
socket.gethostbyname = lambda h: "172.20.0.8"  # the address of the app's container on the server
OWN = al._own_networks(); socket.gethostbyname = _name
tmp = Path(tempfile.mkdtemp()); f = tmp / ".app_login.json"
def app_for(file=f):
    a = Starlette(routes=[Route("/api/x", ok, methods=["GET", "POST"]), Route("/docs", ok), Route("/health", ok), Route("/api/stream", stream), WebSocketRoute("/ws/market-data", ws)])
    a.add_middleware(BaseHTTPMiddleware, dispatch=lambda r, n: n(r))
    layer = al.AppLoginMiddleware(a, file); layer.own = OWN; return layer
def client(layer, ip, **k):
    async def from_ip(scope, receive, send):  # this version of the test client has a fixed caller address
        if scope["type"] in ("http", "websocket"): scope = {**scope, "client": (ip, 5000) if ip else None}
        await layer(scope, receive, send)
    return TestClient(from_ip, base_url="https://app.test", **k)

n = 0
def check(name, cond, extra=""):
    global n; n += 1
    print(("ok   " if cond else "FAIL ") + name, extra if not cond else "")
    if not cond: sys.exit(1)

PW = "correct horse 42 battery"
layer = app_for()
out, own = client(layer, "52.66.1.2"), client(layer, "172.20.0.9")
r = out.get("/api/x"); check("no file: an outside call is refused", r.status_code == 401 and r.headers["x-login"] == "needed")
check("no file: the server's own call passes", own.get("/api/x").status_code == 200)
check("no file: signing in is not possible", out.post("/api/auth/login", json={"password": "x"}).status_code == 503)
f.write_text(json.dumps(al.make_state(PW, enabled=False))); layer._looked = 0
check("switched off: outside calls pass as today", out.get("/api/x").status_code == 200)
f.write_text(json.dumps(al.make_state(PW))); layer._looked = 0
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
check("me: not signed in", out.get("/api/auth/me").json() == {"signed_in": False, "until": None})
r = out.post("/api/auth/login", json={"password": "wrong"}); check("wrong password", r.status_code == 401 and "set-cookie" not in r.headers)
check("a form from another website is refused", out.post("/api/auth/login", data={"password": PW}).status_code == 415)
check("broken JSON", out.post("/api/auth/login", content=b"{", headers={"content-type": "application/json"}).status_code == 400)
check("too long a body", out.post("/api/auth/login", content=b"{" + b" " * 5000, headers={"content-type": "application/json"}).status_code == 400)
r = out.post("/api/auth/login", json={"password": PW}); cs = r.headers.get_list("set-cookie")
check("right password signs in", r.status_code == 200 and len(cs) == 2)
check("cookie marks", "HttpOnly" in cs[0] and all("Secure" in c and "SameSite=Lax" in c and "Max-Age=2592000" in c for c in cs) and "HttpOnly" not in cs[1])
check("signed in: calls pass", out.get("/api/x").status_code == 200 and out.get("/docs").status_code == 200)
check("signed in: a live stream passes whole", out.get("/api/stream").text.count("data:") == 3)
with out.websocket_connect("/ws/market-data", headers={"cookie": f"{al.COOKIE}={out.cookies[al.COOKIE]}"}) as w: check("signed in: websocket passes", w.receive_text() == "hello")
check("me: signed in for 30 days", abs(out.get("/api/auth/me").json()["until"] - time.time() - al.KEEP_S) < 5)
tok = out.cookies[al.COOKIE]; body, _, sig = tok.rpartition(".")
other = client(layer, "9.9.9.9")
for name, t in (("another signature", body + "." + "0" * 64), ("a longer end date", str(int(body.split('.')[0]) + 9999) + "." + body.split('.')[1] + "." + sig), ("no signature", body), ("empty", ""), ("odd signs", "é.é.é")):
    check(f"a cookie with {name} is refused", other.get("/api/x", headers=[(b"cookie", f"{al.COOKIE}={t}".encode("latin-1"))]).status_code == 401)
old = f"{int(time.time()) - 5}.abc"; import hmac, hashlib
old += "." + hmac.new(json.loads(f.read_text())["key"].encode(), old.encode(), hashlib.sha256).hexdigest()
check("a cookie past its end is refused", other.get("/api/x", headers={"cookie": f"{al.COOKIE}={old}"}).status_code == 401)
check("the cookie also works beside others", other.get("/api/x", headers={"cookie": f"a=b; {al.COOKIE}=bad.1.2; {al.COOKIE}={tok}; z=1"}).status_code == 200)
check("change needs the sign-in", other.post("/api/auth/change", json={"password": PW, "new": "0123456789ab"}).status_code == 401)
check("change needs the old password", out.post("/api/auth/change", json={"password": "no", "new": "0123456789ab"}).status_code == 401)
check("change: too short", out.post("/api/auth/change", json={"password": PW, "new": "short"}).status_code == 400)
second = client(layer, "7.7.7.7"); second.post("/api/auth/login", json={"password": PW}); check("second device in", second.get("/api/x").status_code == 200)
check("change works", out.post("/api/auth/change", json={"password": PW, "new": "a new pass 123"}).status_code == 200 and out.get("/api/x").status_code == 200)
check("change signs the other device out", second.get("/api/x").status_code == 401)
check("the old password is dead", second.post("/api/auth/login", json={"password": PW}).status_code == 401)
check("the new one works", second.post("/api/auth/login", json={"password": "a new pass 123"}).status_code == 200)
check("the password is not in the file", "a new pass" not in f.read_text() and (os.name == "nt" or oct(f.stat().st_mode)[-3:] == "600"))
check("sign out here", second.post("/api/auth/logout", json={}).status_code == 200 and second.get("/api/x").status_code == 401 and out.get("/api/x").status_code == 200)
check("sign out everywhere needs the sign-in", other.post("/api/auth/logout", json={"everywhere": True}).status_code == 401)
check("sign out everywhere", out.post("/api/auth/logout", json={"everywhere": True}).status_code == 200 and client(layer, "5.5.5.5").get("/api/x", headers={"cookie": f"{al.COOKIE}={tok}"}).status_code == 401)
bad = client(layer, "3.3.3.3"); codes = [bad.post("/api/auth/login", json={"password": "no"}).status_code for _ in range(12)]
check("ten wrong tries, then a pause", codes == [401] * 10 + [429] * 2, codes)
check("the pause holds for the right password too", bad.post("/api/auth/login", json={"password": "a new pass 123"}).status_code == 429)
fake = client(layer, "6.6.6.6"); codes = [fake.post("/api/auth/login", json={"password": "no"}, headers={"x-real-ip": f"10.0.{i}.1"}).status_code for i in range(45)]
check("made-up names: paused after 40 tries of one address", codes == [401] * 40 + [429] * 5, codes)
check("a deep body is refused, not an error", out.post("/api/auth/login", content=b"[" * 4090, headers={"content-type": "application/json"}).status_code == 400)
check("half a character is refused, not an error", out.post("/api/auth/login", content=b'{"password":"\\ud800"}', headers={"content-type": "application/json"}).status_code == 400)
check("another caller is not paused", client(layer, "4.4.4.4").post("/api/auth/login", json={"password": "a new pass 123"}).status_code == 200)
f.write_text("{broken"); layer._looked = 0
check("a broken file refuses outside calls", client(layer, "4.4.4.4").get("/api/x").status_code == 401 and own.get("/api/x").status_code == 200)
log = (tmp / ".app_login_log.jsonl").read_text(); check("the log has no password", "pass 123" not in log and PW not in log and log.count("wrong password") >= 11)
t = time.perf_counter(); f.write_text(json.dumps(al.make_state(PW))); layer._looked = 0; layer.state()
for _ in range(20000): layer._until({"headers": [(b"cookie", f"{al.COOKIE}={tok}".encode())]}, layer.state())
print(f"time of one check: {(time.perf_counter() - t) / 20000 * 1e6:.0f} microseconds"); print(n, "checks passed")
