"""Telegram Live Trading Indian Option (REAL MONEY): are the posts of the four channels read right, and the unclear ones refused?

Run:  python backend/tests/telegram_live/verify_reader.py

No network, no Mongo, nothing of the app. The posts are short and made up, in the wording of the channels.
"""

import importlib.util
import json
import random
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
FILE = Path(__file__).resolve().parents[2] / "app" / "services" / "telegram_live_reader.py"
_spec = importlib.util.spec_from_file_location("telegram_live_reader", FILE)
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

SML, SMOC, BULLS, SKY = R.CHANNELS
FAILURES: list[str] = []


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {label}{(' - ' + str(detail)) if detail != '' and not ok else ''}")
    if not ok:
        FAILURES.append(label)


def section(title):
    print(f"\n{title}")


def read(ch, text, t="2026-12-21T09:20:00", re=None, **more):
    return R.read_post(ch, {"id": 500, "t": t, "text": text, "photo": False, "re": re, "rt": None, "fwd": False, "edited": False,
                            "service": False, **more})


def short(r):
    """SENSEX 81300 CE above 470 > 500/550 SL 440 [2026-12-24]"""
    if r["kind"] != "call":
        return r["kind"]
    num = lambda xs, by: by.join(f"{x:g}" for x in xs)  # noqa: E731
    exp = f" [{next(iter(r['expiry'].values()))}]" if r["expiry"] else ""
    return (f"{r['underlying']} {r['strike']:g} {r['option_type']} {r['ek']} {num(r['entry'], '-')} > {num(r['targets'], '/')} "
            f"SL {'-' if r['stop'] is None else format(r['stop'], 'g')}{exp}")


def call(ch, label, text, want, note=None, **more):
    got = read(ch, text, **more)
    ok = short(got) == want and (note is None or any(note in n for n in got.get("notes", [])))
    check(label, ok, got)
    return got


def refused(ch, label, text, why, **more):
    got = read(ch, text, **more)
    check(label, got["kind"] == "refused" and why in got["why"], got)


def none(ch, label, text, **more):
    got = read(ch, text, **more)
    check(label, got == {"kind": "none"}, got)


# ── 1. Stock Market Learning ──────────────────────────────────────────────────────────────────────────────────────
section("1. Stock Market Learning: the wordings of its calls")
WANT = "SENSEX 80100 CE above 410 > 440/480/520 SL -"
got = call(SML, "the usual post", "BUY SENSEX  80100 CE. ABOVE 410\nTARGET-440/480/520++!", WANT, "no stop loss")
check("all keys of the interface, nothing else", set(got) == {"kind", "underlying", "strike", "option_type", "expiry", "ek", "entry",
                                                              "targets", "stop", "hero", "notes"}, sorted(got))
check("numbers are floats, hero is off, no expiry", isinstance(got["strike"], float) and got["hero"] is False and got["expiry"] is None, got)
for w in ("ABOVW", "ABIVE", "ABOBE", "ABOCE", "BAOVE", "ABIVW", "ABOVR", "ABV", "above"):
    call(SML, f"{w} is ABOVE", f"BUY SENSEX 80100 CE. {w} 410\nTARGET-440/480/520+++", WANT)
call(SML, "ABOVE410 without a space", "BUY SENSEX 80100 CE ABOVE410\nTarget-440/480/520+++", WANT)
call(SML, "ABOVE  AT 45-50", "BUY NIFTY 24500 PE ABOVE  AT 45-50\nTARGET-60/80/100+++", "NIFTY 24500 PE above 45-50 > 60/80/100 SL -")
call(SML, "AT ABOVE 410", "BUY SENSEX 80100 CE AT ABOVE 410\nTARGET-440/480/520++", WANT)
call(SML, "no word at all: CE 410", "BUY SENSEX 80100 CE 410\nTARGET-440/480/520+++", WANT.replace("above", "at"))
call(SML, "no word, two prices: PE 430-440", "BUY SENSEX 80100 PE 430-440\nTARGET-470/500+++", "SENSEX 80100 PE at 430-440 > 470/500 SL -")
call(SML, "the entry on the next line", "BUY SENSEX 80100 CE\nABOVE 410\nTARGET-440/480/520+++", WANT)
call(SML, "a second ABOVE with a list: the targets", "BUY NIFTY 24500 PE ABOVE 130\nABOVE 145/155/180+++",
     "NIFTY 24500 PE above 130 > 145/155/180 SL -", "second ABOVE")
