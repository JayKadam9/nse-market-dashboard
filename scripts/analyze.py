"""Build all statistics from data/history + live snapshot; write output/dashboard.html.

Usage: python3 analyze.py            (uses saved data/index_meta.json)
       python3 analyze.py --live     (refreshes today's snapshot from NSE first)
"""
import sys
import json
import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
HIST = ROOT / "data" / "history"
SNAP = ROOT / "data" / "snapshots"
OUT = ROOT / "output"
BENCH = "NIFTY 50"

CAPS = ["NIFTY 50", "NIFTY NEXT 50", "NIFTY 100", "NIFTY MIDCAP 150", "NIFTY MIDCAP 100",
        "NIFTY SMALLCAP 250", "NIFTY SMALLCAP 100", "NIFTY MICROCAP 250", "NIFTY 500",
        "NIFTY TOTAL MARKET"]
SECTOR_EXTRA = ["NIFTY BANK", "NIFTY FINANCIAL SERVICES"]
SECTOR_SKIP = {"NIFTY FINANCIAL SERVICES 25/50", "NIFTY500 HEALTHCARE", "NIFTY REITS & REALTY",
               "NIFTY MIDSMALL HEALTHCARE", "NIFTY MIDSMALL FINANCIAL SERVICES",
               "NIFTY MIDSMALL IT & TELECOM", "NIFTY FINANCIAL SERVICES EX-BANK"}
THEME_SKIP = {"NIFTY100 LIQUID 15", "NIFTY MIDCAP LIQUID 15", "NIFTY100 ESG",
              "NIFTY100 ENHANCED ESG", "NIFTY100 ESG SECTOR LEADERS", "NIFTY SHARIAH 25",
              "NIFTY50 SHARIAH", "NIFTY500 SHARIAH",
              "NIFTY INDIA CORPORATE GROUP INDEX - TATA GROUP 25% CAP",
              "NIFTY INDIA SELECT 5 CORPORATE GROUPS (MAATR)"}
STYLE = ["NIFTY200 MOMENTUM 30", "NIFTY100 QUALITY 30", "NIFTY200 VALUE 30",
         "NIFTY100 LOW VOLATILITY 30", "NIFTY ALPHA 50", "NIFTY50 EQUAL WEIGHT",
         "NIFTY HIGH BETA 50", "NIFTY DIVIDEND OPPORTUNITIES 50", "NIFTY500 EQUAL WEIGHT",
         "NIFTY MIDCAP150 MOMENTUM 50", "NIFTY500 VALUE 50", "NIFTY500 QUALITY 50"]
STRIP = ["NIFTY 50", "NIFTY BANK", "NIFTY FINANCIAL SERVICES", "NIFTY NEXT 50", "NIFTY MIDCAP 150",
         "NIFTY SMALLCAP 250", "NIFTY MICROCAP 250", "NIFTY 500", "INDIA VIX"]
BREADTH = ["NIFTY 50", "NIFTY 500", "NIFTY MIDCAP 150", "NIFTY SMALLCAP 250", "NIFTY MICROCAP 250"]

HORIZONS = [("1W", 7), ("1M", 30), ("3M", 91), ("6M", 182), ("1Y", 365),
            ("2Y", 730), ("3Y", 1095), ("4Y", 1461), ("5Y", 1826)]

ABBR = {"Psu": "PSU", "Fmcg": "FMCG", "It": "IT", "Cpse": "CPSE", "Pse": "PSE", "Mnc": "MNC",
        "Ev": "EV", "Ipo": "IPO", "Sme": "SME", "Fpi": "FPI", "Vix": "VIX", "Mqvlv": "MQVLV"}


def fname(name):
    return HIST / (name.replace(" ", "_").replace("&", "and").replace("/", "-") + ".csv")


def short(name):
    n = name.replace("NIFTY ", "", 1).replace(" INDEX", "")
    if n.startswith("INDIA ") and name.startswith("NIFTY"):
        n = n[6:]
    words = [ABBR.get(w.title(), w.title() if not w[:1].isdigit() else w) for w in n.split()]
    s = " ".join(words).replace("&", "and")
    if s[:1].isdigit():
        s = "Nifty " + s
    return s[:1].upper() + s[1:]


def load_meta(live):
    if live:
        from nse_session import nse_session, get_json
        data = get_json(nse_session(), "https://www.nseindia.com/api/allIndices")["data"]
        (ROOT / "data" / "index_meta.json").write_text(json.dumps(data))
    return json.loads((ROOT / "data" / "index_meta.json").read_text())


