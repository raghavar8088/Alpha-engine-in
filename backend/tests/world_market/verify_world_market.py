"""Verify World Market Info (app.services.world_market and its API) against a throwaway MongoDB. No network.

Run:  python backend/tests/world_market/verify_world_market.py
      (WMI_TEST_MONGO=mongodb://host:port to use another server; default 127.0.0.1:27017)

Everything is written to a database named wmi_test_<random>, dropped at the end. The production databases are never
touched: the app's auth dependency (whose module opens the production client at import) is replaced by a stub before
the router is imported, and FACTORY_MONGO_URL / MONGO_URL are not read. Web pages, YouTube and the Anthropic API are
faked; the SSRF guard is tested with a fake DNS resolver and a mock HTTP transport.

What this pins down:
  seed      - the curated files validate; import is idempotent; a change keeps the old version; an item removed from
              the files is retired, never deleted, and comes back; owner fields survive; an invalid seed imports nothing
  schema    - rule labels (stated needs a source, unspecified has no value, proposed is the researcher's), lifecycle,
              excerpt length, rules from an inaccessible transcript, duplicate segment starts, variant rules
  citations - every stored quote is found in what the module stores for its source; an invented quote is caught
  jobs      - idempotency keys, leases, restart recovery from a checkpoint, a lost lease, back-off, attempt limit,
              pause/resume/cancel, the bounded request queue
  worker    - the collection switch, one scheduled job per slot, the knowledge-base import job, a network failure
              retried, a refused URL blocked
  ssrf      - internal, private, link-local, mapped, single-label, non-standard-port, credentialed and non-http URLs;
              a redirect into the private network; content types; the byte cap; redirect loops
  documents - a page imported, unchanged, changed (a new version, the old kept), then gone (not_found, versions kept);
              a refused page recorded as blocked with no text
  videos    - a URL import is metadata only and says so; a handle is refused; a pasted transcript becomes timed
              segments and nothing is marked as stated; a curated video is never overwritten
  quality   - the liquidity start and single-price bars; analyses start at the liquidity start and say so
  search/ask- lexical search (English and Hindi transcript words); answers only from stored claims, each citation
              resolving to a stored source; gaps; AI wording off without a key, refused over budget, and citations
              outside the evidence dropped; no tools are given to the model
  views     - overview, taxonomy coverage (66 of 69 topics), dataset quality, item resolution, exports
  access    - the write key: required, wrong keys recorded, locked after too many
  api       - reads open; writes need the key; a private URL refused at request time; the collection switch
  isolation - no module imports trading, order or credential code; the Delta client it uses has no order calls"""

from __future__ import annotations

import asyncio
import copy
import ipaddress
import json
import os
import re
import secrets
import socket
import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]                   # backend/
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research" / "world_market_info"))
MONGO = os.getenv("WMI_TEST_MONGO", "mongodb://127.0.0.1:27017")
DBN = f"wmi_test_{secrets.token_hex(4)}"
os.environ["WMI_MONGO_URL"] = MONGO
os.environ["WMI_MONGO_DB"] = DBN
for k in ("FACTORY_MONGO_URL", "ANTHROPIC_API_KEY"):
    os.environ.pop(k, None)

# the app's auth dependency imports app.core.db, which opens the PRODUCTION client: stub it first
_deps = types.ModuleType("app.api.deps")


async def _user():
    return {"email": "test@local"}


_deps.get_current_user = _user
sys.modules["app.api.deps"] = _deps

from app.services.world_market import config as C  # noqa: E402
from app.services.world_market import store, schema as S, seed as SEED, jobs as J, worker as W  # noqa: E402
from app.services.world_market import urlguard as UG, ingest as I, quality as Q, analyses as A  # noqa: E402
from app.services.world_market import collectors as K, access as AC  # noqa: E402
from app.services.world_market.store import col  # noqa: E402

assert C.DB_URL == MONGO and C.DB_NAME == DBN, "the module must point at the throwaway test database"
C.HOST_MIN_INTERVAL_S = 0.0                                  # no politeness delay against the mock transport

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, cond, detail="") -> bool:
    ok = bool(cond)
    RESULTS.append((name, ok, str(detail)))
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"   [{str(detail)[:300]}]"))
    return ok


def fake_resolve(host, port, proto=0, **_):
    """A DNS stand-in: IP literals resolve to themselves; a few names to fixed addresses; anything else fails."""
    try:
        ipaddress.ip_address(host)
        ip = host
    except ValueError:
        ip = {"public.example.org": "93.184.216.34", "evil.example.org": "10.0.0.7",
              "mapped.example.org": "::ffff:127.0.0.1", "meta.example.org": "169.254.169.254"}.get(host)
        if ip is None:
            raise socket.gaierror(f"unknown host {host}")
    fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
    return [(fam, socket.SOCK_STREAM, 6, "", (ip, port) if fam == socket.AF_INET else (ip, port, 0, 0))]


def resp(url, status=200, ctype="text/html", body=b""):
    return {"url": url, "final_url": url, "status": status, "content_type": ctype, "body": body, "truncated": False,
            "redirects": [], "elapsed_s": 0.0, "headers": {}}


db = store.sdb(MONGO, DBN)
FILES = SEED.load_seed()
TOT = {k: len(v) for k, v in FILES.items()}


