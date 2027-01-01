"""Telegram Live Trading Indian Option: reads the posts of the four channels. REAL MONEY follows from it.

STRICT: every word and every number of a call must be understood. If one is not, the post is "refused" and shown on the
page with the reason, never traded. Nothing is guessed: no strike, no side, no entry, no stop loss.

Pure Python: no network, no database, nothing of the app.

    parse_page(html)          the posts of https://t.me/s/<name> (or of one post's own page), oldest first
    read_post(channel, post)  what one post says: a call, a new stop loss, an exit, refused, or none
"""

from __future__ import annotations

import html as _html
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone

CHANNELS = ("MARKET_STOCK_OPTION", "SMOC_Trading", "Buls7", "OfficialHDFCSKY")

IST = timezone(timedelta(hours=5, minutes=30))
NONE = {"kind": "none"}


class _Unclear(Exception):
    """Looks like a call, but a part of it is missing or not understood."""


# ── the page ──────────────────────────────────────────────────────────────────────────────────────────────────────

_WRAP = re.compile(r'(?=<div class="tgme_widget_message_wrap)')
_TEXT = re.compile(r'<div class="tgme_widget_message_text js-message_text[^"]*"[^>]*>(.*?)</div>', re.S)
_QUOTE = re.compile(r'js-message_reply_text[^>]*>(.*?)</div>', re.S)
_REPLY = re.compile(r'<a class="tgme_widget_message_reply[^"]*" href="https://t\.me/([^"/]+)/(\d+)')


def _plain(h: str) -> str:
    """Telegram's HTML of a text -> the text as it is read."""
    h = re.sub(r"</?tg-emoji[^>]*>", "", h)
    h = re.sub(r"<br\s*/?>|</p>|</blockquote>", "\n", h)
    return _html.unescape(re.sub(r"<[^>]+>", "", h)).replace("\xa0", " ").strip()


def parse_page(html: str) -> list[dict]:
    """The posts of a channel's public page, oldest first. Works on the page of a single post too."""
    parts = _WRAP.split(html)[1:] or [html]
    out: dict[int, dict] = {}
    for p in parts:
        who = re.search(r'data-post="([^"/]+)/(\d+)"', p)
        times = re.findall(r'<time[^>]*datetime="([^"]+)"', p)
        if not who or not times:
            continue                                                        # an error page, or no post
        head = re.search(r'<div class="(tgme_widget_message [^"]*)"', p)
        texts = list(dict.fromkeys(t for t in map(_plain, _TEXT.findall(p)) if t))      # an album repeats its text
        answer, quote = _REPLY.search(p), _QUOTE.search(p)
        same = bool(answer) and answer[1].lower() == who[1].lower()          # an id of another channel means nothing here
        out[int(who[2])] = {
            "id": int(who[2]), "t": times[-1], "text": "\n".join(texts),
            "photo": "tgme_widget_message_photo_wrap" in p,
            "re": int(answer[2]) if same else None, "rt": _plain(quote[1])[:200] if quote else None,
            "fwd": "tgme_widget_message_forwarded_from" in p,
            "edited": bool(re.search(r'tgme_widget_message_meta[^>]*>\s*edited', p)),
            "service": bool(head) and "service_message" in head[1],
        }
    return [out[i] for i in sorted(out)]


# ── words and numbers ─────────────────────────────────────────────────────────────────────────────────────────────

NUM = r"\d+(?:\.\d+)?"
_TOKEN = re.compile(rf"{NUM}|BAJAJ-AUTO|[^\W\d_]+(?:&[^\W\d_]+)*|[/@-]")
MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
_MONTH = re.compile(r"(?:JAN(?:UARY)?|FEB(?:RUARY)?|MAR(?:CH)?|APR(?:IL)?|MAY|JUNE?|JULY?|AUG(?:UST)?|SEPT?(?:EMBER)?|"
                    r"OCT(?:OBER)?|NOV(?:EMBER)?|DEC(?:EMBER)?)")
