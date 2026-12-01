"""Compact video candidates per channel for picking (titles only; nothing here reads a video). For each listed channel:
first the uploads whose titles match what the owner pointed at (LOOK below: the owner's list named a video for most
channels and a theme for the rest), covered or not, so the named video can be found even when an earlier study read it;
then the most viewed index-option method titles that no earlier study covered (uploaded videos of 3 to 75 minutes,
streams counted, listed only when they match the owner's pointer).
    python -I iv_candidates.py [S1|S2|S3|S4|key,key] [n=10] > logs/candidates_S1.txt
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[2] / "youtube-video-explainer-reviewed"
INDEX = re.compile(r"nifty|sensex|bank ?nifty|finnifty|\bindex\b|option|\bce\b|\bpe\b|\bcall\b|\bput\b|premium|expiry|strike|"
                   r"ऑप्शन|निफ्टी|ஆப்ஷன்|ఆప్షన్", re.I)
METHOD = re.compile(r"strateg|setup|system|entry|entries|scalp|intraday|breakout|reversal|pattern|rules?\b|how (i|to) trade|"
                    r"method|technique|indicator|vwap|\bema\b|\bsma\b|moving average|rsi|macd|adx|supertrend|bollinger|fibonacci|"
                    r"support|resistance|candle|back ?test|\borb\b|opening range|9[:.]?[12]\d|buying|price action|trend|pivot|cpr|"
                    r"open interest|\boi\b|demand|supply|gap|algo|stop ?loss|target|sl\b", re.I)
NOISE = re.compile(r"prediction|tomorrow|kal (ka|ke)|outlook|news|update|week ahead|analysis for|market (update|analysis)|"
                   r"budget|results|q[1-4]|ipo|mutual fund|sip\b|motivation|vlog|reaction", re.I)
LOOK = {   # the owner's pointer, as a title pattern
    "powerofstocks": r"option buy|course|class",
    "dhan": r"multi ?-?time ?frame|\bmtf\b|time ?frame",
    "upsurgeclub": r"dd ?nifty|indicator",
    "definedge": r"turtle",
    "thesimpletrade": r"option buy|automat|algo",
    "pivotcall": r"option buy",
    "bharatjhunjhunwala": r"option buy|entry|timing|when to",
    "tradingcafeindia": r"nifty|sensex",
    "stockburner": r"index|nifty|intraday",
    "tradingwithsidhant": r"option buy|setup",
    "aatradingblog": r"nifty|buy",
    "samco": r"option buy|index option",
    "tradingwithgroww": r"jaynesh|kasliwal|breakout",
    "inthemoney": r"opening range|\borb\b|breakout",
    "tradingdirection": r"9[:.]?20|setup",
    "pushkarrajthakur": r"ghanshyam|bank ?nifty",
    "boomingbulls": r"option buy|money management",
    "artofoptionlearning": r"price action|index|nifty",
    "siddharthbhanushali": r"option",
    "tradingchanakya": r"\badx\b|\bdms\b|\bdmi\b|directional",
    "muktadhamankar": r"\boi\b|open interest|moving average|nifty",
    "moneytalkspayal": r"\bema\b|crossover|cross over",
    "vijaythakkar": r"33 ?ema|\bema\b|option",
    "sankalpchaturvedi": r"multi ?-?time ?frame|time ?frame|option",
    "face2face": r"asit|baran|option buy",
    "deepakwadhwa": r"option buy|nifty",
    "way2laabh": r"framework|system|strategy|option",
    "vikasagrawal": r"greek|strike|delta|gamma|option buy",
    "adigitalblogger": r"option buy|buyer|interview",
    "voiceoftraders": r"indicator|setup|option",
    "tradersparadise": r"option buy|option",
    "intradayhunter": r"nifty|bank ?nifty|option",
    "tradingtechstreet": r"option buy|scalp|live",
    "vpfinancials": r"index|option|nifty",
    "learnwithmishan": r"scalp|option buy|nifty",
    "thetraderkaushik": r"sensex|index|nifty",
    "caabhayvarn": r"live|index|option",
    "tradingwithtarun": r"5 ?ema|\bema\b",
    "optiontradingonly": r"option",
    "apnatrader": r"bank ?nifty|option buy",
    "nkstocktalk": r"expiry",
    "trademasteredutech": r"price action|option",
    "optionables": r"theta|buying rule|option buy",
    "thetagainers": r"nifty|buy",
    "theoptionschool": r"option buy|adjust",
    "stockpro": r"option buy|selling|seller|buyer",
    "fortunetalks": r"strike|option buy",
    "malkansview": r"option buy|option sell|risk",
    "nitinbhatia": r"option buy|option chain",
    "neerajjoshi": r"option buy|option",
    "madrastrader": r"nifty|option|breakdown",
    "tradeachievers": r"option buy|option",
    "chennaitradingacademy": r"option|nifty|index",
    "daytradertelugu": r"option",
    "telugutradershyam": r"nifty|bank ?nifty|option buy|setup",
    "insidetradertelugu": r"bank ?nifty|trap|entry",
    "marketfeedmalayalam": r"option buy|option",
    "marketfeedtelugu": r"option buy|option",
    "mtj": r"nifty|option",
    "growwkannada": r"expiry|nifty|option",
    "dhantamil": r"sensex|pivot|3 ?min",
    "mahamarketinsight": r"option buy|class|entry|exit",
    "arunishoptionbuyer": r"demand|zone|entry",
    "shariquesamsudheen": r"option buy|buyer|nifty|bank ?nifty",
    "zebutelugu": r"strike|option",
    "iamsrimantha": r"option|nifty|index",
    "upsurgetamil": r"scalp|indicator|option",
    "optionpremium": r"option|nifty|index|premium",
    "optiontrickytrade": r"option chain|premium|option",
    "tamilstock": r"nifty|sensex|bank ?nifty|option",
    "tradingtamilazar": r"nifty|sensex|option",
    "niftytamiltrader": r"price action|nifty|setup|option",
    "optionsscalping": r"scalp|\boi\b|open interest",
    "stockmarketvidyalay": r"bank ?nifty|option buy",
    "algotradingmarathi": r"option buy|nifty|strategy|algo",
    "bullofbengal": r"option buy|intraday|option",
    "paisatobanega": r"option buy|option",
    "vipulbhojani": r"\bce\b|\bpe\b|call|put|option",
    "wavetraderkannada": r"option|nifty|index",
    "studyniftymalayalam": r"option|hedg|nifty",
    "marketsecrets": r"option|strateg|automat|algo",
    "quantman": r"basket|option buy|intraday",
    "tradetron": r"9[:.]?20|option buy",
    "algotest": r"vwap",
    "stockmock": r"wait|w ?& ?t|premium",
    "cashparency": r"streak|bank ?nifty",
    "kevalkhimsariya": r"option buy|buying|backtest",
    "quantsapp": r"buy(ing|er)? (vs|versus|or)|selling|option buy",
    "niftytrader": r"option chain|option",
    "fyers": r"quantman|option buy",
    "upstox": r"indicator|option buy|nifty",
    "angelone": r"momentum|option buy",
    "tradingwithangelone": r"price action|option buy|trading with angel",
    "sensibull": r"greek|index|option buy",
    "sensibullhindi": r"option|greek",
    "zerodhavarsity": r"put",
    "rachanaranade": r"option chain|option",
    "zebu": r"option buy|risk|framework",
    "learntradingwithkb": r"option chain|pcr|greek|option buy",
    "srilakshmitrading": r"sensex|option",
}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    arg = sys.argv[1] if len(sys.argv) > 1 else "S1"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    reg = json.loads((HERE / "registry" / "channels.json").read_text(encoding="utf-8"))
    cov = json.loads((HERE / "registry" / "covered.json").read_text(encoding="utf-8"))["videos"]
    rows = sorted(reg.values(), key=lambda r: r["pos"])
    rows = [r for r in rows if r.get("section") == arg] if arg.startswith("S") else [r for r in rows if r["key"] in set(arg.split(","))]
    for r in rows:
        f = LAB / "data" / "channels" / f"{r.get('pick')}.json"
        if not r.get("pick") or not f.exists():
            print(f"\n## {r['pos']} {r['key']}: {'no channel found' if not r.get('pick') else 'no catalogue'}")
            continue
        c = json.loads(f.read_text(encoding="utf-8"))
        es = c.get("entries", [])
        look = re.compile(LOOK.get(r["key"], r"$^"), re.I)

        def line(tag, e):
            mark = f" [covered: {','.join(cov[e['id']]['studies'])}]" if e["id"] in cov else ""
            return (f"  {tag} {e['id']} {str(e.get('published') or '')[:7]} {round((e.get('duration') or 0) / 60):>3}m "
                    f"{e.get('views') or 0:>8} {(e.get('kind') or 'video')[:6]:6} {(e.get('title') or '')[:96]}{mark}")
        streams = sum(1 for e in es if e.get("kind") == "stream")
        named = [e for e in es if look.search(e.get("title") or "") and INDEX.search(e.get("title") or "")
                 and (e.get("duration") or 0) >= 3 * 60 and not NOISE.search(e.get("title") or "")]
        vids = [e for e in es if e.get("kind") != "stream" and 3 * 60 <= (e.get("duration") or 0) <= 75 * 60]
        fresh = [e for e in vids if e["id"] not in cov and INDEX.search(e.get("title") or "") and METHOD.search(e.get("title") or "")
                 and not NOISE.search(e.get("title") or "")]
        ncov = sum(1 for e in es if e["id"] in cov)
        print(f"\n## {r['pos']} {r['key']} ({(c.get('channel') or {}).get('title')}) - owner: {r.get('focus')}\n"
              f"   {len(es)} uploads ({streams} streams), {ncov} covered; {len(named)} match the pointer, {len(fresh)} fresh method titles")
        shown = set()
        for e in sorted(named, key=lambda e: -(e.get("views") or 0))[:n]:
            print(line("P", e))
            shown.add(e["id"])
        for e in [e for e in sorted(fresh, key=lambda e: -(e.get("views") or 0)) if e["id"] not in shown][:max(3, n // 2)]:
            print(line("o", e))


if __name__ == "__main__":
    main()