# ================================================================================================= seed + schema
def t_seed():
    check("seed: the curated knowledge-base files validate (items and references)", SEED.check_seed(FILES) == [],
          SEED.check_seed(FILES)[:5])
    check("seed: indexes are created without problems", store.ensure_indexes_sync(db) == [])
    r1 = SEED.import_seed(db, copy.deepcopy(FILES))
    check("seed: the first import creates every item",
          r1["ok"] and all(r1["counts"][k]["new"] == TOT[k] for k in TOT), r1.get("counts"))
    nseg = sum(len(v.get("segments") or []) for v in FILES["videos"])
    check("seed: every video's cited moments become stored segments",
          col(db, "segments").count_documents({"origin": "seed"}) == nseg)
    r2 = SEED.import_seed(db, copy.deepcopy(FILES))
    check("seed: re-importing the same files changes nothing",
          all(c["new"] == 0 and c["changed"] == 0 and c["unchanged"] == TOT[k] for k, c in r2["counts"].items()),
          r2["counts"])
    s3 = copy.deepcopy(FILES)
    cl = s3["claims"][0]
    cl["explanation"] += " (edited in a test)"
    col(db, "claims").update_one({"_id": cl["id"]}, {"$set": {"review_log": [{"t": 1, "by": "owner"}]}})
    r3 = SEED.import_seed(db, s3)
    doc = col(db, "claims").find_one({"_id": cl["id"]})
    check("seed: a changed item gets version 2 and its earlier version is kept",
          r3["counts"]["claims"]["changed"] == 1 and doc["version"] == 2
          and col(db, "revisions").count_documents({"item_id": cl["id"], "version": 1}) == 1)
    check("seed: fields the owner maintains survive a re-import", doc.get("review_log") == [{"t": 1, "by": "owner"}])
    s4 = copy.deepcopy(s3)
    gone = s4["events"].pop()
    r4 = SEED.import_seed(db, s4)
    g = col(db, "events").find_one({"_id": gone["id"]})
    check("seed: an item removed from the files is retired, never deleted",
          r4["counts"]["events"]["retired"] == 1 and g is not None and g.get("retired") is True)
    r5 = SEED.import_seed(db, s3)
    check("seed: a retired item that returns is restored", r5["counts"]["events"]["restored"] == 1
          and not col(db, "events").find_one({"_id": gone["id"]}).get("retired"))
    s6 = copy.deepcopy(s3)
    s6["claims"].append(copy.deepcopy(s6["claims"][1]))
    before = col(db, "claims").count_documents({})
    r6 = SEED.import_seed(db, s6)
    check("seed: a duplicate id makes the whole import fail, importing nothing",
          not r6["ok"] and any("appears twice" in e for e in r6["errors"])
          and col(db, "claims").count_documents({}) == before)
    s7 = copy.deepcopy(s3)
    s7["claims"][2]["evidence"][0]["source_id"] = "src.nowhere-to-be-found"
    r7 = SEED.import_seed(db, s7)
    check("seed: a claim citing an unknown source is refused", not r7["ok"]
          and any("unknown source src.nowhere-to-be-found" in e for e in r7["errors"]))


def t_schema():
    card = copy.deepcopy(next(c for c in FILES["cards"] if not c.get("is_variant")))
    ref = {"source_id": card["sources"][0]["source_id"], "locator": "00:10"}

    def errs(kind, x):
        return " | ".join(S.validate(kind, x))
    b = copy.deepcopy(card); b["entry"] = {"value": "a close above the high", "label": "stated"}
    check("schema: a 'stated' rule without its source is refused", "source_ref" in errs("cards", b))
    b = copy.deepcopy(card); b["stop"] = {"value": "1%", "label": "unspecified"}
    check("schema: an 'unspecified' rule cannot carry a value", "unspecified rule has no value" in errs("cards", b))
    b = copy.deepcopy(card); b["stop"] = {"value": "1%", "label": "proposed"}
    check("schema: a 'proposed' rule must be marked as the researcher's", "by='researcher'" in errs("cards", b))
    b = copy.deepcopy(card); b["lifecycle"] = "evaluated"
    check("schema: a card cannot be 'evaluated' without its experiments", "cannot be evaluated" in errs("cards", b))
    b = copy.deepcopy(card); b.pop("exit")
    check("schema: a missing rule must be labelled, not left out", "exit is missing" in errs("cards", b))
    v = copy.deepcopy(next(c for c in FILES["cards"] if c.get("is_variant")))
    v["entry"] = {"value": "changed", "label": "stated", "source_ref": ref, "changed": True}
    check("schema: a changed rule in a researcher variant cannot be labelled 'stated'",
          "cannot be labelled stated" in errs("cards", v))
    c = copy.deepcopy(FILES["claims"][0]); c["evidence"][0]["excerpt"] = "x" * 700
    check("schema: a stored excerpt is at most 600 characters (an excerpt, not a copy)", "at most 600" in errs("claims", c))
    c = copy.deepcopy(FILES["claims"][0]); c["class"] = "proven"
    check("schema: a claim's class is one of the fixed evidence classes", "class 'proven'" in errs("claims", c))
    vid = copy.deepcopy(FILES["videos"][0]); vid["access"]["transcript"] = "none"
    vid["rules"] = [{"text": "buy the dip", "label": "stated", "at_s": 3}]
    check("schema: no rules from a video whose transcript was not accessed",
          "transcript was not accessed" in errs("videos", vid))
    vid = copy.deepcopy(FILES["videos"][0]); vid["segments"].append(copy.deepcopy(vid["segments"][0]))
    check("schema: two segments of one video cannot start in the same second", "second segment starts" in errs("videos", vid))
    vid = copy.deepcopy(next(x for x in FILES["videos"] if x.get("rules")))
    vid["rules"][0] = {k: v for k, v in vid["rules"][0].items() if k != "at_s"} | {"label": "stated"}
    check("schema: a stated rule from a video needs its timestamp", "needs at_s" in errs("videos", vid))


