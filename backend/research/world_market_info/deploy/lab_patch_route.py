"""BTC Strategy Lab (6 Dec 2026): insert the lab's guarded router include into a copy of routes/world_market.py.

    python3 lab_patch_route.py IN OUT

Anchored on the module's router line; idempotent (a file that already includes the lab is copied unchanged); exit 2
when the anchor is not found exactly once, so a deploy aborts before anything changes. Another session's edits in the
file are kept: only this block is added, right after the router is created, because the module's generic
/api/wmi/{asset}/... routes below it would otherwise capture /api/wmi/lab/..."""

import sys

ANCHOR = 'router = APIRouter(prefix="/api/wmi", tags=["world-market-info"])\n'
BLOCK = (
    "try:  # the BTC Strategy Lab's routes come first: /api/wmi/{asset}/... below would otherwise capture /api/wmi/lab/...\n"
    "    from app.api.routes.world_market_lab import router as _lab_router\n"
    "    router.include_router(_lab_router)\n"
    "except Exception as _lab_exc:  # noqa: BLE001 - the lab never stops the module's own API\n"
    "    import logging as _logging\n"
    "    _logging.getLogger(\"world_market\").warning(\"[world_market] BTC Strategy Lab routes not loaded: %s\", _lab_exc)\n"
)


def main(src: str, dst: str) -> int:
    text = open(src, "rb").read().decode("utf-8")
    if "world_market_lab" not in text:
        if text.count(ANCHOR) != 1:
            print("anchor not found exactly once", file=sys.stderr)
            return 2
        text = text.replace(ANCHOR, ANCHOR + BLOCK, 1)
    open(dst, "wb").write(text.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