_OPTION = {"CE": "CE", "CALL": "CE", "PE": "PE", "PUT": "PE"}


def _clean(text: str) -> str:
    """Capital letters, no emojis, one kind of dash and of letter: what the reading works on. Keeps the lines."""
    s = unicodedata.normalize("NFKC", text or "").upper().replace("’", "").replace("'", "").replace("`", "")
    out = []
    for c in s:
        if c == "\n" or c.isalnum() or c in ".,/@&%":
            out.append(c)
        elif unicodedata.category(c) == "Pd":                                # every dash
            out.append("-")
        elif unicodedata.category(c) not in ("Mn", "Me", "Cf"):               # marks that belong to an emoji vanish
            out.append(" ")
    s = re.sub(r"\b(?:RS\b\.?|INR\b)\s*(?=\d)", " ", "".join(out))
    s = re.sub(r"(?<![\d,.])\d{1,3}(?:,\d{2,3})*,\d{3}(?=\s*(?:CE|PE|CALL|PUT)\b)", lambda m: m[0].replace(",", ""), s)     # 80,100 CE
    s = re.sub(r"(?<![\d,.])([1-9]),(\d{3})(?!,?\d)", r"\1\2", s)             # a price of 1,200; but 40,60,100 is a list
    return re.sub(r"(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_])", " ", s)        # ABOVE400, 25000CE, 22TH


def _words(s: str) -> list[str]:
    return _TOKEN.findall(s)


def _is_num(t: str) -> bool:
    return t[:1].isdigit()