def t_citations():
    import kb_build
    check("citations: every stored quote is found in its source's stored text (claims and cards)",
          kb_build.quote_problems(FILES) == [], kb_build.quote_problems(FILES)[:3])
    t = copy.deepcopy(FILES)
    e = t["claims"][0]["evidence"][0]
    e.update(excerpt="a sentence that no stored source contains (xyzzy)", extraction="verbatim")
    check("citations: an invented quote is caught", len(kb_build.quote_problems(t)) == 1)
    vids = {v["id"] for v in FILES["videos"]}
    cites = [e for c in FILES["claims"] for e in c["evidence"] if e["source_id"] in vids]
    check("citations: every claim quote from a video carries its timestamp (at_s)",
          cites and all(isinstance(e.get("at_s"), int) for e in cites))
    check("citations: no card is evaluated or a paper candidate (no experiment has been run)",
          all(c["lifecycle"] not in ("evaluated", "paper_candidate") for c in FILES["cards"]))


# ======================================================================================================= jobs
def t_jobs():
    url = "https://public.example.org/a"
    j, made = J.enqueue_sync(db, "source_import", {"url": url}, J.url_key("source_import", url), created_by="test")
    j2, made2 = J.enqueue_sync(db, "source_import", {"url": url}, J.url_key("source_import", url), created_by="test")
    check("jobs: the same request twice is one job (idempotency key)", made and not made2 and j2["_id"] == j["_id"])
    a = J.claim(db, "worker-a")
    check("jobs: a claim takes the job with a lease", a and a["_id"] == j["_id"] and a["state"] == "processing"
          and a["attempts"] == 1 and a["lease_owner"] == "worker-a")
    J.beat(db, a, done=3, total=10, checkpoint={"page": 3}, http=2)
    col(db, "jobs").update_one({"_id": a["_id"]}, {"$set": {"lease_until": time.time() - 1}})     # worker-a died
    b = J.claim(db, "worker-b")
    check("jobs: a job whose worker died is taken over from its checkpoint",
          b and b["_id"] == a["_id"] and b["checkpoint"] == {"page": 3} and b["attempts"] == 2
          and b["lease_owner"] == "worker-b" and b["cost"]["http_requests"] == 2)
    check("jobs: the old worker learns it lost the job", J.beat(db, a)["lost"] is True)
    st = J.retry_or_fail(db, b, "network unreachable")
    jj = col(db, "jobs").find_one({"_id": b["_id"]})
    check("jobs: a transient failure is retried with back-off", st == "queued" and jj["next_run_at"] > time.time() + 30)
    check("jobs: a backed-off job is not claimed before its time", J.claim(db, "worker-c") is None)
    col(db, "jobs").update_one({"_id": b["_id"]}, {"$set": {"next_run_at": 0, "attempts": C.MAX_ATTEMPTS}})
    check("jobs: a job past its attempt limit fails instead of running again",
          J.claim(db, "worker-c") is None and col(db, "jobs").find_one({"_id": b["_id"]})["state"] == "failed")


# ===================================================================================================== worker
def t_worker():
    col(db, "settings").update_one({"_id": "settings"}, {"$set": {"collection_on": False}}, upsert=True)
    n0 = col(db, "jobs").count_documents({})
    check("worker: with collection OFF a pass does nothing", W.pass_once(db) == "off"
          and col(db, "jobs").count_documents({}) == n0)
    col(db, "settings").update_one({"_id": "settings"}, {"$set": {"collection_on": True}})
    check("worker: a schedule set to 0 is off", W.schedule(db, {"schedules": {k: 0 for k in C.SCHEDULED}}) == 0)
    t0 = 1_800_000_000.0
    n1, n2 = W.schedule(db, {}, t=t0), W.schedule(db, {}, t=t0)
    check("worker: one scheduled job per time slot", n1 == len(C.SCHEDULED) and n2 == 0, (n1, n2))
    col(db, "jobs").update_many({"created_by": "worker", "kind": {"$ne": "kb_seed"}}, {"$set": {"state": "cancelled"}})
    col(db, "settings").update_one({"_id": "settings"}, {"$set": {"schedules": {k: 0 for k in C.SCHEDULED}}})
    made = W.seed_check(db)          # the files differ from the last (edited) import
    out = W.pass_once(db)
    st = col(db, "settings").find_one({"_id": "settings"})
    check("worker: changed knowledge-base files are imported by a kb_seed job",
          made and out == "completed" and st["seed"]["digest"] == SEED.digest(SEED.load_seed()))
    check("worker: the worker writes a heartbeat", st.get("worker", {}).get("state") == "idle")
    orig = K.market_snapshot

    def down(*a, **k):
        raise ConnectionError("no route to host")
    K.market_snapshot = down
    try:
        J.enqueue_sync(db, "market_snapshot", {}, "test:snapshot", created_by="test", priority=50)
        job = J.claim(db, "worker-t")
        out = W.run(db, job)
        check("worker: a network failure is retried, not lost", out == "queued"
              and col(db, "jobs").find_one({"_id": job["_id"]})["state"] == "queued")
    finally:
        K.market_snapshot = orig
    col(db, "jobs").update_one({"_id": job["_id"]}, {"$set": {"state": "cancelled"}})
    J.enqueue_sync(db, "source_import", {"url": "http://169.254.169.254/latest/meta-data/"}, "test:meta",
                   created_by="test", priority=50)
    job = J.claim(db, "worker-t")
    out = W.run(db, job)
    jd = col(db, "jobs").find_one({"_id": job["_id"]})
    check("worker: a refused URL ends the job as blocked, with the reason", out == "blocked"
          and "non-public" in (jd.get("blocked_reason") or ""), jd.get("blocked_reason"))


