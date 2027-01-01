"""One cycle of the Delta-options books (dx_desk), as its own short process: `python dx_cycle.py options`.

It imports only the catalog, the ledger and the option study, never the other studies (cycle.py loads all of them), and
leaves the status page to the other groups' refresh, which reads every book's trades anyway and the option-chain
recorder's own status file (segments.feeds_now).
"""

from __future__ import annotations

import logging
import resource
import sys
import time

import ledger as L
from settings import now_ist

log = logging.getLogger("premium.dxo")


def main(group: str = "options") -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    db = L.database()
    t0 = time.time()
    try:
        import dx_desk
        info = dx_desk.run(db, now_ist())
        try:                                    # the Bitcoin option-buying versions, after the books above and apart from them
            import btc_opt_versions
            own = btc_opt_versions.run(db)
            info["errors"].update(own.pop("errors"))
            info["btc_option_versions"] = own
        except Exception as exc:  # noqa: BLE001
            log.exception("btc_opt_versions failed")
            info["btc_option_versions"] = {"error": str(exc)[:300]}
        try:                                    # twelve more of them, apart from those
            import btc_opt_web
            own = btc_opt_web.run(db)
            info["errors"].update(own.pop("errors"))
            info["btc_option_web"] = own
        except Exception as exc:  # noqa: BLE001
            log.exception("btc_opt_web failed")
            info["btc_option_web"] = {"error": str(exc)[:300]}
        try:                                    # ten accounts that share their money among many rules, last and apart from all of those
            import btc_opt_teams
            own = btc_opt_teams.run(db)
            info["errors"].update(own.pop("errors"))
            info["btc_option_top_performers"] = own
        except Exception as exc:  # noqa: BLE001
            log.exception("btc_opt_teams failed")
            info["btc_option_top_performers"] = {"error": str(exc)[:300]}
        try:                                    # thirteen option strategies from YouTube with an engine of their own, apart from all of those
            import btc_yt_opts
            own = btc_yt_opts.run(db)
            info["errors"].update(own.pop("errors"))
            info["btc_youtube_options"] = own
        except Exception as exc:  # noqa: BLE001
            log.exception("btc_yt_opts failed")
            info["btc_youtube_options"] = {"error": str(exc)[:300]}
        info["peak_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
        L.note_cycle(db, group, True, time.time() - t0, info)
        log.info("%s done in %.1fs: %s", group, time.time() - t0, info)
        return 0
    except Exception as exc:  # noqa: BLE001
        log.exception("%s failed", group)
        L.note_cycle(db, group, False, time.time() - t0, {}, str(exc)[:500])
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "options"))