for w in ("TARGEY", "TAGER", "TAEGST", "TAREGT", "TARGETS", "TGT", "Target"):
    call(SML, f"{w} is TARGET", f"BUY SENSEX 80100 CE. ABOVE 410\n{w}-440/480/520+++", WANT)
call(SML, "a target typed wrong in the middle is left out", "BUY NIFTY 24500 PE. ABOVE 225-230\nTARGET-245/155/280+++",
     "NIFTY 24500 PE above 225-230 > 245/280 SL -", "155 left out")
call(SML, "... and one far too high in the middle", "BUY NIFTY 24500 CE. ABOVE 230\nTARGET-245/1555/280+++",
     "NIFTY 24500 CE above 230 > 245/280 SL -", "1555 left out")
call(SML, "... and one with a zero too many at the end", "BUY SENSEX 80100 PE. ABOVE 400\nTARGET-450/500/5600",
     "SENSEX 80100 PE above 400 > 450/500 SL -", "5600 left out")
call(SML, "the same target twice counts once", "BUY SENSEX 80100 PE. ABOVE 400\nTARGET-450/500/500++!!!", "SENSEX 80100 PE above 400 > 450/500 SL -")
call(SML, "one target with pluses", "BUY SENSEX 80100 PE. ABOVE 400\nTARGET 500+", "SENSEX 80100 PE above 400 > 500 SL -")
call(SML, "targets with commas", "BUY SENSEX 80100 CE. ABOVE 410\nTARGET-440,480,520+++", WANT)
call(SML, "... 40,60,100 is a list, not a number", "BUY NIFTY 24500 CE ABOVE 30\nTARGET-40,60,100", "NIFTY 24500 CE above 30 > 40/60/100 SL -")
call(SML, "SENSEN is SENSEX, with a note", "BUY SENSEN 80100 CE. ABOVE 410\nTARGET-440/480/520++", WANT, "SENSEN read as SENSEX")
call(SML, "BANK NIFTY in two words", "BUY BANK NIFTY 62000 PE. ABOVE 470\nTARGET-500/550/600++", "BANKNIFTY 62000 PE above 470 > 500/550/600 SL -")
call(SML, "a strike of 1,00,100", "BUY SENSEX 1,00,100 CE ABOVE 410\nTARGET-440/480", "SENSEX 100100 CE above 410 > 440/480 SL -")
call(SML, "thousands commas: 80,100 and 1,200", "BUY SENSEX 80,100 CE ABOVE 1,200\nTARGET-1,300/1,400", "SENSEX 80100 CE above 1200 > 1300/1400 SL -")
call(SML, "a stop loss inside the post", "BUY NIFTY 24500 CE ABOVE 50\nTARGET-60/70/90+++\nSL-40", "NIFTY 24500 CE above 50 > 60/70/90 SL 40")
call(SML, "CALL and PUT instead of CE and PE", "BUY SENSEX 80100 PUT ABOVE 410\nTARGET-440/480/520", WANT.replace("CE", "PE"))
got = call(SML, "HERO AND ZERO", "HERO AND ZERO\nBUY NIFTY 24500 CE ABOVE 15-20\nTARGET-40/70/100+++", "NIFTY 24500 CE above 15-20 > 40/70/100 SL -")
check("... hero is on", got.get("hero") is True, got)

# ── 2. SHARE MARKET OPTION CALLS ──────────────────────────────────────────────────────────────────────────────────
section("2. SHARE MARKET OPTION CALLS")


def smoc(price="🟢 GOOD ABOVE @150", sl="🟤 FOR SL JOIN #VIP", exp="22TH DECEMBER EXPIRY ✅", name="NIFTY 24600 CE", tp="170/190++"):
    return f"✳️ BUY {name}✳️\n\n{price}\n\n{sl}\n\n🟣FOR TARGET'S :- {tp}\n\n{exp}"


WANT = "NIFTY 24600 CE above 150 > 170/190 SL - [2026-12-22]"
call(SMOC, "the usual post, 22TH DECEMBER", smoc(), WANT, "no stop loss")
call(SMOC, "LOOKING GOOD @185-190 is a price, not a breakout", smoc("🟢LOOKING GOOD @185-190", tp="210/225+"),
     "NIFTY 24600 CE at 185-190 > 210/225 SL - [2026-12-22]")
for w in ("🟤SL TO PREMIUM", "🟤SL ONLY #VIP", "🟤 FOR SL #JOIN_VIP", "🟤 SL PAID GROUP"):
    call(SMOC, f"no stop loss given: {w[1:].strip()}", smoc(sl=w), WANT)