# ======================================================================================================= ssrf
def t_ssrf():
    blocked = ["http://localhost/", "http://mongodb:27017/", "http://backend/", "http://127.0.0.1/",
               "http://169.254.169.254/latest/meta-data/", "http://[::1]/", "http://10.1.2.3/", "http://192.168.1.1/",
               "http://172.17.0.1/", "http://100.64.0.1/", "ftp://public.example.org/x", "file:///etc/passwd",
               "http://user:pw@public.example.org/", "https://public.example.org:8443/", "http://svc.internal/",
               "http://0x7f000001/", "http://2130706433/", "http://evil.example.org/", "http://mapped.example.org/",
               "http://meta.example.org/", "http://no-such-host.example.org/", "javascript:alert(1)"]
    bad = []
    for u in blocked:
        try:
            UG.check_url(u, resolve=fake_resolve)
            bad.append(u)
        except UG.Blocked:
            pass
    check("ssrf: internal, private, metadata, mapped, credentialed, odd-port and non-http URLs are refused",
          not bad, bad)
    try:
        ok = UG.check_url("https://public.example.org/page?x=1", resolve=fake_resolve)
    except UG.Blocked as exc:
        ok = str(exc)
    check("ssrf: a public https URL is allowed", ok == "https://public.example.org/page?x=1", ok)
    import httpx

    def handler(req):
        p = req.url.path
        if p == "/redir":
            return httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})
        if p == "/img":
            return httpx.Response(200, headers={"content-type": "image/png"}, content=b"\x89PNG....")
        if p == "/big":
            return httpx.Response(200, headers={"content-type": "text/plain"}, content=b"a" * 5000)
        if p == "/loop":
            return httpx.Response(302, headers={"location": "/loop"})
        return httpx.Response(200, headers={"content-type": "text/html"}, content=b"<html><body>ok</body></html>")
    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)

    def refused(path, **kw):
        try:
            UG.fetch(f"https://public.example.org{path}", client=client, resolve=fake_resolve, **kw)
            return None
        except UG.Blocked as exc:
            return str(exc)
    check("ssrf: a redirect into the private network is refused at the hop", "non-public" in (refused("/redir") or ""))
    check("ssrf: a content type outside the list is refused", "content type" in (refused("/img") or ""))
    check("ssrf: a redirect loop is cut off", "redirects" in (refused("/loop") or ""))
    r = UG.fetch("https://public.example.org/big", client=client, resolve=fake_resolve, max_bytes=1000)
    check("ssrf: a body over the cap is cut and marked truncated", r["truncated"] and len(r["body"]) == 1000)


# ================================================================================================== documents
def t_documents():
    orig = I.urlguard.fetch
    state = {"v": 1, "gone": False, "status": 200}

    def fake_fetch(url, **kw):
        if state["gone"]:
            return resp(url, 404, body=b"")
        if state["status"] != 200:
            return resp(url, state["status"], body=b"<html>forbidden</html>")
        body = (f"<html><head><title>Funding note</title><meta name='description' content='A test page'></head>"
                f"<body><nav>menu</nav><main><h1>Funding</h1><p>Version {state['v']}: funding is exchanged between "
                f"traders.</p><script>alert('x')</script></main></body></html>").encode()
        return resp(url, 200, body=body)
    I.urlguard.fetch = fake_fetch
    try:
        u = "https://public.example.org/funding-note"
        r1 = I.source_import(db, u, "BTC", {"kind": "education", "categories": ["derivatives", "not_a_category"]})
        sid = r1["source_id"]
        d = col(db, "sources").find_one({"_id": sid})
        check("documents: a new page becomes an unreviewed, unassessed source with version 1",
              r1["outcome"] == "new source" and r1["version"] == 1 and d["review"]["status"] == "unreviewed"
              and d["authority"] == "unassessed" and d["categories"] == ["derivatives"])
        check("documents: scripts and navigation are stripped from the stored text",
              "alert" not in d["text_sample"] and "menu" not in d["text_sample"] and "Version 1" in d["text_sample"])
        r2 = I.source_import(db, u, "BTC")
        check("documents: the same page again is 'unchanged' (no new version)", r2["outcome"] == "unchanged"
              and col(db, "source_versions").count_documents({"source_id": sid}) == 1)
        state["v"] = 2
        r3 = I.source_import(db, u, "BTC")
        check("documents: a changed page gets a new version and the old one is kept",
              r3["outcome"] == "new version" and r3["version"] == 2
              and col(db, "source_versions").count_documents({"source_id": sid}) == 2)
        state["gone"] = True
        r4 = I.source_import(db, u, "BTC")
        d = col(db, "sources").find_one({"_id": sid})
        check("documents: a page that disappears is marked not_found and its versions stay",
              r4["access"] == "not_found" and d["access_status"] == "not_found"
              and col(db, "source_versions").count_documents({"source_id": sid}) == 2)
        state.update(gone=False, status=403)
        r5 = I.source_import(db, "https://public.example.org/members-only", "BTC")
        d = col(db, "sources").find_one({"_id": r5["source_id"]})
        check("documents: a refused page is recorded as blocked, with no text and no version",
              r5["access"] == "blocked" and d["access_status"] == "blocked" and not d["text_sample"]
              and col(db, "source_versions").count_documents({"source_id": r5["source_id"]}) == 0)
        # the weekly refresh updates the curated record itself (found on the box, 29 Nov: it used to add a duplicate
        # 'src.web-...' source for every curated page it re-checked)
        state.update(gone=False, status=200, v=7)
        n0 = col(db, "sources").count_documents({})
        cur = col(db, "sources").find_one({"origin": "seed", "url": {"$regex": "^https://"}})
        out = I.source_refresh(db, "BTC", {"todo": [cur["_id"]]}, beat=lambda **k: {})
        after = col(db, "sources").find_one({"_id": cur["_id"]})
        check("documents: the weekly refresh updates a curated source in place (no duplicate; curated text kept)",
              col(db, "sources").count_documents({}) == n0 and out["checked"] == 1 and out["counts"]["changed"] == 1
              and after["refresh"]["result"] == "changed" and after["summary"] == cur["summary"]
              and after["excerpts"] == cur["excerpts"] and after["access_status"] == cur["access_status"]
              and col(db, "source_versions").count_documents({"source_id": cur["_id"]}) == 1)
        r6 = I.source_import(db, cur["url"], "BTC")
        check("documents: importing a URL that is already a curated source adds no duplicate",
              r6["source_id"] == cur["_id"] and col(db, "sources").count_documents({}) == n0)
        # a re-check in which one page refuses the reader is still a COMPLETED job: the refusal is a count, not the
        # job's state (found on the box, 29 Nov: such runs ended 'blocked')
        other = col(db, "sources").find_one({"origin": "seed", "url": {"$regex": "^https://"}, "_id": {"$ne": cur["_id"]}})

        def fetch2(url, **kw):
            if url == other["url"]:
                raise UG.Blocked("refused in a test")
            return fake_fetch(url)
        I.urlguard.fetch = fetch2
        j, _ = J.enqueue_sync(db, "source_refresh", {}, "test:refresh", created_by="test", priority=60)
        col(db, "jobs").update_one({"_id": j["_id"]}, {"$set": {"checkpoint": {"todo": [cur["_id"], other["_id"]]}}})
        outcome = W.run(db, J.claim(db, "worker-r"))
        jd = col(db, "jobs").find_one({"_id": j["_id"]})
        check("documents: a re-check with a refused page completes, the refusal counted",
              outcome == "completed" and jd["state"] == "completed" and jd["result"]["checked"] == 2
              and jd["result"]["counts"]["blocked"] == 1, jd.get("result"))
    finally:
        I.urlguard.fetch = orig


