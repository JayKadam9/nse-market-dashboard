"""Shared HTTP session for NSE: loads the homepage first to get cookies."""
import time
import requests

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


def nse_session():
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com/",
    })
    s.get("https://www.nseindia.com/", timeout=15)
    time.sleep(1)
    return s


def get_json(s, url, tries=3):
    for i in range(tries):
        r = s.get(url, timeout=20)
        if r.status_code == 200:
            return r.json()
        time.sleep(2 * (i + 1))
    r.raise_for_status()