call(SMOC, "KEEP SL 130", smoc(sl="🟤KEEP SL 130"), WANT.replace("SL -", "SL 130"))
call(SMOC, "KEEP SL :- 130", smoc(sl="🟤 KEEP SL :- 130"), WANT.replace("SL -", "SL 130"))
call(SMOC, "only the month: OCTOBER EXPIRY", smoc(exp="OCTOBER EXPIRY ✅"), WANT.replace("2026-12-22", "2026-10"), t="2026-10-21T10:00:00")
for w, t, d in (("1ST DECEMBER EXPIRY", "2026-12-01", "2026-12-01"), ("23RD NOVEMBER EXPIRY", "2026-11-20", "2026-11-23"),
                ("5TH JANUARY EXPIRY", "2026-12-30", "2027-01-05"), ("29TH DEC EXPIRY", "2027-01-01", "2026-12-29"),
                ("22 DEC 2026 EXPIRY", "2026-12-21", "2026-12-22")):
    call(SMOC, f"{w}, posted on {t}: {d}", smoc(exp=w), WANT.replace("2026-12-22", d), t=f"{t}T10:00:00")
call(SMOC, "an expiry that is over stays as it is written", smoc(exp="17TH DECEMBER EXPIRY"), WANT.replace("12-22", "12-17"))

# ── 3. STOCK EXPERT ───────────────────────────────────────────────────────────────────────────────────────────────
section("3. STOCK EXPERT")


def bulls(name="INFY 1700 PE", a="42", sl="₹ 30", tp="₹52 / ₹60+🎯", more=""):
    return f"📊 Stock Alert –  {name} \n\n🔹 Entry Above : {a}\n🔹 Stoploss : {sl}\n🔹 Targets : {tp}{more}"


WANT = "INFY 1700 PE above 42 > 52/60 SL 30"
call(BULLS, "the usual post", bulls(), WANT)
call(BULLS, "#DEC_SERIES", bulls(more="\n🔹 #DEC_SERIES"), WANT + " [2026-12]")
call(BULLS, "#JAN_SERIES posted in December is next year", bulls(more="\n🔹 #JAN_SERIES"), WANT + " [2027-01]")
call(BULLS, "M&M", bulls("M&M 3600 CE"), "M&M 3600 CE above 42 > 52/60 SL 30")
call(BULLS, "BAJAJ-AUTO", bulls("BAJAJ-AUTO 9800 CE", "210", "₹ 170", "₹250 / ₹290+"), "BAJAJ-AUTO 9800 CE above 210 > 250/290 SL 170")
call(BULLS, "prices with a point", bulls("PNB 130 CE", "3.25", "₹ 2.45", "₹4.10 / ₹5+"), "PNB 130 CE above 3.25 > 4.1/5 SL 2.45")
call(BULLS, "a strike with a point", bulls("ITC 412.5 CE", "9", "₹ 6", "₹12 / ₹15"), "ITC 412.5 CE above 9 > 12/15 SL 6")

# ── 4. HDFC SKY ───────────────────────────────────────────────────────────────────────────────────────────────────
section("4. HDFC SKY, written by a machine")
END = "\n\n\n \n Trade Now: https://example.com/M0Vy/25hk9\n  \n Disclaimer: http://example.com/disclaimer"


def sky(what="Buy NIFTY • 29 Dec 2026 • 24500 • CALL at ₹112.6", tp="₹170", sl="₹78", upto="29-12-2026", head="Expert F&O idea of the day💡"):
    return f"{head}\n\n\n \n {what} • Target: {tp} • Potential Returns: 50.98% • Stoploss: {sl} • Valid upto: {upto}{END}"


WANT = "NIFTY 24500 CE at 112.6 > 170 SL 78 [2026-12-29]"
call(SKY, "the usual post, with the day until which it is meant", sky(), WANT, "until 2026-12-29")
got = call(SKY, "INTRADAY SPECIAL", "INTRADAY SPECIAL!\n\nBuy BANKNIFTY • 29 Dec 2026 • 62000 • PUT at ₹1,088 \n\n• Target: ₹1,200  • Potential "
           f"Returns: Upto 10.29% • Stoploss: ₹941 {END}", "BANKNIFTY 62000 PE at 1088 > 1200 SL 941 [2026-12-29]")
check("... no note: nothing is missing", got.get("notes") == [], got)
call(SKY, "a share, its strike with a comma", sky("Buy M&M • 29 Dec 2026 • 3,600 • CALL at ₹112.6"),
     "M&M 3600 CE at 112.6 > 170 SL 78 [2026-12-29]")