# ===================================================================================================== videos
def t_videos():
    orig = I.urlguard.fetch

    def fake_fetch(url, **kw):
        if "oembed" in url:
            return resp(url, 200, "application/json", json.dumps(
                {"title": "Test video", "author_name": "Test channel", "author_url": "https://www.youtube.com/@t"}).encode())
        return resp(url, 404)
    I.urlguard.fetch = fake_fetch
    try:
        r = I.youtube_import(db, "https://www.youtube.com/watch?v=AbCdEfGhIjK", "BTC")
        v = col(db, "videos").find_one({"_id": "yt.AbCdEfGhIjK"})
        check("videos: a URL import stores metadata only and says why there is no transcript",
              r["metadata_only"] and v["access"]["transcript"] == "none" and v["extraction"]["status"] == "not_extracted"
              and "cannot download" in v["transcript"]["note"] and v["access"]["frames"] == "not_inspected")
        check("videos: a channel handle is refused rather than guessed",
              "blocked" in I.youtube_import(db, "https://www.youtube.com/@somechannel", "BTC"))
        seeded = FILES["videos"][0]
        before = col(db, "videos").find_one({"_id": seeded["id"]})
        r3 = I.youtube_import(db, f"https://youtu.be/{seeded['video_id']}", "BTC")
        after = col(db, "videos").find_one({"_id": seeded["id"]})
        check("videos: a curated video is never overwritten by a URL import",
              "already stored" in r3["outcome"] and after["summary"] == before["summary"]
              and after["rules"] == before["rules"])
        tr = "[00:01] funding is paid every eight hours\n[00:01] (same second)\nmore words\n[00:09] the second line"
        r4 = I.transcript_import(db, "yt.AbCdEfGhIjK", tr, "en", "pasted by the owner")
        segs = list(col(db, "segments").find({"video_id": "yt.AbCdEfGhIjK", "origin": "user"}).sort("start_s", 1))
        v = col(db, "videos").find_one({"_id": "yt.AbCdEfGhIjK"})
        check("videos: a pasted transcript becomes timed segments (same-second lines merged)",
              r4["segments"] == 2 and len(segs) == 2 and segs[0]["start_s"] == 1 and "same second" in segs[0]["text"]
              and segs[0]["url"].endswith("&t=1s"))
        check("videos: a user transcript is marked unverified and nothing is extracted or 'stated' automatically",
              v["access"]["transcript"] == "user_supplied" and v["transcript"]["quality"].startswith("unverified")
              and v["extraction"]["status"] == "transcript_available_not_extracted" and v["rules"] == [])
        check("videos: a transcript for an unknown video is refused",
              "blocked" in I.transcript_import(db, "yt.ZZZZZZZZZZZ", tr, "en", ""))
    finally:
        I.urlguard.fetch = orig