def classify(meta):
    groups = {"caps": [], "sectors": [], "themes": [], "style": []}
    for r in meta:
        n = r["index"]
        if n in CAPS:
            groups["caps"].append(n)
        elif n in STYLE:
            groups["style"].append(n)
        elif (r["key"] == "SECTORAL INDICES" and n not in SECTOR_SKIP) or n in SECTOR_EXTRA:
            groups["sectors"].append(n)
        elif r["key"] == "THEMATIC INDICES" and n not in THEME_SKIP:
            groups["themes"].append(n)
    groups["caps"].sort(key=CAPS.index)
    return groups


def load(n):
    f = fname(n)
    if not f.exists():
        return None
    return pd.read_csv(f, parse_dates=["date"]).set_index("date")["close"].sort_index()


def ret_at(s, days, end):
    cut = end - pd.Timedelta(days=days)
    if s.index[0] > cut + pd.Timedelta(days=10):
        return None
    past = s[s.index <= cut]
    return None if past.empty else float(s.iloc[-1] / past.iloc[-1] - 1)


def rsi(s, n=14):
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return float(100 - 100 / (1 + up.iloc[-1] / dn.iloc[-1])) if dn.iloc[-1] else 100.0


def rotation(s, b, weeks_tail=6):
    """Simplified relative rotation vs benchmark on weekly data.
    x > 100: smoothed relative strength above its 13-week average (beating Nifty);
    y > 100: x has risen over the last 3 weeks (the edge is growing)."""
    w = pd.concat([s, b], axis=1, keys=["s", "b"], sort=True).dropna().resample("W-FRI").last().dropna()
    rs = (w["s"] / w["b"]).ewm(span=4).mean()
    ratio = 100 * rs / rs.rolling(13).mean()
    mom = 100 + (ratio - ratio.shift(3))
    df = pd.DataFrame({"x": ratio, "y": mom}).dropna().tail(weeks_tail)
    return [[round(x, 2), round(y, 2)] for x, y in df.values]


def quadrant(x, y):
    if x >= 100:
        return "Leading" if y >= 100 else "Weakening"
    return "Improving" if y >= 100 else "Lagging"


