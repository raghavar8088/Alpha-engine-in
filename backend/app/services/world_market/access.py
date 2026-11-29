"""The module's write key. Every write (imports, job control, the collection toggle, review, AI answers) needs it;
reads stay open like the rest of the app. The key is stored only as a salted PBKDF2-SHA256 hash in the module's
settings document, set on the box with `python -m app.services.world_market.access set` (it prints nothing of the
key), checked in constant time, and wrong keys are rate-limited."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import secrets
import sys
from datetime import datetime, timedelta

from . import config as C
from .store import col


def hash_key(key: str, salt: str | None = None, iterations: int = C.KEY_ITERATIONS) -> dict:
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", key.encode("utf-8"), bytes.fromhex(salt), iterations).hex()
    return {"salt": salt, "iterations": iterations, "hash": h, "algo": "pbkdf2_sha256"}


def _matches(key: str, stored: dict) -> bool:
    h = hash_key(key, stored["salt"], int(stored.get("iterations") or C.KEY_ITERATIONS))["hash"]
    return hmac.compare_digest(h, str(stored.get("hash") or ""))


def set_key_sync(db, key: str) -> None:
    if len(key) < 16:
        raise ValueError("the write key must be at least 16 characters")
    col(db, "settings").update_one({"_id": "settings"}, {"$set": {"write_key": {**hash_key(key),
                                                                                "set_at": datetime.now(C.UTC)}}},
                                   upsert=True)


async def check(db, provided: str | None) -> tuple[bool, str]:
    """(ok, why). A wrong key is recorded; too many in 15 minutes lock writes for the rest of the window."""
    if db is None:
        return False, "the module's database is not configured on this server"
    st = await col(db, "settings").find_one({"_id": "settings"}, {"write_key": 1}) or {}
    stored = st.get("write_key")
    if not stored:
        return False, "the module's write key is not set up on the server yet"
    since = datetime.now(C.UTC) - timedelta(minutes=15)
    fails = await col(db, "key_fails").count_documents({"t": {"$gte": since}})
    if fails >= C.KEY_FAILS_PER_15MIN:
        return False, "too many wrong keys in the last 15 minutes: writes are locked for a while"
    if not provided or not isinstance(provided, str) or len(provided) > 256:
        return False, "the write key is required for this action"
    ok = await asyncio.to_thread(_matches, provided, stored)
    if not ok:
        await col(db, "key_fails").insert_one({"t": datetime.now(C.UTC)})
        return False, "the write key is wrong"
    return True, ""


if __name__ == "__main__":
    # On the box: generate a key, store its hash, write the key to the given file (mode 600) - never to stdout.
    #   python -m app.services.world_market.access set /path/to/key_file
    if len(sys.argv) == 3 and sys.argv[1] == "set":
        import os
        from .store import sdb
        k = secrets.token_urlsafe(24)
        set_key_sync(sdb(), k)
        fd = os.open(sys.argv[2], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(k + "\n")
        print("write key set; saved to", sys.argv[2])
    else:
        print("usage: python -m app.services.world_market.access set <key_file>")