# ==================================================================================================== quality
def t_quality():
    import numpy as np
    ds = "delta_india:BTCUSD:1h"
    day0 = 1_704_067_200                             # 2024-01-01 00:00 UTC
    rng = np.random.default_rng(1)
    rows, price = [], 40_000.0
    for h in range(170 * 24):
        t = day0 + h * 3600
        if h < 40 * 24:                              # 40 days of an empty book: single-price bars, a few contracts
            rows.append({"ds": ds, "t": t, "o": price, "h": price, "l": price, "c": price, "v": 3.0})
            continue
        o = price
        price = price * float(np.exp(rng.normal(0, 0.006)))
        rows.append({"ds": ds, "t": t, "o": o, "h": max(o, price) * 1.001, "l": min(o, price) * 0.999, "c": price,
                     "v": 10_000.0})
    col(db, "bars").insert_many(rows)
    tt = [r["t"] for r in rows]
    ls = Q.liquid_start(tt, [r["h"] for r in rows], [r["l"] for r in rows], [r["v"] for r in rows], 3600, 100_000)
    check("quality: the liquidity start is the first day of 30 liquid days", ls == day0 + 40 * 86400, ls)
    d = K.describe_dataset(db, ds)
    check("quality: the dataset record counts single-price bars and states the liquidity rule",
          d["flat_bars"] == 40 * 24 and d["liquid_from"] == day0 + 40 * 86400 and "100,000" in d["liquidity_rule"])
    out = A.run_all(db)
    exps = list(col(db, "experiments").find({"latest": True}))
    starts = {e["dataset"].get("analysis_start") for e in exps}
    check("quality: the analyses run and start at the liquidity start, saying so",
          exps and starts == {"2024-02-10T00:00:00Z"}
          and all(e["dataset"].get("excluded_bars_before_start") == 40 * 24 for e in exps), (len(exps), starts))
    check("quality: every analysis is labelled descriptive and in-sample, with its limits",
          exps and all("in-sample" in e["oos_status"] and e.get("limitations") for e in exps))
    # the variance-ratio z must detect real persistence: strongly autocorrelated daily returns give a large z
    ar = np.zeros(1200)
    eps = np.random.default_rng(3).normal(0, 0.01, 1200)
    for i in range(1, 1200):
        ar[i] = 0.5 * ar[i - 1] + eps[i]
    hourly = {"t": np.array([day0 + h * 3600 for h in range(1200 * 24)], dtype=np.int64)}
    closes = np.repeat(40_000 * np.exp(np.cumsum(ar)), 24)
    hourly.update(o=closes, h=closes * 1.001, l=closes * 0.999, c=closes, v=np.full(len(closes), 1e4))
    vr = A.a_trend_persistence(hourly, {"id": "synthetic"}, np.random.default_rng(7))["results"]["variance_ratio"]
    check("quality: the variance-ratio test detects real persistence (VR(2) > 1 with z > 3)",
          vr["2"]["vr"] > 1.3 and vr["2"]["z_robust"] > 3, vr["2"])
    check("quality: analyses without their data report it instead of inventing it",
          out.get("funding_vs_returns") == "not enough data yet" and out.get("cross_market_gold") == "not enough data yet",
          {k: out.get(k) for k in ("funding_vs_returns", "cross_market_gold")})


# ============================================================================================ async: views & API
class _Block:
    def __init__(self, text):
        self.type, self.text = "text", text


class FakeAnthropicModule(types.ModuleType):
    """Stands in for the anthropic package: records the request and answers with chosen citations."""
    def __init__(self, citations):
        super().__init__("anthropic")
        mod = self
        mod.calls = []

        class BadRequestError(Exception):
            pass

        class _Messages:
            async def create(self, **kw):
                mod.calls.append(kw)
                return types.SimpleNamespace(
                    content=[_Block(json.dumps({"answer": "Funding is exchanged between traders [1].",
                                                "citations": citations, "insufficient": False}))],
                    stop_reason="end_turn", model="claude-sonnet-5-5",
                    usage=types.SimpleNamespace(input_tokens=1000, output_tokens=100))

        class AsyncAnthropic:
            def __init__(self, **kw):
                self.messages = _Messages()
                self.beta = types.SimpleNamespace(messages=_Messages())
        mod.AsyncAnthropic, mod.BadRequestError = AsyncAnthropic, BadRequestError


