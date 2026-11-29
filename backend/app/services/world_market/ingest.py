"""Sources into World Market Info: web pages and documents by URL, the weekly change check, YouTube metadata, and
user-supplied transcripts. Every fetch goes through urlguard. Nothing is ever deleted: a changed page gets a new
version, a page that disappears is marked not_found with its earlier versions kept.

What this server can and cannot do with YouTube (so the page never overstates an analysis):
- a video URL: its title and channel through YouTube's public oEmbed endpoint (metadata only);
- a channel (/channel/UC...) or playlist URL: the latest 15 videos of its public RSS feed (metadata only);
- captions: NOT fetched here. The official captions API serves only the owner's own videos, this server has no
  YouTube API key and no yt-dlp, and YouTube throttles data-centre addresses. A transcript reaches a video as a
  user-supplied upload, or from the owner's PC (the Trading Video Lab) through the curated knowledge base.
- search queries need a YouTube Data API key: reported as blocked, never faked."""

from __future__ import annotations

import hashlib
import io
import json
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET

from . import config as C
from . import urlguard
from .store import col

TRANSCRIPT_GAP = ("No transcript on the server: this server cannot download YouTube captions of other people's "
                  "videos (the official captions API serves only the channel owner; no API key or yt-dlp here). "
                  "Paste a transcript on the video, or export one from the Trading Video Lab on the PC.")


def sha(b: bytes | str) -> str:
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode("utf-8")).hexdigest()


def _clean(s: str) -> str:
    return re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"\n\s*\n+", "\n\n", s or "")).strip()


def parse_html(body: bytes, url: str) -> dict:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(body, "html.parser")

    def meta(*names):
        for n in names:
            m = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
            if m and m.get("content"):
                return m["content"].strip()
        return None
    title = meta("og:title", "twitter:title") or (soup.title.string.strip() if soup.title and soup.title.string else None)
    t = soup.find("time")
    published = meta("article:published_time", "og:published_time", "date", "dc.date", "citation_publication_date") or (
        t.get("datetime") if t and t.get("datetime") else None)
    updated = meta("article:modified_time", "og:updated_time", "last-modified")
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg", "iframe"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    text = _clean(main.get_text("\n"))
    heads = [_clean(h.get_text(" "))[:160] for h in main.find_all(["h1", "h2", "h3"])][:60]
    return {"title": (title or "")[:300] or None, "publisher": meta("og:site_name", "citation_publisher")
            or urllib.parse.urlsplit(url).hostname, "author": meta("author", "article:author", "citation_author"),
            "published": published, "updated": updated, "description": meta("description", "og:description"),
            "text": text, "sections": [h for h in heads if h]}


def parse_pdf(body: bytes) -> dict:
    try:
        from pypdf import PdfReader          # optional; the backend image may not have it
    except Exception:  # noqa: BLE001
        return {"text": "", "pages": None, "note": "PDF text not extracted: no PDF parser (pypdf) in this environment; "
                                                   "the document's size and hash are kept"}
    r = PdfReader(io.BytesIO(body))
    md = r.metadata or {}
    pages = [(p.extract_text() or "") for p in r.pages[:40]]
    return {"text": _clean("\n\n".join(f"[page {i + 1}]\n{t}" for i, t in enumerate(pages))), "pages": len(r.pages),
            "title": (md.get("/Title") or None), "author": (md.get("/Author") or None),
            "published": str(md.get("/CreationDate") or "") or None}


def _parse(res: dict) -> dict:
    ct = res["content_type"]
    if ct == "application/pdf":
        return parse_pdf(res["body"])
    if ct in ("text/html", "application/xhtml+xml"):
        return parse_html(res["body"], res["final_url"])
    txt = res["body"].decode("utf-8", errors="replace")
    return {"text": _clean(txt), "title": None}


def _status_of(code: int) -> str:
    return "ok" if code < 300 else "not_found" if code in (404, 410) else "blocked" if code in (401, 403, 429, 451) \
        else "paywalled" if code == 402 else "failed"