def status(m):
    q = m["quad"]
    rel3m = m["rel"].get("3M")
    new_leader = q == "Leading" and m["weeksInQuad"] <= 2 and rel3m is not None and rel3m < 0.02
    if q == "Improving" or new_leader:
        return ("Emerging", "Relative strength turning up, above 50-day average") if m["above50"] else \
               ("Watch", "Turning up, still below 50-day average")
    if q == "Leading":
        return "Strong", f"Ahead of Nifty for {m['weeksInQuad']}+ weeks"
    if q == "Weakening":
        return "Fading", "Ahead of Nifty, lead shrinking"
    if (m["rankShift"] or 0) > 0 and m["above50"]:
        return "Watch", "Lagging, short-term rank improving"
    return "Weak", "Behind Nifty and slipping"


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def main(live=False):
    meta = load_meta(live)
    mmap = {r["index"]: r for r in meta}
    groups = classify(meta)
    series = {n: s for n in set(sum(groups.values(), []) + STRIP) if (s := load(n)) is not None}
    bench = series[BENCH]
    end = bench.index[-1]
    wk_idx = bench[bench.index > end - pd.Timedelta(days=1830)].resample("W-FRI").last().index
    d_idx = bench[bench.index > end - pd.Timedelta(days=366)].index

    rows = {}
    for gname, names in groups.items():
        for n in names:
            s = series.get(n)
            if s is None or len(s) < 60:
                continue
            m = mmap.get(n, {})
            r = {"name": n, "short": short(n), "group": gname, "last": float(s.iloc[-1]),
                 "d1": (num(m.get("percentChange")) or 0) / 100 if m else None,
                 "pe": num(m.get("pe")), "pb": num(m.get("pb")), "dy": num(m.get("dy")),
                 "hi52": num(m.get("yearHigh")), "lo52": num(m.get("yearLow")),
                 "open": num(m.get("open")), "high": num(m.get("high")), "low": num(m.get("low")),
                 "adv": int(m["advances"]) if m.get("advances") not in (None, "") else None,
                 "dec": int(m["declines"]) if m.get("declines") not in (None, "") else None,
                 "unch": int(m["unchanged"]) if m.get("unchanged") not in (None, "") else None,
                 "since": str(s.index[0].date())}
            if m.get("last"):
                r["last"] = float(m["last"])
            for key, days in HORIZONS:
                v = ret_at(s, days, end)
                yrs = days / 365
                r[key] = None if v is None else (v if yrs <= 1 else (1 + v) ** (1 / yrs) - 1)
            ytd = s[s.index < pd.Timestamp(end.year, 1, 1)]
            r["ytd"] = float(s.iloc[-1] / ytd.iloc[-1] - 1) if not ytd.empty else None
            d50, d200 = s.rolling(50).mean().iloc[-1], s.rolling(200).mean().iloc[-1]
            r["vs50"] = float(s.iloc[-1] / d50 - 1)
            r["vs200"] = None if np.isnan(d200) else float(s.iloc[-1] / d200 - 1)
            r["above50"] = r["vs50"] > 0
            r["above200"] = None if r["vs200"] is None else r["vs200"] > 0
            lr = np.log(s).diff().dropna()
            r["vol1y"] = float(lr.tail(252).std() * np.sqrt(252))
            peak = s.cummax()
            r["dd"] = float(s.iloc[-1] / peak.iloc[-1] - 1)
            r["maxdd"] = float((s / peak - 1).min())
            r["rsi"] = rsi(s)
            r["ret_vol"] = None if r["1Y"] is None else r["1Y"] / r["vol1y"]
            tail = rotation(s, bench)
            r["tail"] = tail
            r["quad"] = quadrant(*tail[-1]) if tail else None
            wk = 0
            for x, y in reversed(tail):
                if quadrant(x, y) != r["quad"]:
                    break
                wk += 1
            r["weeksInQuad"] = wk
            cy = {}
            for yr in range(end.year - 4, end.year + 1):
                a = s[s.index < pd.Timestamp(yr, 1, 1)]
                z = s[s.index <= pd.Timestamp(yr, 12, 31)]
                if not a.empty:
                    cy[str(yr)] = float(z.iloc[-1] / a.iloc[-1] - 1)
            r["cy"] = cy
            r["w"] = [None if np.isnan(v) else round(float(v), 2)
                      for v in s.reindex(s.index.union(wk_idx)).ffill().reindex(wk_idx).values]
            r["d"] = [None if np.isnan(v) else round(float(v), 2)
                      for v in s.reindex(s.index.union(d_idx)).ffill().reindex(d_idx).values]
            rows[n] = r

    nb = rows[BENCH]
    for r in rows.values():
        r["rel"] = {k: (None if r.get(k) is None or nb.get(k) is None else r[k] - nb[k])
                    for k in ["d1", "ytd"] + [h for h, _ in HORIZONS]}
    for g in groups:
        grp = [r for r in rows.values() if r["group"] == g]
        r1 = sorted([r for r in grp if r["1M"] is not None], key=lambda r: -r["1M"])
        r6 = sorted([r for r in grp if r["6M"] is not None], key=lambda r: -r["6M"])
        p1 = {r["name"]: i for i, r in enumerate(r1)}
        p6 = {r["name"]: i for i, r in enumerate(r6)}
        for r in grp:
            r["rankShift"] = (p6[r["name"]] - p1[r["name"]]) if r["name"] in p1 and r["name"] in p6 else None
            if r["quad"]:
                r["status"], r["why"] = status(r)

    # ---- market-level series ----
    regime = {}
    secs = [series[n] for n in groups["sectors"] if n in series]
    px = pd.concat(secs, axis=1, sort=True).ffill()
    def share_above(n):
        ma = px.rolling(n).mean()
        a = (px > ma).astype(float).where(ma.notna())
        return (a.sum(axis=1) / a.count(axis=1).replace(0, np.nan)).dropna()

    pct200, pct50 = share_above(200), share_above(50)
    d2 = pct200.index[pct200.index > end - pd.Timedelta(days=730)]
    regime["breadth"] = {"dates": [d.strftime("%Y-%m-%d") for d in d2],
                         "p200": [round(float(v) * 100, 1) for v in pct200.reindex(d2)],
                         "p50": [round(float(v) * 100, 1) for v in pct50.reindex(d2)]}

    def ratio(a, b):
        x = (series[a] / series[b]).dropna()
        x = x.reindex(x.index.union(wk_idx)).ffill().reindex(wk_idx)
        return [round(float(v / x.iloc[0] * 100), 2) for v in x.values]

    regime["size"] = {f"{short(n)} vs Nifty 50": ratio(n, BENCH)
                      for n in ("NIFTY SMALLCAP 250", "NIFTY MIDCAP 150") if n in series}
    vix = series.get("INDIA VIX")
    if vix is not None:
        v1 = vix.reindex(vix.index.union(d_idx)).ffill().reindex(d_idx)
        regime["vix"] = [round(float(v), 2) for v in v1.values]
        regime["vixPct1y"] = float((vix.tail(252) < vix.iloc[-1]).mean())
        regime["vixPct5y"] = float((vix < vix.iloc[-1]).mean())
        regime["vixAvg1y"] = float(vix.tail(252).mean())
    nd = bench.reindex(d_idx)
    regime["nifty"] = {"close": [round(float(v), 2) for v in nd.values],
                       "dma50": [round(float(v), 2) for v in bench.rolling(50).mean().reindex(d_idx).values],
                       "dma200": [round(float(v), 2) for v in bench.rolling(200).mean().reindex(d_idx).values]}

    def lv(n, k="last"):
        return num(mmap.get(n, {}).get(k))

    strip = [{"name": short(n), "last": lv(n), "chg": lv(n, "variation"), "pct": lv(n, "percentChange"),
              "invert": n == "INDIA VIX"} for n in STRIP if n in mmap]
    breadth = [{"name": short(n), "adv": int(mmap[n]["advances"]), "dec": int(mmap[n]["declines"]),
                "unch": int(mmap[n].get("unchanged") or 0)} for n in BREADTH
               if n in mmap and mmap[n].get("advances") not in (None, "")]
    sec_rows = [r for r in rows.values() if r["group"] == "sectors" and r["d1"] is not None]
    thm_rows = [r for r in rows.values() if r["group"] == "themes" and r["d1"] is not None]
    n500 = mmap.get("NIFTY 500", {})
    a, d = int(n500.get("advances") or 0), int(n500.get("declines") or 0)
    nchg = lv(BENCH, "percentChange") or 0
    small = lv("NIFTY SMALLCAP 250", "percentChange") or 0
    vixchg = lv("INDIA VIX", "percentChange") or 0
    # mood score 0-100 from four equally weighted parts
    parts = {"Index move": np.clip(50 + nchg * 25, 0, 100),
             "Breadth": 100 * a / max(a + d, 1),
             "Small vs large": np.clip(50 + (small - nchg) * 25, 0, 100),
             "Fear (VIX)": np.clip(50 - vixchg * 5, 0, 100)}
    mood = float(np.mean(list(parts.values())))
    tone = "Risk-on" if mood >= 60 else "Risk-off" if mood <= 40 else "Mixed"
    ss = sorted(sec_rows, key=lambda r: -r["d1"])
    summary = {
        "mood": round(mood), "tone": tone, "parts": {k: round(float(v)) for k, v in parts.items()},
        "secUp": sum(r["d1"] > 0 for r in sec_rows), "secN": len(sec_rows),
        "thmUp": sum(r["d1"] > 0 for r in thm_rows), "thmN": len(thm_rows),
        "best": [ss[0]["short"], ss[0]["d1"]] if ss else None,
        "worst": [ss[-1]["short"], ss[-1]["d1"]] if ss else None,
        "niftyPE": lv(BENCH, "pe"), "niftyPB": lv(BENCH, "pb"), "niftyDY": lv(BENCH, "dy"),
        "pct200": regime["breadth"]["p200"][-1], "pct50": regime["breadth"]["p50"][-1],
    }

    out = {"asOf": end.strftime("%a %d %b %Y"), "generated": dt.datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%d %b %Y, %H:%M IST"),
           "summary": summary, "strip": strip, "breadth": breadth, "regime": regime,
           "wDates": [d.strftime("%Y-%m-%d") for d in wk_idx], "dDates": [d.strftime("%Y-%m-%d") for d in d_idx],
           "rows": list(rows.values())}

    SNAP.mkdir(parents=True, exist_ok=True)
    (SNAP / f"{end.date()}.json").write_text(json.dumps(meta))
    OUT.mkdir(exist_ok=True)
    tpl = (Path(__file__).parent / "template.html").read_text()
    html = tpl.replace("/*DATA*/null", json.dumps(out, default=float).replace("NaN", "null"))
    (OUT / "dashboard.html").write_text(html)
    (OUT / "index.html").write_text(html)  # served by GitHub Pages
    print(f"wrote {OUT/'dashboard.html'}  ({len(rows)} indices, history to {end.date()}, "
          f"{len(html)//1024} KB)")


if __name__ == "__main__":
    main(live="--live" in sys.argv)