call(SKY, "a name that begins with a digit", sky("Buy 360ONE • 29 Dec 2026 • 1200 • CALL at ₹112.6"), "360ONE 1200 CE at 112.6 > 170 SL 78 [2026-12-29]")
call(SKY, "two targets", sky(tp="₹170 & ₹190"), WANT.replace("170", "170/190"))
call(SKY, "its stop loss of 1 rupee is meant, with a note", sky(sl="₹1"), WANT.replace("SL 78", "SL 1"), "almost none")
none(SKY, "a sold option", sky("Sell NIFTY • 29 Dec 2026 • 24500 • CALL at ₹112.6", "₹60", "₹150"))
none(SKY, "a bought future", sky("Buy NIFTY • 29 Dec 2026 • FUT at ₹24510", "₹24800", "₹24300"))
none(SKY, "a share on credit (MTF)", f"MTF SHORT-TERM PICK!\n\nEXAMPLE LTD \n\n• Buy at ₹1533 \n• Target: ₹1625 \n• Stoploss: ₹1455 \n• Valid Upto: 10 days{END}")
none(SKY, "a spread", "📈 Nifty Bear Put Spread is LIVE\n\n👉 BUY NIFTY 24600 PE (22 Dec Expiry)\n👉 SELL NIFTY 24500 PE (22 Dec Expiry)")
none(SKY, "news", "Market closes higher: Nifty at 24,512, up 0.4%. Top gainers: INFY, TCS")
refused(SKY, "a new wording is shown, not traded", "Buy NIFTY 24500 CALL at ₹112.6, Target ₹170, Stoploss ₹78", "wording of HDFC SKY is new")
refused(SKY, "no target", f"Buy NIFTY • 29 Dec 2026 • 24500 • CALL at ₹112.6 • Stoploss: ₹78{END}", "wording of HDFC SKY is new")
refused(SKY, "no stop loss: the machine always writes one", sky().replace(" • Stoploss: ₹78", ""), "wording of HDFC SKY is new")
refused(SKY, "the word Stoploss written wrong: never a trade without it", sky().replace("Stoploss", "Stploss"), "wording of HDFC SKY is new")
refused(SKY, "a price with two points", sky(sl="₹78..5"), "wording of HDFC SKY is new")
refused(SKY, "two prices", sky("Buy NIFTY • 29 Dec 2026 • 24500 • CALL at ₹112 115"), "wording of HDFC SKY is new")
refused(SKY, "two options in one post", sky() + sky("Buy NIFTY • 29 Dec 2026 • 24600 • PUT at ₹90"), "wording of HDFC SKY is new")
refused(SKY, "an entry range is new", sky("Buy NIFTY • 29 Dec 2026 • 24500 • CALL at ₹112 - ₹115"), "wording of HDFC SKY is new")
refused(SKY, "a day that does not exist", sky("Buy NIFTY • 31 Nov 2026 • 24500 • CALL at ₹112.6"), "could not be read")
refused(SKY, "the stop loss above the entry", sky(sl="₹178"), "stop loss 178 does not fit")
refused(SKY, "the target below the entry", sky(tp="₹100"), "no target above the entry")
refused(SKY, "the strike of another index", sky("Buy NIFTY • 29 Dec 2026 • 80500 • CALL at ₹112.6"), "no strike of NIFTY")

