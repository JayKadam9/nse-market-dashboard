"""Download / update daily close history for NSE indices into data/history/*.csv.

First run backfills YEARS of history; later runs fetch only missing days.
Usage: python3 fetch_history.py [years]
"""
import sys
import time
import datetime as dt
from pathlib import Path
from urllib.parse import quote

import pandas as pd
from nse_session import nse_session, get_json

ROOT = Path(__file__).resolve().parent.parent
HIST = ROOT / "data" / "history"
HIST.mkdir(parents=True, exist_ok=True)
GROUPS = {"BROAD MARKET INDICES", "SECTORAL INDICES", "THEMATIC INDICES",
          "INDICES ELIGIBLE IN DERIVATIVES"}
# style-factor (strategy) indices worth tracking
STYLE = {"NIFTY200 MOMENTUM 30", "NIFTY100 QUALITY 30", "NIFTY200 VALUE 30",
         "NIFTY100 LOW VOLATILITY 30", "NIFTY ALPHA 50", "NIFTY50 EQUAL WEIGHT",
         "NIFTY HIGH BETA 50", "NIFTY DIVIDEND OPPORTUNITIES 50", "NIFTY500 EQUAL WEIGHT",
         "NIFTY MIDCAP150 MOMENTUM 50", "NIFTY500 VALUE 50", "NIFTY500 QUALITY 50"}


def fname(name):
    return HIST / (name.replace(" ", "_").replace("&", "and").replace("/", "-") + ".csv")


def fetch_range(s, name, start, end):
    url = ("https://www.nseindia.com/api/historicalOR/indicesHistory?indexType="
           f"{quote(name)}&from={start:%d-%m-%Y}&to={end:%d-%m-%Y}")
    rows = get_json(s, url).get("data", [])
    return [(dt.datetime.strptime(r["EOD_TIMESTAMP"], "%d-%b-%Y").date(),
             r["EOD_CLOSE_INDEX_VAL"]) for r in rows if r.get("EOD_CLOSE_INDEX_VAL")]


def main(years=5):
    s = nse_session()
    live = get_json(s, "https://www.nseindia.com/api/allIndices")["data"]
    names = sorted({r["index"] for r in live if r["key"] in GROUPS or r["index"] in STYLE})
    pd.DataFrame(live).to_json(ROOT / "data" / "index_meta.json", orient="records")
    today = dt.date.today()
    print(f"{len(names)} indices")
    for i, name in enumerate(names, 1):
        f = fname(name)
        old = pd.read_csv(f, parse_dates=["date"]) if f.exists() else None
        start = (old["date"].max().date() + dt.timedelta(days=1)) if old is not None \
            else today - dt.timedelta(days=365 * years + 10)
        rows = []
        try:
            while start <= today:
                # API returns at most ~70 rows per call, so use 90-day chunks
                end = min(start + dt.timedelta(days=89), today)
                rows += fetch_range(s, name, start, end)
                start = end + dt.timedelta(days=1)
                time.sleep(0.4)
        except Exception as e:  # keep going; report at end
            print(f"  ! {name}: {e}")
        new = pd.DataFrame(rows, columns=["date", "close"])
        new["date"] = pd.to_datetime(new["date"])
        df = pd.concat([old, new]) if old is not None else new
        if len(df):
            df.drop_duplicates("date").sort_values("date").to_csv(f, index=False)
        print(f"[{i}/{len(names)}] {name}: +{len(new)} rows, total {len(df)}", flush=True)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 5)