async def t_async():
    from motor.motor_asyncio import AsyncIOMotorClient
    from app.services.world_market import search as SR, ask as AK, views as VW, export as EX
    adb = AsyncIOMotorClient(MONGO)[DBN]
    store._adb = adb
    # ---- search
    r = await SR.search(adb, "BTC", "funding snapshot")
    check("search: finds funding claims, and says it is lexical", r["mode"].startswith("lexical")
          and any(x["type"] == "claims" for x in r["results"]))
    r = await SR.search(adb, "BTC", "phanding snaipashots")
    check("search: finds Hindi transcript moments (romanised)", any(x["type"] == "segments" for x in r["results"]))
    r = await SR.search(adb, "BTC", "liquidation", types=["claims"], claim_class="creator_claim")
    check("search: filters by evidence class", r["results"] and all(x["class"] == "creator_claim" for x in r["results"]))
    # ---- ask
    known = set(await col(adb, "sources").distinct("_id")) | set(await col(adb, "videos").distinct("_id"))
    a = await AK.ask(adb, "BTC", "When is funding paid on Delta India?")
    cites = [c for it in a["items"] for c in it["citations"]]
    check("ask: answers only from stored claims, every citation resolving to a stored source",
          a["items"] and a["mode"].startswith("extractive") and cites and all(c["source_id"] in known for c in cites))
    check("ask: keeps documented facts apart from other classes", "documented_fact" in a["groups"]
          and all(it["class"] == k for k, its in a["groups"].items() for it in its))
    check("ask: video citations link to the exact moment",
          any(c["url"] and "&t=" in c["url"] for c in cites if (c["source_id"] or "").startswith("yt.")))
    a = await AK.ask(adb, "BTC", "zzqx glorbnak unicorn")
    check("ask: says so when nothing is stored on a question", not a["items"]
          and any("no evidence" in g for g in a["gaps"]))
    a = await AK.ask(adb, "BTC", "funding", use_ai=True)
    check("ask: AI wording is off when the server has no key", a["ai"]["status"] == "not_configured")
    saved = sys.modules.get("anthropic")
    fake = FakeAnthropicModule(citations=[1, 999])
    sys.modules["anthropic"] = fake
    os.environ["ANTHROPIC_API_KEY"] = "test-key-not-real"
    try:
        await col(adb, "ai_usage").update_one({"day": AK._day()}, {"$set": {"usd": C.AI_DAILY_USD}}, upsert=True)
        a = await AK.ask(adb, "BTC", "funding", use_ai=True)
        check("ask: AI wording is refused once the daily budget is spent, without calling the model",
              a["ai"]["status"] == "budget" and not fake.calls)
        await col(adb, "ai_usage").delete_many({})
        a = await AK.ask(adb, "BTC", "funding", use_ai=True)
        kw = fake.calls[-1] if fake.calls else {}
        check("ask: citations outside the numbered evidence are dropped", a["ai"]["status"] == "ok"
              and a["ai"]["citations"] == [1] and a["ai"]["dropped_citations"] == [999], a["ai"])
        check("ask: the model gets no tools, untrusted-data instructions and a JSON schema",
              kw and "tools" not in kw and "untrusted" in kw["system"]
              and kw["output_config"]["format"]["type"] == "json_schema" and "<evidence>" in kw["messages"][0]["content"])
        u = await col(adb, "ai_usage").find_one({"day": AK._day()})
        check("ask: the call's cost is recorded against the daily budget", u and u["usd"] > 0 and u["calls"] == 1)
    finally:
        os.environ.pop("ANTHROPIC_API_KEY", None)
        if saved is None:
            sys.modules.pop("anthropic", None)
        else:
            sys.modules["anthropic"] = saved
    # ---- views and exports
    ov = await VW.overview(adb, "BTC")
    check("views: the overview counts the curated items", all(ov["counts"][k] >= TOT[k] for k in
                                                              ("claims", "concepts", "sources", "techniques", "cards")))
    tx = await VW.taxonomy(adb, "BTC")
    check("views: topic coverage is counted against the taxonomy (66 of 69, gaps shown)",
          tx["topics_total"] == 69 and tx["topics_covered"] == 66, (tx["topics_covered"], tx["topics_total"]))
    cv = await VW.coverage(adb, "BTC")
    dsq = [d for d in cv["datasets"] if d["_id"] == "delta_india:BTCUSD:1h"]
    check("views: dataset quality shows single-price bars and the liquidity start",
          dsq and dsq[0]["flat_bars"] == 960 and dsq[0]["liquid_from"])
    it = await VW.item(adb, "claims", "clm.delta-funding-schedule")
    check("views: a claim's sources all resolve", it and it["sources"] and not any(s.get("missing") for s in it["sources"]))
    it = await VW.item(adb, "cards", "card.golden-hours-orb-london")
    check("views: a variant card links its parent's sources", it and it.get("resolved_sources")
          and not any(s.get("missing") for s in it["resolved_sources"]))
    ej = await EX.cards_json(adb, "BTC")
    check("exports: the JSON export carries every card with labelled rules",
          len(ej["cards"]) == TOT["cards"] and all(c["entry"]["label"] in C.RULE_LABELS for c in ej["cards"]))
    md = await EX.cards_markdown(adb, "BTC")
    check("exports: the Markdown export names each rule's label and source", "Explicitly stated by source" in md
          and "Proposed by researcher" in md and "Unspecified" in md)
    # ---- jobs from the API side
    j, made = await J.enqueue(adb, "source_import", {"url": "https://public.example.org/q"}, "test:q", created_by="owner")
    ok1, _ = await J.request(adb, j["_id"], "pause")
    ok2, _ = await J.request(adb, j["_id"], "resume")
    ok3, _ = await J.request(adb, j["_id"], "cancel")
    ok4, why = await J.request(adb, j["_id"], "pause")
    check("jobs: pause, resume and cancel act on the job; a cancelled job cannot be paused",
          made and ok1 and ok2 and ok3 and not ok4 and "cancelled" in why)
    await col(adb, "jobs").delete_many({"created_by": "owner"})
    over = None
    try:
        for n in range(C.MAX_REQUESTS_PER_HOUR + 1):
            await J.enqueue(adb, "source_import", {"url": f"https://public.example.org/{n}"}, f"test:burst:{n}",
                            created_by="owner")
    except OverflowError as exc:
        over = str(exc)
    check("jobs: requested jobs are rate-limited (the queue is bounded)", over and "last hour" in over, over)
    await col(adb, "jobs").delete_many({"created_by": "owner"})
    # ---- the write key
    key = secrets.token_urlsafe(24)
    AC.set_key_sync(db, key)
    raw = (await col(adb, "settings").find_one({"_id": "settings"}))["write_key"]
    check("access: only a salted hash of the write key is stored", key not in json.dumps(raw, default=str)
          and raw["algo"] == "pbkdf2_sha256" and raw["iterations"] >= 100_000)
    ok, _ = await AC.check(adb, key)
    bad, why = await AC.check(adb, "wrong-key-value")
    check("access: the right key passes and a wrong key is refused and recorded", ok and not bad
          and await col(adb, "key_fails").count_documents({}) == 1)
    for _ in range(C.KEY_FAILS_PER_15MIN):
        await AC.check(adb, "wrong-key-value")
    locked, why = await AC.check(adb, key)
    check("access: too many wrong keys lock writes, even for the right key", not locked and "too many" in why)
    await col(adb, "key_fails").delete_many({})
    await t_api(adb, key)