# ── 5. refused ────────────────────────────────────────────────────────────────────────────────────────────────────
section("5. Looks like a call, but is not clear: refused with the reason")
OK = "BUY NIFTY 24500 CE ABOVE 150\nTARGET-170/190+++"
check("(the clear post that the next ones are made of is a call)", read(SML, OK)["kind"] == "call")
refused(SML, "a strike of SENSEX at NIFTY", OK.replace("24500", "74700"), "no strike of NIFTY")
refused(SML, "a strike of NIFTY at SENSEX", OK.replace("NIFTY", "SENSEX"), "no strike of SENSEX")
refused(SML, "a strike of NIFTY at BANKNIFTY", OK.replace("NIFTY", "BANK NIFTY"), "no strike of BANKNIFTY")
refused(SML, "a digit too many in the strike", OK.replace("24500", "245000"), "no strike of NIFTY")
refused(SML, "CE or PE forgotten", OK.replace(" CE", ""), "CE or PE is missing")
refused(SML, "the strike forgotten", OK.replace("24500 ", ""), "no name and strike")
refused(SML, "the name forgotten", OK.replace("NIFTY ", ""), "no name and strike")
refused(SML, "no entry price", "BUY NIFTY 24500 CE\nTARGET-170/190+++", "no entry price")
refused(SML, "no target", "BUY NIFTY 24500 CE ABOVE 150", "no target")
refused(SML, "TARGET without a number", "BUY NIFTY 24500 CE ABOVE 150\nTARGET- OPEN", "no number after the word target")
refused(SML, "all targets below the entry", OK.replace("170/190", "120/140"), "no target above the entry")
refused(SML, "the first target is the wrong one: 45 for 165", OK.replace("170/190", "45/180/200"), "first target 45 is written wrong")
refused(SML, "... or glued to the second", OK.replace("170/190", "170180/200"), "first target 170180 is written wrong")
refused(SML, "a point for the dash in the entry", OK.replace("150", "150.155"), "number 150.155 is not clear")
refused(SML, "a point for the stroke in the targets", OK.replace("170/190", "170.190"), "number 170.190 is not clear")
refused(SML, "a stop loss above the entry", OK + "\nSL-160", "stop loss 160 does not fit")
refused(SML, "a stop loss at the entry", OK + "\nSL-150", "stop loss 150 does not fit")
refused(SML, "a stop loss of 15 at 150: a zero is missing", OK + "\nSL-15", "stop loss 15 does not fit")
refused(SML, "a stop loss as a distance", OK + "\nSL-20 POINTS", "stop loss is not clear")
refused(SML, "two stop losses", OK + "\nSL-130-140", "stop loss is not clear")
refused(SML, "BELOW", OK.replace("ABOVE", "BELOW"), "I do not know these words: BELOW")
refused(SML, "a word that could mean anything", OK + "\nONLY IF NIFTY CROSSES 24600", "I do not know these words")
refused(SML, "a second entry price", OK + "\nAT 120", "two entry")
refused(SML, "two lists of targets", OK + "\nTARGET 200/250", "two target")
refused(SML, "two expiries", OK + "\n22TH DECEMBER EXPIRY\nJANUARY EXPIRY", "two expiry")
refused(SML, "an entry range from high to low", OK.replace("150", "150-140"), "entry price is not clear")
refused(SML, "an entry range that is too wide", OK.replace("150", "50-150"), "entry price 50-150 is not clear")
refused(SML, "two options in one post", OK + "\nBUY NIFTY 24600 PE ABOVE 120\nTARGET-140", "more than one option")
refused(SML, "two sides: 24500 CE / 24500 PE", "BUY NIFTY 24500 CE 24500 PE ABOVE 150\nTARGET-170/190", "more than one option")
refused(SML, "the word BUY is missing", OK.replace("BUY ", ""), "the word BUY is missing")
refused(SML, "words before BUY", "GOOD MORNING " + OK, "words before BUY")
refused(SML, "the price is higher than an option can be", "BUY NIFTY 24500 CE ABOVE 15000\nTARGET-17000", "cannot be the price")
refused(SMOC, "a day that does not exist", smoc(exp="31ST NOVEMBER EXPIRY"), "expiry day does not exist")
refused(SML, "written as an answer to another post", OK, "answer to another post", re=499)
refused(SML, "forwarded from another channel", OK, "forwarded", fwd=True)
refused(BULLS, "an entry BELOW", bulls().replace("Above", "Below"), "BELOW")

# ── 6. none ───────────────────────────────────────────────────────────────────────────────────────────────────────
section("6. No call at all: not shown, not traded")
none(SML, "a watchlist", "ADD WATCHLIST 5TH JAN NIFTY AND 31ST DEC SENSEX \n\n24500 CE AND 24550 CE\n24750 PE AND 24800 PE")
none(SML, "a watchlist with one option", "ADD WATCHLIST\nBUY NIFTY 24500 CE ABOVE 150\nTARGET-170/190")
none(SML, "a price reached", "470🚀🚀🚀🚀🚀", re=499)
none(SML, "a target reached", "TARGET DONE 500🚀🚀", re=499)
none(SMOC, "a price reached with the name", "NIFTY 225 +++🚀🚀🚀🚀🚀")
none(SMOC, "the pinned call is not a second call", "SHARE MARKET OPTION CALLS pinned «" + smoc().replace("\n\n", " ") + "»")
none(SMOC, "... also when the page marks it as a service post", smoc(), service=True)
none(SMOC, "the demo result of a call", "👆💜 FREE Paid Demo Call👆\n\n💹 NIFTY 29TH DEC 24500 CE\n\n👉BUY Price @215+++🔥\n\n👉Made a High @235++🚀\n\nAll Targets Done")
none(SMOC, "averaging down is never followed", "Make average now @140", re=499)
none(SML, "option selling", "SELL NIFTY 24500 CE ABOVE 150\nTARGET-120/100")
none(SML, "... also with BUY in another line", "BUY NIFTY 24600 CE AND SELL 24700 CE\nTARGET-20/40")
none(SML, "a future", "BUY NIFTY DEC FUT ABOVE 24500\nTARGET-24600/24700/24800")
none(BULLS, "a share", "BUY INFY ABOVE 1700 FOR SWING")
none(BULLS, "a brag", "₹64+\n\n\n\n❤️", re=499)
none(BULLS, "a day summary", "TODAY PERFORMANCE\nINFY 1700 PE 42 TO 60 TARGET DONE\nBUY PREMIUM 999")
none(SML, "a photo without a text", "", photo=True)
none(SML, "a greeting", "GOOD MORNING TRADERS 🌞 BUY LOW SELL HIGH")