def _distance(a: str, b: str) -> int:
    """How many typing mistakes lie between two words (a letter wrong, missing, too many, or two exchanged)."""
    d = [[i + j if not i * j else 0 for j in range(len(b) + 1)] for i in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


def _above(w: str) -> bool:
    """ABOVE and its typing mistakes (ABOVW, ABIVE, ABOBE, ABOCE, BAOVE, ABIVW); not ABOUT."""
    return w == "ABV" or 4 <= len(w) <= 6 and w != "ABOUT" and w[0] in "AB" and w.count("B") in (1, 2) and _distance(w, "ABOVE") <= 2


def _target(w: str) -> bool:
    """TARGET(S) and its typing mistakes (TARGEY, TAGER, TAREGT, TAEGST)."""
    return w in ("TGT", "TGTS", "TG") or 5 <= len(w) <= 8 and w[0] == "T" and min(_distance(w, "TARGET"), _distance(w, "TARGETS")) <= 2


# ── the underlying ────────────────────────────────────────────────────────────────────────────────────────────────

# Angel's name -> the strikes that can belong to it. Wide on purpose: it only tells NIFTY from SENSEX ("BUY NIFTY 79200 PE").
INDEX = {"NIFTY": (10000, 50000), "BANKNIFTY": (30000, 120000), "SENSEX": (50000, 200000), "BANKEX": (35000, 150000),
         "FINNIFTY": (12000, 60000), "MIDCPNIFTY": (5000, 30000)}
_ALIAS = {"NIFTYBANK": "BANKNIFTY", "MIDCAPNIFTY": "MIDCPNIFTY", "NIFTYMIDCAP": "MIDCPNIFTY"}


def _underlying(name: str, strike: float, notes: list[str]) -> str:
    """Angel's name of what the option is on. An index must fit its strike; one wrong letter in an index is read."""
    name = _ALIAS.get(name, name)
    if name not in INDEX:
        near = [i for i, (lo, hi) in INDEX.items() if lo <= strike <= hi and len(name) >= 4 and _distance(name, i) == 1]
        if len(near) == 1:
            notes.append(f"{name} read as {near[0]}")
            return near[0]
        if not re.fullmatch(r"[A-Z][A-Z&-]{1,19}", name):
            raise _Unclear(f"the name {name[:30]} is not clear")
        return name                                                          # a share: Angel's list decides whether it exists
    lo, hi = INDEX[name]
    if not lo <= strike <= hi:
        raise _Unclear(f"{strike:g} is no strike of {name}: the index or the strike is written wrong")
    return name


# ── the numbers of a call ─────────────────────────────────────────────────────────────────────────────────────────


def _rising(targets: list[float], entry: list[float], notes: list[str]) -> list[float]:
    """The targets without typing mistakes: above the entry, not ten times of it, each higher than the one before."""
    good = [t for t in dict.fromkeys(targets) if entry[-1] < t <= 10 * entry[0]]
    best: list[list[float]] = []                                             # the longest rising row, the lowest numbers of it
    for t in good:
        row = max((r for r in best if r[-1] < t), key=lambda r: (len(r), -r[-1]), default=[]) + [t]
        best.append(row)
    keep = max(best, key=lambda r: (len(r), -r[-1]), default=[])
    lost = [f"{t:g}" for t in dict.fromkeys(targets) if t not in keep]
    if not keep:
        raise _Unclear("no target above the entry price")
    if targets[0] not in keep:
        raise _Unclear(f"the first target {targets[0]:g} is written wrong")          # the first lot is sold there: never the next one
    if lost:
        notes.append(f"target {', '.join(lost)} left out: a typing mistake")
    return keep


def _checked(name: str, strike: float, opt: str, expiry, ek: str, entry: list[float], targets: list[float],
             stop: float | None, hero: bool, notes: list[str], low: float = 0.15) -> dict:
    """The last checks that all channels share. A stop loss under `low` of the entry is taken as a typing mistake."""
    entry = sorted(dict.fromkeys(entry))
    if not entry[0] > 0 or entry[-1] > max(1.3 * entry[0], entry[0] + 5):
        raise _Unclear(f"the entry price {'-'.join(f'{e:g}' for e in entry)} is not clear")
    if entry[-1] > strike / 2:
        raise _Unclear(f"{entry[-1]:g} cannot be the price of an option at {strike:g}")
    targets = _rising(targets, entry, notes)
    if stop is not None and not low * entry[0] < stop < entry[0]:
        raise _Unclear(f"the stop loss {stop:g} does not fit the entry {entry[0]:g}")
    if stop is None:
        notes.append("no stop loss in the post")
    elif stop <= 0.15 * entry[0]:
        notes.append(f"the stop loss {stop:g} is almost none: nearly the whole price can be lost")
    return {"kind": "call", "underlying": name, "strike": strike, "option_type": opt, "expiry": expiry, "ek": ek,
            "entry": entry, "targets": targets, "stop": stop, "hero": hero, "notes": notes}


def _year(month: int, day: date) -> int:
    """The year of a month written without one: the nearest to the post's day."""
    return day.year + (month < day.month - 6) - (month > day.month + 6)


# ── the calls written by hand (the first three channels) ──────────────────────────────────────────────────────────

_SKIP = {"HERO", "ZERO", "AND", "TODAY", "TODAYS", "EXPIRY", "SPECIAL", "INTRADAY", "JACKPOT", "STOCK", "ALERT", "TRADE", "DEMO",
         "FREE", "LIVE"}                                                     # words that change nothing in a call
_PRICE = {"GOOD", "LOOKING", "BUY", "ENTRY", "PRICE", "AT", "@", "-", "NEAR", "AROUND", "CMP"}      # words before the entry price
_NO_STOP = {"TO", "PREMIUM", "ONLY", "VIP", "JOIN", "IN", "PAID", "GROUP", "FOR", "MEMBERS"}        # "FOR SL JOIN VIP"
_RESULT = re.compile(r"\b(?:MADE|DONE|HIT|PROFITS?|RETURNS?|ACHIEVED|SUMMARY|PERFORMANCE|LAKHS?|BOOKED|POINTS?|WATCHLIST)\b")


class _Hand:
    """One call, word by word."""

    def __init__(self, s: str, day: date):
        self.w, self.i, self.day = _words(s), 0, day
        self.entry: list[float] = []
        self.ek, self.targets, self.stop, self.expiry = "at", [], None, None
        self.seen: set[str] = set()
        self.notes: list[str] = []

    def at(self, n: int = 0) -> str:
        return self.w[self.i + n] if self.i + n < len(self.w) else ""

    def once(self, part: str) -> None:
        if part in self.seen:
            raise _Unclear(f"two {part} in one post")
        self.seen.add(part)

    def number(self) -> float:
        t = self.w[self.i]
        if len(t.partition(".")[2]) > 2:
            raise _Unclear(f"the number {t} is not clear")                        # 430.440 was meant as 430-440
        self.i += 1
        return float(t)

    def contract(self) -> tuple[str, float, str]:
        while self.at() in _SKIP or self.at() == "-":
            self.i += 1
        if self.at() == "BUY":
            self.i += 1
        name = []
        while self.at() and not _is_num(self.at()) and self.at() not in _OPTION and len(name) < 4:
            if self.at() not in ("-", "/", "@"):
                name.append(self.at())
            self.i += 1
        if name == ["NIFTY"] and self.at() == "50" and _is_num(self.at(1)):       # NIFTY 50 25000 CE
            self.i += 1
        if not name or not _is_num(self.at()):
            raise _Unclear("no name and strike at the beginning")
        if "BUY" in name:
            raise _Unclear(f"words before BUY that I do not know: {' '.join(name[:name.index('BUY')])}")
        strike = self.number()
        if self.at() not in _OPTION:
            raise _Unclear("CE or PE is missing after the strike")
        opt = _OPTION[self.at()]
        self.i += 1
        return _underlying("".join(name), strike, self.notes), strike, opt

    def read_entry(self) -> bool:
        """GOOD ABOVE @ 215 | LOOKING GOOD @ 185-190 | ABOVE AT 45-50 | 205-210"""
        j, up = self.i, False
        while j < len(self.w) and (self.w[j] in _PRICE or _above(self.w[j])):
            up = up or _above(self.w[j])
            j += 1
        if j >= len(self.w) or not _is_num(self.w[j]):
            return False
        more = [float(x) for k, x in enumerate(self.w[j:j + 9]) if k % 2 == 0 and _is_num(x) and (k == 0 or self.w[j + k - 1] == "/")]
        if "entry" in self.seen and up and not self.targets and len(more) > 1:      # a second "ABOVE 245/255/280": the targets
            self.notes.append("the second ABOVE read as the targets")
            self.i = j
            self.read_list()
            return True
        if j == self.i and "entry" in self.seen:
            return False                                                       # a number on its own, later in the post
        self.once("entry")
        self.ek, self.i = "above" if up else "at", j
        self.entry = [self.number()]
        if self.at() in ("-", "TO") and _is_num(self.at(1)):
            self.i += 1
            self.entry.append(self.number())
        if self.at() == "/" or len(self.entry) == 2 and self.entry[1] < self.entry[0]:
            raise _Unclear("the entry price is not clear")
        return True

    def read_list(self) -> None:
        self.once("target")
        while self.at() in ("-", "/", "@", "AT"):
            self.i += 1
        if not _is_num(self.at()):
            raise _Unclear("no number after the word target")
        self.targets = [self.number()]
        while True:
            if self.at() in ("/", "-") and _is_num(self.at(1)):
                self.i += 1
            elif not _is_num(self.at()) or self.ordinal(1) or float(self.at()) <= self.targets[-1]:
                break
            self.targets.append(self.number())

    def read_stop(self) -> None:
        self.once("stop loss")
        while self.at() in ("-", "@", "AT"):
            self.i += 1
        if _is_num(self.at()):
            self.stop = self.number()
            if self.at() in ("-", "/", "TO") and _is_num(self.at(1)) or self.at() in ("POINT", "POINTS", "PTS"):
                raise _Unclear("the stop loss is not clear")
            return
        while self.at() in _NO_STOP:                                            # "FOR SL JOIN VIP", "SL TO PREMIUM"
            self.i += 1

    def ordinal(self, n: int = 0) -> bool:
        """the word n places on belongs to a date: 5 TH JANUARY, 5 JAN"""
        return self.at(n) in ("ST", "ND", "RD", "TH") or bool(_MONTH.fullmatch(self.at(n)))

    def read_expiry(self) -> bool:
        """29 TH DECEMBER EXPIRY | OCTOBER EXPIRY | DEC SERIES"""
        j, dd = self.i, None
        if _is_num(self.at()) and self.ordinal(1):
            dd, j = float(self.at()), j + 1
            j += self.w[j] in ("ST", "ND", "RD", "TH")
        if j >= len(self.w) or not _MONTH.fullmatch(self.w[j]):
            return False
        self.once("expiry")
        m = MONTHS.index(self.w[j][:3]) + 1
        self.i, y = j + 1, _year(m, self.day)
        if self.at() in (str(y), str(y)[2:]) and self.at(1) in ("", "EXPIRY", "SERIES"):
            self.i += 1
        if self.at() in ("EXPIRY", "SERIES"):
            self.i += 1
        try:
            self.expiry = {"date": date(y, m, int(dd)).isoformat()} if dd else {"month": f"{y}-{m:02d}"}
        except ValueError:
            raise _Unclear("the expiry day does not exist") from None
        return True

    def read(self) -> dict:
        name, strike, opt = self.contract()
        while self.i < len(self.w):
            t = self.at()
            if t in ("-", "/") or t in _SKIP:
                self.i += 1
            elif t in ("KEEP", "FOR", "STRICT", "WITH", "MY") and (self.at(1) in ("SL", "STOPLOSS", "STOP") or _target(self.at(1))):
                self.i += 1
            elif t in ("SL", "STOPLOSS") or t == "STOP" and self.at(1) == "LOSS":
                self.i += 1 + (t == "STOP")
                self.read_stop()
            elif _target(t):
                self.i += 1
                self.read_list()
            elif self.read_expiry() or self.read_entry():
                pass
            else:
                raise _Unclear(f"I do not know these words: {' '.join(self.w[self.i:self.i + 6])}")
        if not self.entry:
            raise _Unclear("no entry price")
        if not self.targets:
            raise _Unclear("no target")
        return _checked(name, strike, opt, self.expiry, self.ek, self.entry, self.targets, self.stop,
                        "HERO" in self.w and "ZERO" in self.w, self.notes)


def _hand_call(s: str, post: dict, day: date) -> dict:
    """A call written by hand, refused, or none."""
    w = _words(s)
    options = sum(x in _OPTION and i > 0 and _is_num(w[i - 1]) for i, x in enumerate(w))
    first = next((x for x in w if x not in _SKIP and x not in ("-", "/", "@")), "")
    asks = first == "BUY" or "STOCK ALERT" in s or re.search(r"\b(?:ENTRY|BUY)\W+\S*\s*@?\s*\d", s) is not None
    shaped = options or first == "BUY" and any(map(_target, w)) and sum(map(_is_num, w)) > 2      # CE or PE forgotten
    bare = options == 1 and any(map(_target, w)) and any(map(_above, w))        # NIFTY 25000 CE ABOVE 150 TARGET 170, no BUY
    if not (asks and shaped or bare) or "WATCHLIST" in w:
        return NONE
    if first != "BUY" and _RESULT.search(s):
        return NONE                                                            # "BUY Price @360, Made a High @450"
    try:
        if {"SELL", "SHORT", "WRITE", "FUT", "FUTURE", "FUTURES"} & set(w):
            return NONE
        if options > 1:
            raise _Unclear("more than one option in the post")
        if not asks:
            raise _Unclear("the word BUY is missing")
        call = _Hand(s, day).read()
        if post.get("re"):
            raise _Unclear("written as an answer to another post")
        if post.get("fwd"):
            raise _Unclear("forwarded from another channel")
        return call
    except _Unclear as exc:
        return {"kind": "refused", "why": str(exc)}


# ── answers to a call: a new stop loss, or out of it ──────────────────────────────────────────────────────────────

_NEW_STOP = re.compile(r"(?:SL|STOP\s*LOSS)[\s@.-]*(\d+(?:\.\d{1,2})?)(?!\.?\d|[\d.]*\s*(?:%|POINTS?\b|PTS?\b|HIT\b|[/-]\s*\d))")
_OUT = {"BOOK", "BOOKED", "EXIT", "CLOSE", "FULL", "YOUR", "THE", "PROFIT", "PROFITS", "EVERYONE", "ALL", "NOW", "THIS", "TRADE",
        "ANYONE", "HOLDING", "AND", "ENJOY", "HERE", "FROM", "PLEASE", "POSITION", "POSITIONS", "IN", "CALL"}


def _answer(s: str, post: dict) -> dict | None:
    """SL-440 | BOOK FULL PROFITS | EXIT & BOOKED THE PROFIT & ENJOY. Only answers count: they name the call they mean."""
    if not post.get("re"):
        return None
    s = s.strip(" \n.,-/@&")
    m = _NEW_STOP.match(s)
    if m and float(m[1]) > 0:
        return {"kind": "stop", "re": int(post["re"]), "stop": float(m[1])}
    for line in s.split("\n"):
        w = re.findall(r"[^\W\d_]+", line)
        if not w or set(w) - _OUT or re.search(r"\d", line):
            continue                                                            # one other word, and it is talk
        if "EXIT" in w or w[0] == "CLOSE" or w[0] == "BOOK" and {"PROFIT", "PROFITS", "TRADE"} & set(w):
            return {"kind": "exit", "re": int(post["re"]), "contract": None, "issued": None, "words": " ".join(w)}
    return None


# ── HDFC SKY: written by a machine ────────────────────────────────────────────────────────────────────────────────

_RS = r"(?:₹|RS\.?|INR)?\s*([\d,]+(?:\.\d+)?)"
_END = r"(?![\d.,]*\d|\s*[/-]?\s*₹?\s*\d)"                                     # the number ends here, no second one follows
_SKY = r"([A-Z0-9][A-Z0-9&-]*)\s*•\s*(\d{1,2})\s+([A-Z]{3})[A-Z]*\s+(\d{4})\s*•\s*([\d,]+(?:\.\d+)?)\s*•\s*(CALL|PUT|CE|PE)\s+AT\s*" + _RS
_SKY_BUY = re.compile(r"\bBUY\s+" + _SKY + _END)
_SKY_OUT = re.compile(r"\bBOOK\s+PROFIT\s+IN\s+" + _SKY)
_SKY_ISSUED = re.compile(r"\b(BUY|SELL)\s+CALL\s+ISSUED\s+ON\s+(\d{1,2})-(\d{1,2})-(\d{4})(?:\s+AT\s*" + _RS + ")?")


def _n(x: str) -> float:
    return float(x.replace(",", ""))


def _sky_contract(m: re.Match) -> tuple[str, float, str, str]:
    if m[3] not in MONTHS:
        raise _Unclear(f"the month {m[3]} is not clear")
    return m[1], _n(m[5]), _OPTION[m[6]], date(int(m[4]), MONTHS.index(m[3]) + 1, int(m[2])).isoformat()


def _sky(text: str, post: dict) -> dict:
    s = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text).upper())
    if "MTF " in s or re.search(r"•\s*FUT\b", s):
        return NONE                                                             # shares on credit, futures
    if not re.search(r"•\s*(?:CALL|PUT|CE|PE)\b", s):
        if re.search(r"\bBUY\b.{0,60}\d\s*-?\s*(?:CALL|PUT|CE|PE)\b.*\bTARGET", s) and not re.search(r"\bSELL\b", s):
            return {"kind": "refused", "why": "the wording of HDFC SKY is new"}
        return NONE                                                             # news, adverts
    try:
        if "BOOK" in s and re.search(r"\bPROFIT IN\b", s):
            m, i = _SKY_OUT.search(s), _SKY_ISSUED.search(s)
            if i and i[1] == "SELL":
                return NONE                                                     # the end of an option that was sold
            if not m or not i:
                raise _Unclear("a Book Profit message that I cannot read")
            name, strike, opt, expiry = _sky_contract(m)
            return {"kind": "exit", "re": None,
                    "contract": {"underlying": name, "strike": strike, "option_type": opt, "expiry": expiry},
                    "issued": date(int(i[4]), int(i[3]), int(i[2])).isoformat(), "issued_price": _n(i[5]) if i[5] else None,
                    "words": f"Book Profit at Rs {_n(m[7]):g}" + (f", call issued at Rs {_n(i[5]):g}" if i[5] else "")}
        if re.search(r"\bSELL\b", s) and not re.search(r"\bBUY\b", s):
            return NONE
        m = _SKY_BUY.search(s)
        t = re.search(r"•\s*TARGETS?\s*:\s*((?:(?:₹|RS\.?)?\s*[\d,]+(?:\.\d+)?\s*(?:[&/]\s*)?)+)" + _END, s)
        sl = re.search(r"•\s*STOP\s*LOSS\s*:\s*" + _RS + _END, s)
        if not m or not t or not sl or len(re.findall(r"\bBUY\s+[A-Z0-9&-]+\s*•", s)) != 1 or re.search(r"\bSELL\b", s):
            raise _Unclear("the wording of HDFC SKY is new")
        name, strike, opt, expiry = _sky_contract(m)
        notes: list[str] = []
        until = re.search(r"VALID\s+UP\s*TO\s*:\s*(\d{1,2})-(\d{1,2})-(\d{4})", s)
        if until and (d := f"{until[3]}-{int(until[2]):02d}-{int(until[1]):02d}") > _day(post).isoformat():
            notes.append(f"the channel gives this idea until {d}")
        if post.get("fwd"):
            raise _Unclear("forwarded from another channel")
        if name not in INDEX and not re.fullmatch(r"[A-Z0-9][A-Z0-9&-]{1,19}", name):
            raise _Unclear(f"the name {name} is not clear")
        return _checked(_underlying(name, strike, notes) if name in INDEX else name, strike, opt, {"date": expiry}, "at", [_n(m[7])],
                        [_n(x) for x in re.findall(r"[\d,]*\d(?:\.\d+)?", t[1])], _n(sl[1]), False, notes,
                        low=0)                                                  # its "Stoploss: ₹1" on an expiry afternoon is meant
    except _Unclear as exc:
        return {"kind": "refused", "why": str(exc)}


# ── one post ──────────────────────────────────────────────────────────────────────────────────────────────────────


def _day(post: dict) -> date:
    t = datetime.fromisoformat(str(post["t"]))
    return (t.astimezone(IST) if t.tzinfo else t).date()                       # without an offset it is Indian time


def read_post(channel: str, post: dict) -> dict:
    """What one post says. Never raises."""
    try:
        text = post.get("text") or ""
        if post.get("service") or not text.strip() or re.search(r"\bpinned «", unicodedata.normalize("NFKC", text)):
            return NONE
        if channel == "OfficialHDFCSKY":
            return _sky(text, post)
        s = _clean(text)
        return _answer(s, post) or _hand_call(s, post, _day(post))
    except Exception as exc:  # noqa: BLE001 - one odd post must never stop the desk
        return {"kind": "refused", "why": f"could not be read ({type(exc).__name__})"}