async def t_api(adb, key):
    import httpx
    from fastapi import FastAPI
    from app.api.routes import world_market as R
    R.check_url = lambda u: UG.check_url(u, resolve=fake_resolve)       # no DNS in tests
    app = FastAPI()
    app.include_router(R.router)
    H = {"X-WMI-Key": key}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        r = await c.get("/api/wmi/BTC/overview")
        check("api: reads are open (overview)", r.status_code == 200 and r.json()["counts"]["claims"] >= TOT["claims"])
        r = await c.get("/api/wmi/jobs/list")
        check("api: the jobs list is not shadowed by the per-asset routes", r.status_code == 200, r.text[:200])
        r = await c.get("/api/wmi/ETH/overview")
        check("api: an asset that is not configured is a 404", r.status_code == 404)
        r = await c.get("/api/wmi/BTC/claims/clm.delta-funding-schedule")
        check("api: an item is returned with its sources", r.status_code == 200 and r.json().get("sources"))
        r = await c.get("/api/wmi/BTC/search", params={"q": "open interest"})
        check("api: search answers", r.status_code == 200 and r.json()["results"])
        r = await c.post("/api/wmi/BTC/ask", json={"question": "What is open interest?"})
        check("api: the extractive answer needs no key", r.status_code == 200 and r.json()["items"])
        r = await c.post("/api/wmi/BTC/ask", json={"question": "What is open interest?", "use_ai": True})
        check("api: an AI-worded answer needs the key", r.status_code == 403)
        body = {"kind": "source_import", "url": "https://public.example.org/new-page"}
        r = await c.post("/api/wmi/jobs", json=body)
        check("api: a write without the key is refused", r.status_code == 403)
        r = await c.post("/api/wmi/jobs", json=body, headers={"X-WMI-Key": "nope-nope-nope"})
        check("api: a write with a wrong key is refused", r.status_code == 403)
        await col(adb, "key_fails").delete_many({})
        r = await c.post("/api/wmi/jobs", json=body, headers=H)
        jid = (r.json().get("job") or {}).get("_id") if r.status_code == 200 else None
        check("api: a write with the key creates a queued job (nothing is fetched in the request)",
              r.status_code == 200 and r.json()["created"] and jid
              and (await col(adb, "jobs").find_one({"_id": jid}))["state"] == "queued", r.text[:200])
        r2 = await c.post("/api/wmi/jobs", json=body, headers=H)
        check("api: the same request returns the same job", r2.status_code == 200 and not r2.json()["created"]
              and r2.json()["job"]["_id"] == jid)
        r = await c.post("/api/wmi/jobs", json={"kind": "source_import", "url": "http://169.254.169.254/latest/"},
                         headers=H)
        check("api: a private or metadata URL is refused at request time", r.status_code == 422 and "not fetched" in r.text)
        r = await c.post("/api/wmi/jobs", json={"kind": "place_order"}, headers=H)
        check("api: only research job kinds can be requested", r.status_code == 422)
        r = await c.post("/api/wmi/settings/collection", json={"on": False}, headers=H)
        st = await col(adb, "settings").find_one({"_id": "settings"})
        check("api: the collection switch turns collection off", r.status_code == 200 and st["collection_on"] is False)
        await c.post("/api/wmi/settings/collection", json={"on": True}, headers=H)
        r = await c.post("/api/wmi/settings/schedules", json={"schedules": {"market_snapshot": 5}}, headers=H)
        check("api: schedules outside the allowed range are refused", r.status_code == 422)
        r = await c.get("/api/wmi/BTC/export/cards.md")
        check("api: the Markdown export downloads", r.status_code == 200 and "strategy research cards" in r.text)
        n = await col(adb, "audit").count_documents({"action": {"$in": ["job_requested", "collection_off"]}})
        check("api: writes are audited", n >= 2)
        await col(adb, "jobs").delete_many({"created_by": "owner"})


# ================================================================================================= isolation
def t_isolation():
    import ast
    pkg = ROOT / "app" / "services" / "world_market"
    files = list(pkg.glob("*.py")) + [ROOT / "app" / "api" / "routes" / "world_market.py"]
    allowed = re.compile(r"^(app\.services\.world_market(\.|$)|app\.services\.crypto_trading\.(delta|config)$|"
                         r"app\.api\.deps$|\.|$)")
    bad = []
    for f in files:
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.ImportFrom):
                if node.level == 0 and (node.module or "").startswith("app"):
                    # `from app.x import y` may import the module app.x.y: check what is actually loaded
                    mods = [f"{node.module}.{a.name}" if not allowed.match(node.module) else node.module
                            for a in node.names]
            elif isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            for m in mods:
                if m.startswith("app") and not allowed.match(m):
                    bad.append(f"{f.name}: {m}")
    check("isolation: the module imports nothing from trading, order, broker or credential code", not bad, bad)
    src = (ROOT / "app" / "services" / "crypto_trading" / "delta.py").read_text(encoding="utf-8")
    check("isolation: the Delta client it uses is GET-only public data (no order or signed calls)",
          "POST" not in src and "api_key" not in src.lower() and "signature" not in src.lower()
          and re.search(r"def \w*order", src) is None)
    texts = "".join(f.read_text(encoding="utf-8") for f in files)
    secrets_named = [s for s in ("DELTA_API_KEY", "DELTA_API_SECRET", "ANGEL_", "DHAN_", "MONGO_URL\")")
                     if s in texts]
    check("isolation: no trading credential is read by the module", not secrets_named, secrets_named)
    check("isolation: the AI wording runs without tools", "tools=" not in (pkg / "ask.py").read_text(encoding="utf-8"))


def main() -> int:
    print(f"World Market Info verification on {MONGO} / {DBN}\n")
    try:
        for fn in (t_seed, t_schema, t_citations, t_jobs, t_worker, t_ssrf, t_documents, t_videos, t_quality):
            print(f"--- {fn.__name__[2:]}")
            try:
                fn()
            except Exception as exc:  # noqa: BLE001 - a crashed section is a failure, not a stop
                import traceback
                check(f"{fn.__name__[2:]}: section ran without an error", False,
                      f"{type(exc).__name__}: {exc} | {traceback.format_exc(limit=4)}")
        print("--- async (search, ask, views, exports, jobs, access, api)")
        try:
            asyncio.run(t_async())
        except Exception as exc:  # noqa: BLE001
            import traceback
            check("async: section ran without an error", False, f"{type(exc).__name__}: {exc} | {traceback.format_exc(limit=6)}")
        print("--- isolation")
        t_isolation()
    finally:
        assert DBN.startswith("wmi_test_")
        db.client.drop_database(DBN)
    n_ok = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n{n_ok}/{len(RESULTS)} checks passed" + ("" if n_ok == len(RESULTS) else " - FAILURES above"))
    return 0 if n_ok == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