# ── 7. a new stop loss, out of the call ───────────────────────────────────────────────────────────────────────────
section("7. Answers to a call")


def stop(label, text, want):
    got = read(SML, text, re=499)
    check(label, got == ({"kind": "stop", "re": 499, "stop": want} if want else {"kind": "none"}), got)


stop("SL-440", "SL-440", 440.0)
stop("SL-215 ZERO RISK", "SL-215 ZERO RISK", 215.0)
stop("Sl 40.5", "Sl 40.5", 40.5)
stop("STOPLOSS : ₹ 85", "STOPLOSS : ₹ 85", 85.0)
stop("the risk in words behind it", "SL-490 BAS 20 POINT KA RISK HAI AB", 490.0)
stop("not at the beginning: no new stop loss", "50 KE UPAR HOLD HOTE HE SL-40 LAGA LENA", None)
stop("a distance is no stop loss", "SL-20 POINTS", None)
stop("... nor a part of the price", "SL 10%", None)
stop("... nor two numbers", "SL-410-420", None)
stop("... nor two glued by a point", "SL-410.420", None)
stop("the stop loss was hit", "SL HIT", None)
stop("SL 400 HIT", "SL 400 HIT", None)
none(SML, "not an answer: for which call?", "SL-430")


def out(label, text, words, ch=SMOC):
    got = read(ch, text, re=499)
    want = {"kind": "exit", "re": 499, "contract": None, "issued": None, "words": words} if words else {"kind": "none"}
    check(label, got == want, got)


out("BOOK FULL PROFITS", "💐💐 BOOK FULL PROFITS 💐💐", "BOOK FULL PROFITS")
out("Anyone Holding EXIT", "Anyone Holding EXIT", "ANYONE HOLDING EXIT")
out("BOOK THIS TRADE NOW", "BOOK 💰👆 THIS TRADE NOW😁", "BOOK THIS TRADE NOW")
out("under a line of praise", "All Targets Achieved Successfully 🚀\n\n💐 BOOK PROFITS EVERYONE 💐", "BOOK PROFITS EVERYONE")
out("EXIT & BOOKED THE PROFIT", "EXIT & BOOKED THE PROFIT & ENJOY💰💰", "EXIT BOOKED THE PROFIT ENJOY", BULLS)
out("EXIT", "EXIT", "EXIT", SML)
for w in ("SAFE TRADERS CAN BOOKED THEIR PROFIT HERE", "GOOD PROFIT BOOK BY PREMIUM MEMBERS", "Members Are Already Booking",
          "PROFIT BOOKED 💰", "BOOK YOUR SEAT NOW", "BOOK 50% PROFIT", "BOOK HALF PROFIT", "DO NOT EXIT", "NO EXIT NOW", "HOLD"):
    out(f"no exit: {w}", w, None)
none(SMOC, "not an answer: out of which call?", "💐💐 BOOK FULL PROFITS 💐💐")


def sky_out(what="NIFTY • 29 Dec 2026 • 24500 • CALL", side="Buy", day="21-12-2026", at=" at ₹112.6"):
    return (f"F&O Update: Book Profit\n\nBook Profit in {what} at ₹170.05\nYielding a return of 51.02%\n\n{side} Call Issued on {day}{at}\n{END}")


got = read(SKY, sky_out())
WANT = {"kind": "exit", "re": None, "contract": {"underlying": "NIFTY", "strike": 24500.0, "option_type": "CE", "expiry": "2026-12-29"},
        "issued": "2026-12-21", "issued_price": 112.6, "words": "Book Profit at Rs 170.05, call issued at Rs 112.6"}
