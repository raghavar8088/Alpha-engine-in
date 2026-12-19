"""The shared desk's risk rules (the owner's brief, section 6). Every rule is a setting; every refusal is logged with
its reason. The desk never switches itself off: a halt stops NEW entries only, open positions keep their stops, and
the drawdown halt waits for the owner's Resume (Risk Management tab)."""

from __future__ import annotations

from . import config as C
from .market import ist_day


class DeskRisk:
    def __init__(self, state: dict | None = None):
        s = state or {}
        self.peak = s.get("peak")
        self.day = s.get("day")
        self.day_open = s.get("day_open")
        self.daily_halt = s.get("daily_halt")             # IST day halted on, or None
        self.dd_halt = s.get("dd_halt")                   # {t, equity, peak} until the owner resumes
        self.pause_until = float(s.get("pause_until") or 0)
        self.streak = int(s.get("streak") or 0)           # desk consecutive losses
        self.kstreak: dict = dict(s.get("kstreak") or {}) # strategy -> consecutive desk losses
        self.cool: dict = dict(s.get("cool") or {})       # strategy -> cooldown until (epoch s)
        self.events: list = list(s.get("events") or [])[-50:]

    def state(self) -> dict:
        return {"peak": self.peak, "day": self.day, "day_open": self.day_open, "daily_halt": self.daily_halt,
                "dd_halt": self.dd_halt, "pause_until": self.pause_until, "streak": self.streak,
                "kstreak": self.kstreak, "cool": self.cool, "events": self.events[-50:]}

    def _event(self, now: float, kind: str, msg: str):
        self.events.append({"t": now, "kind": kind, "msg": msg})
        del self.events[:-50]

    # --------------------------------------------------------------------------------------------- equity
    def mark(self, now: float, equity: float, settings: dict) -> list[str]:
        """Called every few seconds with the desk's equity (open positions marked at the last price)."""
        msgs = []
        d = ist_day(now)
        if d != self.day:
            self.day, self.day_open = d, equity
            if self.daily_halt and self.daily_halt != d:
                msgs.append(f"new IST day {d}: the daily-loss halt of {self.daily_halt} is lifted")
                self._event(now, "daily_resume", msgs[-1])
                self.daily_halt = None
        if self.peak is None or equity > self.peak:
            self.peak = equity
        if self.day_open and not self.daily_halt:
            loss = (equity - self.day_open) / self.day_open * 100
            if loss <= -settings["daily_loss_pct"]:
                self.daily_halt = d
                msgs.append(f"daily loss {loss:.2f}% reached the {settings['daily_loss_pct']}% limit: no new desk "
                            f"entries until the next IST day")
                self._event(now, "daily_halt", msgs[-1])
        if self.peak and not self.dd_halt:
            dd = (equity - self.peak) / self.peak * 100
            if dd <= -settings["max_dd_pct"]:
                self.dd_halt = {"t": now, "equity": equity, "peak": self.peak}
                msgs.append(f"drawdown {dd:.2f}% from the peak reached the {settings['max_dd_pct']}% limit: no new "
                            f"desk entries until the owner resumes")
                self._event(now, "dd_halt", msgs[-1])
        return msgs

    def resume(self, now: float, equity: float, who: str = "owner") -> str:
        self.dd_halt = None
        self.daily_halt = None
        self.pause_until = 0.0
        self.peak = equity                    # the drawdown is measured afresh from here
        self.streak = 0
        msg = f"desk resumed by the {who}; drawdown measured from Rs {equity:,.0f}"
        self._event(now, "resume", msg)
        return msg

    def on_trade(self, tr: dict, settings: dict, now: float) -> list[str]:
        msgs = []
        k = tr["key"]
        if tr["net_inr"] <= 0:
            self.streak += 1
            self.kstreak[k] = int(self.kstreak.get(k, 0)) + 1
            if self.kstreak[k] >= settings["loss_streak"] and settings["cooldown_min"] > 0:
                self.cool[k] = now + settings["cooldown_min"] * 60
                self.kstreak[k] = 0
                msgs.append(f"{k}: {settings['loss_streak']} desk losses in a row - its desk entries pause "
                            f"{settings['cooldown_min']} min (its own record keeps trading)")
                self._event(now, "cooldown", msgs[-1])
            if self.streak >= settings["loss_streak"] and settings["desk_streak_pause_min"] > 0:
                self.pause_until = now + settings["desk_streak_pause_min"] * 60
                self.streak = 0
                msgs.append(f"desk: {settings['loss_streak']} losses in a row - new desk entries pause "
                            f"{settings['desk_streak_pause_min']} min")
                self._event(now, "desk_pause", msgs[-1])
        else:
            self.streak = 0
            self.kstreak[k] = 0
        return msgs

    # ----------------------------------------------------------------------------------------------- the gate
    def gate(self, key: str, side: int, positions: list[dict], open_risk_inr: float, equity: float,
             settings: dict, now: float, flagged: bool = False) -> tuple[bool, str, float]:
        """May the desk take this signal? Returns (ok, reason, the most it may risk in INR)."""
        if not settings["master_on"]:
            return False, "master switch OFF", 0.0
        if self.dd_halt:
            return False, "drawdown halt (waits for the owner's Resume)", 0.0
        if self.daily_halt:
            return False, f"daily-loss halt ({self.daily_halt})", 0.0
        if now < self.pause_until:
            return False, f"desk loss-streak pause until {int((self.pause_until - now) / 60)} min from now", 0.0
        if now < float(self.cool.get(key) or 0):
            return False, f"strategy cooldown ({int((self.cool[key] - now) / 60)} min left)", 0.0
        if flagged and settings.get("desk_skip_flagged", True):
            return False, "flagged as underperforming on its forward record", 0.0
        if any(p["key"] == key for p in positions):
            return False, "already holds a desk position (duplicate)", 0.0
        if len(positions) >= int(settings["max_positions"]):
            return False, f"{int(settings['max_positions'])} desk positions already open", 0.0
        if any(p["side"] == -side for p in positions):
            return False, "opposite to an open desk position (the venue nets one position per contract)", 0.0
        same = sum(1 for p in positions if p["side"] == side)
        if same >= int(settings["max_same_direction"]):
            return False, f"{same} desk positions already {'long' if side > 0 else 'short'} (correlated exposure)", 0.0
        per = equity * settings["risk_pct"] / 100.0
        room = equity * settings["max_open_risk_pct"] / 100.0 - open_risk_inr
        if room < 0.25 * per:
            return False, f"open risk Rs {open_risk_inr:,.0f} is at the {settings['max_open_risk_pct']}% cap", 0.0
        return True, "" if room >= per else f"risk cut to Rs {room:,.0f} by the open-risk cap", min(per, room)


def clamp_settings(cur: dict, patch: dict) -> tuple[dict, list[str]]:
    """Validate a settings change from the page: numbers within their limits, switches as booleans."""
    out, notes = dict(cur), []
    for k, v in (patch or {}).items():
        if k in ("master_on", "records_on", "desk_skip_flagged"):
            out[k] = bool(v)
            notes.append(f"{k} = {out[k]}")
        elif k in C.SETTING_LIMITS:
            if v is None and k == "usd_inr_fixed":
                out[k] = None
                notes.append("usd_inr_fixed cleared (market rate)")
                continue
            try:
                x = float(v)
            except (TypeError, ValueError):
                notes.append(f"{k}: not a number, ignored")
                continue
            lo, hi = C.SETTING_LIMITS[k]
            x = min(max(x, lo), hi)
            if k in ("max_positions", "loss_streak", "cooldown_min", "desk_streak_pause_min", "max_same_direction",
                     "event_blackout_min"):
                x = int(round(x))
            out[k] = x
            notes.append(f"{k} = {x}")
        else:
            notes.append(f"{k}: unknown setting, ignored")
    return out, notes
