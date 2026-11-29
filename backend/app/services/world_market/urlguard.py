"""The only way World Market Info fetches a URL (SSRF guard).

- http/https only, on ports 80/443 only; no user:password@ in the URL; no single-label host names (`mongodb`,
  `localhost`, a compose service).
- Every address the host resolves to must be a public (global) address: loopback, private, link-local (the cloud
  metadata endpoint 169.254.169.254), carrier-grade NAT, multicast, reserved and IPv4-mapped forms are refused.
- Redirects are followed by hand, at most FETCH_MAX_REDIRECTS, and every hop is checked again.
- Only listed content types; the body is read up to FETCH_MAX_BYTES and cut there (`truncated`).
- At most one request to a host every HOST_MIN_INTERVAL_S.

Known limit: the address is checked before the request and the HTTP client resolves the name again, so a host that
changes its DNS answer between the two (DNS rebinding) is not caught; the write key limits who can ask for a fetch."""

from __future__ import annotations

import ipaddress
import socket
import threading
import time
import urllib.parse

from . import config as C


class Blocked(Exception):
    """The URL or its answer is not allowed; the message says why."""


_EXTRA_BLOCK = [ipaddress.ip_network(n) for n in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12", "192.0.0.0/24",
    "192.168.0.0/16", "198.18.0.0/15", "224.0.0.0/4", "240.0.0.0/4", "::1/128", "fc00::/7", "fe80::/10", "ff00::/8")]
_lock = threading.Lock()
_last_by_host: dict[str, float] = {}


def public_ip(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if isinstance(a, ipaddress.IPv6Address) and a.ipv4_mapped is not None:
        a = a.ipv4_mapped
    if not a.is_global or a.is_multicast or a.is_reserved or a.is_loopback or a.is_link_local or a.is_private:
        return False
    return not any(a in n for n in _EXTRA_BLOCK if n.version == a.version)


def check_url(url: str, resolve=socket.getaddrinfo) -> str:
    """The normalised URL, or raise Blocked."""
    if not isinstance(url, str) or len(url) > 2048:
        raise Blocked("not a URL (or longer than 2,048 characters)")
    u = urllib.parse.urlsplit(url.strip())
    if u.scheme not in ("http", "https"):
        raise Blocked("only http and https URLs can be fetched")
    if u.username or u.password:
        raise Blocked("a URL with a user name or password is not fetched")
    host = (u.hostname or "").rstrip(".").lower()
    if not host:
        raise Blocked("the URL has no host")
    port = u.port or (443 if u.scheme == "https" else 80)
    if port not in C.FETCH_PORTS:
        raise Blocked(f"port {port} is not allowed (80 and 443 only)")
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is None and "." not in host:
        raise Blocked("single-label host names (internal services) are not fetched")
    if host.endswith((".local", ".internal", ".localhost", ".lan", ".home", ".corp")) or host == "localhost":
        raise Blocked("internal host names are not fetched")
    try:
        infos = resolve(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise Blocked(f"the host does not resolve ({exc})") from None
    addrs = sorted({i[4][0] for i in infos})
    if not addrs:
        raise Blocked("the host does not resolve")
    bad = [a for a in addrs if not public_ip(a)]
    if bad:
        raise Blocked(f"the host resolves to a non-public address ({bad[0]})")
    netloc = host if (u.port is None) else f"{host}:{port}"
    return urllib.parse.urlunsplit((u.scheme, netloc, u.path or "/", u.query, ""))


def _polite(host: str) -> None:
    with _lock:
        wait = C.HOST_MIN_INTERVAL_S - (time.monotonic() - _last_by_host.get(host, 0.0))
        _last_by_host[host] = time.monotonic() + max(0.0, wait)
    if wait > 0:
        time.sleep(wait)


def fetch(url: str, client=None, max_bytes: int = C.FETCH_MAX_BYTES, types=C.FETCH_TYPES,
          resolve=socket.getaddrinfo) -> dict:
    """GET `url` under every rule above. Returns {url, final_url, status, content_type, body, truncated, redirects,
    elapsed_s}; raises Blocked for a refused URL/type, and lets network errors (httpx) through to the caller."""
    import httpx
    own = client is None
    client = client or httpx.Client(timeout=C.FETCH_TIMEOUT_S, follow_redirects=False,
                                    headers={"User-Agent": C.USER_AGENT, "Accept": ", ".join(types)})
    t0, hops, cur = time.monotonic(), [], url
    try:
        for _ in range(C.FETCH_MAX_REDIRECTS + 1):
            cur = check_url(cur, resolve=resolve)
            _polite(urllib.parse.urlsplit(cur).hostname or "")
            with client.stream("GET", cur) as r:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    nxt = urllib.parse.urljoin(cur, r.headers["location"])
                    hops.append({"from": cur, "to": nxt, "status": r.status_code})
                    cur = nxt
                    continue
                ctype = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
                if r.status_code < 400 and ctype and not any(ctype.startswith(t) for t in types):
                    raise Blocked(f"content type {ctype!r} is not fetched")
                buf, got, truncated = [], 0, False
                if r.status_code < 400:
                    for chunk in r.iter_bytes():
                        if got + len(chunk) > max_bytes:
                            buf.append(chunk[: max_bytes - got])
                            truncated = True
                            break
                        buf.append(chunk)
                        got += len(chunk)
                return {"url": url, "final_url": cur, "status": r.status_code, "content_type": ctype,
                        "body": b"".join(buf), "truncated": truncated, "redirects": hops,
                        "elapsed_s": round(time.monotonic() - t0, 3), "headers": {
                            k: r.headers.get(k) for k in ("last-modified", "etag", "content-length") if r.headers.get(k)}}
        raise Blocked(f"more than {C.FETCH_MAX_REDIRECTS} redirects")
    finally:
        if own:
            client.close()