check("HDFC SKY: Book Profit names the contract, the day and the price of the call", got == WANT, got)
got = read(SKY, sky_out(at=""))
check("... also without the price of the call", got == {**WANT, "issued_price": None, "words": "Book Profit at Rs 170.05"}, got)
got = read(SKY, sky_out(day="18-12-2026"))
check("... a call of an earlier day", got.get("issued") == "2026-12-18", got)
none(SKY, "the end of a SOLD option is no exit of a bought one", sky_out(side="Sell"))
none(SKY, "the end of a future", sky_out("NIFTY • 29 Dec 2026 • FUT"))
refused(SKY, "a Book Profit message in a new wording is shown", "Book Profit in NIFTY 24500 • CALL now", "Book Profit message")

# ── 8. the page ───────────────────────────────────────────────────────────────────────────────────────────────────
section("8. The public page of a channel")


def html_post(pid, text, answer=None, ch=SML, photo=0, edited=False, service=False, fwd=False, wrap=True):
    """One post as t.me writes it."""
    re_ = (f'<a class="tgme_widget_message_reply user-color-default" href="https://t.me/{answer[0]}/{answer[1]}" ">\n'
           f'<div class="tgme_widget_message_author accent_color">\n  <span class="tgme_widget_message_author_name" dir="auto">X</span>\n</div>\n'
           f'<div class="tgme_widget_message_text js-message_reply_text" dir="auto">{answer[2]}</div>\n</a>') if answer else ""
    body = "".join(f'<div class="tgme_widget_message_text js-message_text" dir="auto">{x}</div>' for x in ([text] if isinstance(text, str) else text))
    pics = "".join(f'<a class="tgme_widget_message_photo_wrap" href="https://t.me/{ch}/{pid + i}?single"></a>' for i in range(photo))
    one = (f'<div class="tgme_widget_message text_not_supported_wrap{" service_message" if service else ""} js-widget_message" '
           f'data-post="{ch}/{pid}">\n<div class="tgme_widget_message_bubble">{re_}'
           + ('<div class="tgme_widget_message_forwarded_from accent_color">Forwarded from <a>Y</a></div>' if fwd else "")
           + f'{pics}{body}<div class="tgme_widget_message_footer"><span class="tgme_widget_message_meta">{"edited &nbsp;" if edited else ""}'
           f'<a class="tgme_widget_message_date" href="https://t.me/{ch}/{pid}"><time datetime="2026-12-31T03:{pid % 60:02d}:24+00:00" class="time">'
           '09:23</time></a></span></div></div></div>')
    return f'<div class="tgme_widget_message_wrap js-widget_message_wrap">{one}</div>' if wrap else f"<html><body>{one}<script></script></body></html>"


CALL = "BUY SENSEX&nbsp; 80100 CE. ABOVE 410<br/>TARGET-440/480/520++&#33;"
PAGE = ("<html><body><main>" + html_post(41, "M&amp;M <b>looks</b> <a href=\"https://x.y\">good</a> <i class=\"emoji\"><b>🚀</b></i>", photo=1)
        + html_post(40, CALL) + html_post(42, "SL-400", (SML, 40, CALL)) + html_post(43, "SL-77", ("Other_Channel", 40, "BUY X"))
        + html_post(44, [CALL, CALL], photo=3) + html_post(48, "X pinned «" + CALL + "»", service=True) + html_post(49, CALL, edited=True)
        + html_post(50, CALL, fwd=True) + html_post(51, [], photo=1) + "</main></body></html>")
P = R.parse_page(PAGE)
check("every post once, oldest first", [p["id"] for p in P] == [40, 41, 42, 43, 44, 48, 49, 50, 51], [p["id"] for p in P])
by = {p["id"]: p for p in P}
check("all keys of the interface", all(set(p) == {"id", "t", "text", "photo", "re", "rt", "fwd", "edited", "service"} for p in P))
check("the text: lines, entities, the odd space", by[40]["text"] == "BUY SENSEX  80100 CE. ABOVE 410\nTARGET-440/480/520++!", repr(by[40]["text"]))
check("the text: no tags, & and the emoji stay", by[41]["text"] == "M&M looks good 🚀", repr(by[41]["text"]))
check("the time as the page has it", by[40]["t"] == "2026-12-31T03:40:24+00:00", by[40]["t"])
check("an answer: the id of the call, its text apart from the own text", by[42]["re"] == 40 and by[42]["text"] == "SL-400" and "80100" in by[42]["rt"], by[42])
check("an answer to another channel names no call of this one", by[43]["re"] is None, by[43])
check("an album: one post, its text once", by[44]["text"] == by[40]["text"] and by[44]["photo"] is True, by[44])
check("service, edited, forwarded, photo", [(p["service"], p["edited"], p["fwd"], p["photo"]) for p in P] == [
    (False, False, False, i in (41, 44, 51)) if i not in (48, 49, 50) else (i == 48, i == 49, i == 50, False) for i in by], P)