def source_import(db, url: str, asset: str, meta: dict | None = None, beat=lambda **k: {},
                  source_id: str | None = None) -> dict:
    """Fetch one URL into a source (or a new version of the same source). Returns a result for the job.
    `source_id` names the stored source being re-checked (the weekly refresh): its own record gets the new version and
    the check result - a curated source is never duplicated under a URL-derived id, and its curated text is kept."""
    meta = meta or {}
    res = urlguard.fetch(url)
    beat(http=1 + len(res["redirects"]), note=f"fetched {res['status']} {res['content_type']}")
    final = res["final_url"]
    sid = source_id or ("src.web-" + sha(final)[:14])
    t = time.time()
    parsed = _parse(res) if res["status"] < 400 else {"text": ""}
    text = parsed.get("text") or ""
    th, bh = sha(text), sha(res["body"])
    old = (col(db, "sources").find_one({"_id": source_id}) if source_id else
           col(db, "sources").find_one({"$or": [{"_id": sid}, {"canonical_url": final}, {"url": url}]}))
    if old is not None:
        sid = old["_id"]
    last = col(db, "source_versions").find_one({"source_id": sid}, sort=[("version", -1)])
    status = _status_of(res["status"])
    fetch_doc = {"status": res["status"], "content_type": res["content_type"], "bytes": len(res["body"]),
                 "truncated": res["truncated"], "text_hash": th, "body_hash": bh, "final_url": final,
                 "redirects": res["redirects"], "fetched_at": t, "headers": res.get("headers") or {},
                 "access": status, "note": parsed.get("note")}
    changed = last is None or last.get("text_hash") != th
    version = (last["version"] + 1) if (last and changed) else (last["version"] if last else 1)
    if changed and status == "ok":
        col(db, "source_versions").insert_one({
            "_id": f"{sid}#v{version}", "source_id": sid, "version": version, "fetched_at": t, "status": res["status"],
            "text_hash": th, "body_hash": bh, "bytes": len(res["body"]), "title": parsed.get("title"),
            "text_sample": text[:C.TEXT_SAMPLE_CHARS], "pages": parsed.get("pages"),
            "changed_from": last["version"] if last else None,
            "length_delta": (len(text) - int(last.get("text_len") or 0)) if last else None, "text_len": len(text)})
    if old is None:
        doc = {"_id": sid, "asset": asset, "origin": "ingest", "kind": meta.get("kind") or "unclassified",
               "title": parsed.get("title") or final, "publisher": parsed.get("publisher") or urllib.parse.urlsplit(final).hostname,
               "author": parsed.get("author"), "url": url, "canonical_url": final, "published": parsed.get("published"),
               "updated": parsed.get("updated"), "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t)),
               "access_status": status, "storage": "summary_and_excerpts", "authority": "unassessed",
               "summary": (f"Publisher's description: {parsed['description']}" if parsed.get("description")
                           else "No summary yet: this source needs review."),
               "intended_use": meta.get("intended_use") or "to be assessed at review",
               "categories": [c for c in (meta.get("categories") or []) if c in C.CATEGORIES],
               "tags": meta.get("tags") or [], "sections": parsed.get("sections") or [],
               "text_sample": text[:C.TEXT_SAMPLE_CHARS], "excerpts": [], "review": {"status": "unreviewed"},
               "fetch": fetch_doc, "versions_n": 1 if status == "ok" else 0, "latest_version": version if status == "ok" else None,
               "created_at": t, "updated_at": t, "version": 1, "hash": th}
        col(db, "sources").insert_one(doc)
        made = "new source"
    else:
        upd = {"fetch": fetch_doc, "updated_at": t}
        if old.get("origin") == "ingest":
            upd["access_status"] = status if status != "ok" or not changed or last is None else "ok"
            if status == "ok":
                upd["text_sample"] = text[:C.TEXT_SAMPLE_CHARS]
        if changed and status == "ok":
            upd["latest_version"] = version
            upd["versions_n"] = int(old.get("versions_n") or 0) + 1
            upd["refresh.changed_at"] = t
        col(db, "sources").update_one({"_id": sid}, {"$set": upd})
        made = "new version" if (changed and status == "ok") else "unchanged" if status == "ok" else f"now {status}"
    return {"source_id": sid, "status": res["status"], "access": status, "outcome": made, "version": version,
            "bytes": len(res["body"]), "text_chars": len(text), "truncated": res["truncated"]}


