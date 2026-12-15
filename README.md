# NSE market dashboard

A daily summary of the Indian equity market, built only from NSE index data:
what happened today, and how sectors, themes, market-cap segments and style factors
are trending from 1 week to 5 years.

**Dashboard URL:** https://jaykadam9.github.io/nse-market-dashboard/

## Daily use

1. Open the URL any time after **4:30 pm IST** on a trading day.
2. Check the date in the top-right corner ("Close of …"). If it shows the previous trading day,
   today's update hasn't run yet. Click **Run now ↗** → **Run workflow**, wait about 3 minutes, and reload.

Updates run automatically Monday to Friday at 4:20 pm IST, with a retry at 6:00 pm IST.
On NSE holidays nothing changes, and the page keeps the last trading day.

## Reading the dashboard

| Section | What it tells you |
|---|---|
| Ticker strip | Key index levels and today's move |
| Market mood | 0–100 score: index move, breadth, small vs large caps, VIX change |
| Market breadth | Rising vs falling stocks in each broad index |
| Volatility and valuation | India VIX vs its history; Nifty 50 P/E, P/B, dividend yield |
| Sector monitor | Every sector: today, breadth, 52-week range, trend health, valuation, returns, status |
| Relative performance | Rebased chart, 1M to 5Y; click names in the ranking to add or remove lines |
| Rotation map and trend status | Which trends are starting, running, fading or weak vs Nifty 50 |
| Returns and risk | 1D to 5Y returns (annualised beyond 1Y), volatility, drawdowns |
| Sector participation, size cycle, VIX | Market-wide regime: how broad the rally is, small vs large caps, fear |
| Leadership by calendar year | How sector leadership rotates year to year |

### Trend status

| Status | Meaning |
|---|---|
| Emerging | Relative strength turning up and price above its 50-day average |
| Strong | Beating Nifty 50 and the lead is still growing |
| Fading | Still ahead of Nifty 50, but the lead is shrinking |
| Weak | Behind Nifty 50 and still losing ground |
| Watch | Turning up, not confirmed yet |

## How it works

```
GitHub Actions (4:20 pm IST)  →  scripts/fetch_history.py  →  data/history/*.csv  (committed daily)
                              →  scripts/analyze.py        →  output/index.html  →  GitHub Pages URL
```

| Path | What |
|---|---|
| `scripts/fetch_history.py` | Downloads daily closes from NSE. First run backfills 5 years; later runs add only new days. |
| `scripts/analyze.py` | Computes all statistics and writes the dashboard. |
| `scripts/template.html` | Dashboard layout and charts. |
| `data/history/` | One CSV per index (date, close). Grows every day. |
| `data/snapshots/` | Full NSE snapshot for each day (breadth, P/E, 52-week range). |
| `.github/workflows/daily.yml` | The daily schedule. |

### Run on your Mac

```bash
pip install -r requirements.txt
cd scripts && python3 fetch_history.py && python3 analyze.py && open ../output/index.html
```

### Mac fallback (only if GitHub can't reach NSE)

NSE sometimes blocks cloud servers. If the GitHub workflow fails at "Fetch latest NSE data",
let your Mac fetch the data instead. It pushes to GitHub, which then publishes the same URL:

```bash
sed "s#REPO_PATH#$PWD#g" scripts/local.nse-market-dashboard.plist > ~/Library/LaunchAgents/local.nse-market-dashboard.plist
launchctl load ~/Library/LaunchAgents/local.nse-market-dashboard.plist
```

Your Mac must be awake at 4:25 pm. Logs go to `data/local_run.log`.

## Notes

- Source: NSE India public endpoints. The history endpoint returns at most about 70 rows per request,
  so the fetcher asks for 90-day chunks.
- Rotation map: a simplified relative-rotation model (smoothed weekly ratio to Nifty 50 vs its 13-week average,
  and the 3-week change of that).
- For information only. Not investment advice.