check("a photo alone has no text", by[51]["text"] == "", by[51])
kinds = [R.read_post(SML, p)["kind"] for p in P]
check("the page read: call, talk, stop, no call named, call, pinned, call, forwarded, photo",
      kinds == ["call", "none", "stop", "none", "call", "none", "call", "refused", "none"], kinds)
one = R.parse_page(html_post(40, CALL, wrap=False))
check("the page of a single post", len(one) == 1 and {**one[0]} == by[40], one)
ERR = '<html><div class="tgme_widget_message text_not_supported_wrap err_message"><div class="tgme_widget_message_error">Post not found</div></div></html>'
check("no such post, an empty page, a page of something else: no posts", R.parse_page(ERR) == R.parse_page("") == R.parse_page("<html>busy</html>") == [])
late = R.read_post(SMOC, {"id": 1, "t": "2026-12-31T20:00:00+00:00", "text": smoc(exp="5TH JULY EXPIRY")})
check("the day of a post is the Indian day (20:00 UTC on 31 Dec is 1 Jan)", late.get("expiry") == {"date": "2027-07-05"}, late)

# ── 9. nothing stops the desk ─────────────────────────────────────────────────────────────────────────────────────
section("9. Odd input never raises, and what comes out always fits together")
for label, p in (("no text", {"id": 1, "t": "2026-12-21T09:20:00"}), ("text None", {"id": 1, "t": "2026-12-21T09:20:00", "text": None}),
                 ("only signs", {"id": 1, "t": "2026-12-21T09:20:00", "text": "//--@@..,,++"}), ("an empty post", {})):
    check(label, R.read_post(SML, p) == {"kind": "none"}, R.read_post(SML, p))
check("a call without a time is refused", R.read_post(SML, {"id": 1, "text": OK})["kind"] == "refused")
check("a channel that is not ours is read by the strict hand reader", R.read_post("Somebody", {"id": 1, "t": "2026-12-21T09:20:00", "text": OK})["kind"] == "call")


def fits(r):
    if r["kind"] != "call":
        return r["kind"] in ("none", "stop", "exit") or r["kind"] == "refused" and bool(r["why"])
    e, t, s = r["entry"], r["targets"], r["stop"]
    return (json.dumps(r) != "" and r["option_type"] in ("CE", "PE") and r["ek"] in ("above", "at") and 1 <= len(e) <= 2 and e == sorted(e)
            and e[0] > 0 and t and t == sorted(set(t)) and t[0] > e[-1] and (s is None or 0 < s < e[0]))


rnd = random.Random(7)
POOL = [(SML, OK), (SML, "HERO AND ZERO\nBUY NIFTY 24500 CE ABOVE 15-20\nTARGET-40/70/100+++\nSL-12"), (SMOC, smoc(sl="🟤KEEP SL 130")), (BULLS, bulls()),
        (BULLS, bulls(more="\n🔹 #DEC_SERIES")), (SKY, sky()), (SKY, sky_out()), (SML, "SL-440"), (SMOC, "BOOK FULL PROFITS")]
bad, kinds = [], {}
for _ in range(20000):
    ch, s = rnd.choice(POOL)
    for _ in range(rnd.randint(1, 4)):
        i, j = sorted((rnd.randrange(len(s) + 1), rnd.randrange(len(s) + 1)))
        what = rnd.randrange(4)
        s = (s[:i] + s[min(j, i + 6):] if what == 0 else s[:i] + rnd.choice("0159 ./-,@+\n₹•%AEPX&") + s[i + 1:] if what == 1
             else s[:j] + s[i:j] + s[j:] if what == 2 else s[:i] + rnd.choice(["ABOVE", "SL", "TARGET", "CE", "PE", "5TH", "JAN", "BUY", "१२", "²"]) + s[i:]) or "x"
    r = read(ch, s, re=rnd.choice((None, None, 7)))
    kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    if not fits(r) or "could not be read" in r.get("why", "") and "day is out of range" in r["why"]:
        bad.append((ch, s, r))
check(f"20,000 posts with random mistakes: {kinds}", not bad and len(kinds) == 5, bad[:2])

print(f"\n{'ALL PASSED' if not FAILURES else f'{len(FAILURES)} FAILED: ' + '; '.join(FAILURES)}")
sys.exit(1 if FAILURES else 0)