def source_refresh(db, asset: str, job_checkpoint: dict, beat, limit: int = 40) -> dict:
    """Re-check stored http(s) sources (seed and ingested). A seed source's curated status is never overwritten:
    the check result goes to `refresh`; versions are added, never replaced."""
    todo = job_checkpoint.get("todo")
    if todo is None:
        todo = [s["_id"] for s in col(db, "sources").find(
            {"asset": asset, "url": {"$regex": "^https?://"}, "retired": {"$ne": True}}, {"_id": 1}).sort("_id", 1)]
    done, out = 0, {"unchanged": 0, "changed": 0, "not_found": 0, "blocked": 0, "error": 0}
    while todo and done < limit:
        sid = todo[0]
        s = col(db, "sources").find_one({"_id": sid}, {"url": 1, "origin": 1})
        t = time.time()
        try:
            r = source_import(db, s["url"], asset, beat=beat, source_id=sid) if s else None
            kind = "changed" if r and r["outcome"] == "new version" else r["access"] if r and r["access"] != "ok" else "unchanged"
            out[kind if kind in out else "error"] += 1
            col(db, "sources").update_one({"_id": sid}, {"$set": {"refresh": {"checked_at": t, "result": kind,
                                                                            "next_at": t + C.SCHEDULED["source_refresh"]}}})
        except urlguard.Blocked as exc:
            out["blocked"] += 1
            col(db, "sources").update_one({"_id": sid}, {"$set": {"refresh": {"checked_at": t, "result": "blocked",
                                                                            "why": str(exc)[:300]}}})
        except Exception as exc:  # noqa: BLE001 - one bad site never stops the check
            out["error"] += 1
            col(db, "sources").update_one({"_id": sid}, {"$set": {"refresh": {"checked_at": t, "result": "error",
                                                                            "why": f"{type(exc).__name__}: {str(exc)[:240]}"}}})
        todo = todo[1:]
        done += 1
        flags = beat(done=done, note=f"checked {sid}", checkpoint={**job_checkpoint, "todo": todo})
        if flags.get("cancel") or flags.get("pause"):
            break
    # counts under their own key: a top-level "blocked" would read as "this JOB is blocked" to the worker
    return {"checked": done, "left": len(todo), "counts": out, "todo": todo}


# ---- YouTube -----------------------------------------------------------------------------------------------------
YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def parse_youtube(url: str) -> tuple[str, str] | None:
    u = urllib.parse.urlsplit(url.strip())
    host = (u.hostname or "").lower()
    q = urllib.parse.parse_qs(u.query)
    if host in ("youtu.be",):
        vid = u.path.strip("/").split("/")[0]
        return ("video", vid) if YT_ID.match(vid) else None
    if not (host == "youtube.com" or host.endswith(".youtube.com")):
        return None
    if q.get("v") and YT_ID.match(q["v"][0]):
        return ("video", q["v"][0])
    parts = [p for p in u.path.split("/") if p]
    if len(parts) >= 2 and parts[0] in ("shorts", "live", "embed") and YT_ID.match(parts[1]):
        return ("video", parts[1])
    if q.get("list"):
        return ("playlist", q["list"][0])
    if len(parts) >= 2 and parts[0] == "channel" and parts[1].startswith("UC"):
        return ("channel", parts[1])
    if parts and parts[0].startswith("@"):
        return ("handle", parts[0])
    return None


def _video_doc(asset, vid, title, channel, channel_url, published=None, query=None, via="oembed") -> dict:
    t = time.time()
    return {"_id": f"yt.{vid}", "asset": asset, "origin": "ingest", "video_id": vid,
            "url": f"https://www.youtube.com/watch?v={vid}", "title": title, "channel": channel, "channel_url": channel_url,
            "published": published, "duration_s": None, "language": None,
            "discovery": {"query": query or "URL import", "found_at": t, "via": via},
            "access": {"metadata": via, "transcript": "none", "media": "none", "frames": "not_inspected"},
            "transcript": {"source": None, "note": TRANSCRIPT_GAP}, "summary": None, "rules": [], "segments": [],
            "extraction": {"status": "not_extracted", "version": None, "by": None},
            "review": {"status": "unreviewed"}, "created_at": t, "updated_at": t, "version": 1}


def youtube_import(db, url: str, asset: str, beat=lambda **k: {}, query: str | None = None) -> dict:
    kind = parse_youtube(url)
    if kind is None:
        raise ValueError("not a YouTube video, playlist or channel URL")
    what, ident = kind
    if what == "handle":
        return {"blocked": f"{ident} is a channel handle; its public feed needs the channel id (UC...), which the "
                           "server cannot look up without the YouTube Data API. Use the channel's /channel/UC... URL."}
    if what == "video":
        res = urlguard.fetch("https://www.youtube.com/oembed?format=json&url=" +
                             urllib.parse.quote(f"https://www.youtube.com/watch?v={ident}", safe=""))
        beat(http=1)
        if res["status"] >= 400:
            return {"blocked": f"YouTube oEmbed answered {res['status']} (private, removed or not embeddable)"}
        m = json.loads(res["body"].decode("utf-8"))
        vid_id = f"yt.{ident}"
        if col(db, "videos").find_one({"_id": vid_id}, {"_id": 1}):
            col(db, "videos").update_one({"_id": vid_id}, {"$set": {"ingest.metadata_checked_at": time.time()}})
            return {"video_id": vid_id, "outcome": "already stored (its curated fields are kept)", "metadata_only": True}
        col(db, "videos").insert_one(_video_doc(asset, ident, m.get("title"), m.get("author_name"), m.get("author_url"),
                                                query=query))
        return {"video_id": vid_id, "outcome": "new video (metadata only)", "metadata_only": True,
                "transcript": "none - " + TRANSCRIPT_GAP}
    feed = ("https://www.youtube.com/feeds/videos.xml?" +
            (f"channel_id={ident}" if what == "channel" else f"playlist_id={ident}"))
    res = urlguard.fetch(feed)
    beat(http=1)
    if res["status"] >= 400:
        return {"blocked": f"the public {what} feed answered {res['status']}"}
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    root = ET.fromstring(res["body"])
    new = old = 0
    for e in root.findall("a:entry", ns):
        vid = (e.findtext("yt:videoId", default="", namespaces=ns) or "").strip()
        if not YT_ID.match(vid):
            continue
        if col(db, "videos").find_one({"_id": f"yt.{vid}"}, {"_id": 1}):
            old += 1
            continue
        a = e.find("a:author", ns)
        col(db, "videos").insert_one(_video_doc(
            asset, vid, e.findtext("a:title", default=None, namespaces=ns),
            a.findtext("a:name", default=None, namespaces=ns) if a is not None else None,
            a.findtext("a:uri", default=None, namespaces=ns) if a is not None else None,
            published=e.findtext("a:published", default=None, namespaces=ns), query=query or f"{what} feed {ident}",
            via=f"{what}_rss"))
        new += 1
    return {"outcome": f"{new} new videos, {old} already stored", "listed": new + old, "metadata_only": True,
            "note": "the public feed lists only the latest 15 videos; a full listing needs the YouTube Data API"}


_TS = re.compile(r"^\[?(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:[.,]\d{1,3})?\]?\s*(?:-->\s*\S+)?\s*(.*)$")


def parse_transcript(text: str) -> list[dict]:
    """WebVTT / SRT / "[mm:ss] text" / "h:mm:ss text" lines into segments; text without times is one untimed
    segment (it cannot be cited to a moment)."""
    segs, cur = [], None
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.upper().startswith("WEBVTT") or line.isdigit():
            continue
        m = _TS.match(line)
        if m:
            h, mi, s, rest = m.groups()
            start = int(h or 0) * 3600 + int(mi) * 60 + int(s)
            if cur is not None and not cur.get("untimed") and cur["start_s"] == start:
                cur["text"] = (cur["text"] + " " + rest.strip()).strip()     # same second: one segment (one id)
                continue
            cur = {"start_s": start, "text": rest.strip()}
            segs.append(cur)
        elif cur is not None:
            cur["text"] = (cur["text"] + " " + line).strip()
        else:
            cur = {"start_s": 0, "text": line, "untimed": True}
            segs.append(cur)
    segs = [s for s in segs if s["text"]]
    for a, b in zip(segs, segs[1:]):
        a["end_s"] = b["start_s"]
    return segs


def transcript_import(db, video_id: str, text: str, lang: str, note: str, beat=lambda **k: {}) -> dict:
    v = col(db, "videos").find_one({"_id": video_id}, {"url": 1, "asset": 1})
    if v is None:
        return {"blocked": "no such video: import its URL first"}
    if len(text or "") > 200_000:
        return {"blocked": "the transcript is longer than 200,000 characters"}
    segs = parse_transcript(text)
    if not segs:
        return {"blocked": "no transcript text found"}
    t = time.time()
    tag = sha(text)[:10]
    from pymongo import UpdateOne
    ops = []
    for s in segs:
        sid = f"{video_id}@u{tag}@{int(s['start_s'])}"
        ops.append(UpdateOne({"_id": sid}, {"$set": {
            "video_id": video_id, "asset": v["asset"], "start_s": s["start_s"], "end_s": s.get("end_s"),
            "text": s["text"][:2000], "lang": lang, "untimed": bool(s.get("untimed")), "origin": "user",
            "upload": tag, "url": f"{v['url']}&t={int(s['start_s'])}s"}}, upsert=True))
    col(db, "segments").bulk_write(ops, ordered=False)
    words = sum(len(s["text"].split()) for s in segs)
    timed = not all(s.get("untimed") for s in segs)
    col(db, "videos").update_one({"_id": video_id}, {"$set": {
        "access.transcript": "user_supplied", "transcript": {
            "source": "user_supplied", "lang": lang, "words": words, "segments": len(segs), "timed": timed,
            "quality": "unverified (user-supplied)", "note": note[:300] if note else None, "uploaded_at": t,
            "upload": tag},
        "extraction.status": "transcript_available_not_extracted", "updated_at": t}})
    return {"video_id": video_id, "segments": len(segs), "words": words, "timed": timed,
            "next": "claims and rules are extracted at review (researcher), never automatically marked as stated"}
