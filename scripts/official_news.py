# Official US releases (Fed / BLS / BEA) -> official.json for the headline section.
# usage: python3 official_news.py <out.json>   (OFFICIAL_FAKE_DIR=<dir> reads <name>.xml files for tests)
import json, os, re, sys, urllib.request, datetime as dt
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36 gold-cockpit (+https://chupataro.github.io/chupa-board/)"
KEEP_HOURS = 48
MON = {"January": 1, "February": 2, "March": 3, "April": 4, "May": 5, "June": 6, "July": 7,
       "August": 8, "September": 9, "October": 10, "November": 11, "December": 12}

FEEDS = [
    ("fed_press", "https://www.federalreserve.gov/feeds/press_monetary.xml", "FRB"),
    ("fed_speech", "https://www.federalreserve.gov/feeds/speeches_and_testimony.xml", "FRB"),
    ("bea", "https://apps.bea.gov/rss/rss.xml", "米商務省経済分析局"),
]

def month_ja(t):
    m = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December)", t)
    return ("%d月分" % MON[m.group(1)]) if m else ""

def classify(key, title):
    """Return (label, Japanese memo) for releases that matter for gold, or None to skip."""
    t = title.strip()
    tl = t.lower()
    if key == "fed_press":
        if "fomc statement" in tl or "issues fomc statement" in tl:
            return "Fed", "FRBが金利の決定を発表しました（FOMC声明文）。"
        if "minutes of the federal open market committee" in tl:
            return "Fed", "FOMCの議事要旨が公表されました。前回の会合での議論の中身がわかります。"
        if "projections" in tl:
            return "Fed", "FRBが今後の金利・景気の見通しを公表しました。"
        if "discount rate" in tl:
            return "Fed", "FRBが公定歩合に関する発表をしました。"
        return None
    if key == "fed_speech":
        if "chair" in tl and "vice" not in tl:
            kind = "議会証言" if "testimony" in tl else "講演"
            return "Fed", "FRB議長の%sが公開されました。金利についての発言に注目です。" % kind
        return None
    if key == "bls_cpi" and "consumer price index" in tl:
        return "公式", "米国の消費者物価指数（CPI）%sが発表されました。" % month_ja(t)
    if key == "bls_jobs" and "employment situation" in tl:
        return "公式", "米国の雇用統計%sが発表されました。" % month_ja(t)
    if key == "bls_ppi" and "producer price index" in tl:
        return "公式", "米国の生産者物価指数（PPI）%sが発表されました。" % month_ja(t)
    if key == "bea":
        if "gross domestic product" in tl or re.search(r"\bgdp\b", tl):
            return "公式", "米国のGDP（国内総生産）が発表されました。"
        if "personal income and outlays" in tl:
            return "公式", "米国の個人所得・支出（PCE物価指数を含む）が発表されました。"
        return None
    return None

def fetch(key, url):
    fake = os.environ.get("OFFICIAL_FAKE_DIR")
    if fake:
        return open(os.path.join(fake, key + ".xml"), "rb").read()
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"})
    return urllib.request.urlopen(req, timeout=40).read()

def items(xml):
    root = ET.fromstring(xml)
    for it in root.iter():
        if it.tag.split("}")[-1] != "item":
            continue
        f = {c.tag.split("}")[-1]: (c.text or "").strip() for c in it}
        yield f.get("title", ""), f.get("link", ""), f.get("pubDate") or f.get("date", "")

# BLS blocks RSS from cloud runners, so watch its public API (v1, no key) for a new month instead.
BLS = [("cpi", "CUSR0000SA0", "https://www.bls.gov/news.release/cpi.nr0.htm", "米国の消費者物価指数（CPI）%sが発表されました。"),
       ("jobs", "CES0000000001", "https://www.bls.gov/news.release/empsit.nr0.htm", "米国の雇用統計%sが発表されました。"),
       ("ppi", "WPSFD4", "https://www.bls.gov/news.release/ppi.nr0.htm", "米国の生産者物価指数（PPI）%sが発表されました。")]
PREV_URL = "https://raw.githubusercontent.com/chupataro/chupa-board/news/official.json"

def bls_window(now):
    # releases are at 8:30 US Eastern = 12:30 or 13:30 UTC on weekdays; ask only 12:20-15:00 UTC
    return now.weekday() < 5 and (12 * 60 + 20) <= now.hour * 60 + now.minute <= 15 * 60

def bls_check(now, prev):
    state = dict(prev.get("bls_state") or {})
    items = [x for x in prev.get("items", []) if x.get("src") == "bls"]
    if not (bls_window(now) or os.environ.get("BLS_FORCE")):
        return state, items, []
    body = json.dumps({"seriesid": [b[1] for b in BLS]}).encode()
    req = urllib.request.Request("https://api.bls.gov/publicAPI/v1/timeseries/data/", data=body,
                                 headers={"User-Agent": UA, "Content-Type": "application/json"})
    j = json.loads(urllib.request.urlopen(req, timeout=40).read())
    got = {s["seriesID"]: s["data"] for s in j["Results"]["series"]}
    for key, sid, url, memo in BLS:
        rows = [d for d in got.get(sid, []) if d["period"].startswith("M") and d["period"] != "M13" and d["value"] not in ("-", "")]
        if not rows:
            continue
        latest = max("%s-%s" % (d["year"], d["period"][1:]) for d in rows)
        if state.get(key) and state[key] != latest:
            items.append({"id": url + "#" + latest, "url": url, "time": now.isoformat(timespec="seconds"),
                          "label": "公式", "name": "米労働統計局", "ja": memo % ("%d月分" % int(latest[5:])), "src": "bls"})
        state[key] = latest
    return state, items, []

def main():
    now = dt.datetime.now(dt.timezone.utc)
    out, errors = [], []
    prev = {}
    if not os.environ.get("OFFICIAL_FAKE_DIR"):
        try:
            prev = json.loads(urllib.request.urlopen(urllib.request.Request(PREV_URL + "?t=%d" % now.timestamp(), headers={"User-Agent": UA}), timeout=30).read())
        except Exception as e:
            print("no previous file:", e)
    try:
        bstate, bitems, _ = bls_check(now, prev)
        for x in bitems:
            if (now - dt.datetime.fromisoformat(x["time"])).total_seconds() <= KEEP_HOURS * 3600:
                out.append(x)
    except Exception as e:
        bstate = prev.get("bls_state") or {}
        out += [x for x in prev.get("items", []) if x.get("src") == "bls"]
        errors.append("bls"); print("bls failed:", e)
    for key, url, name in FEEDS:
        try:
            xml = fetch(key, url)
        except Exception as e:
            errors.append(key); print("feed failed:", key, e); continue
        for title, link, pd in items(xml):
            c = classify(key, title)
            if not c or not link.startswith("https://"):
                continue
            try:
                t = parsedate_to_datetime(pd) if not re.match(r"\d{4}-", pd) else dt.datetime.fromisoformat(pd.replace("Z", "+00:00"))
            except Exception:
                continue
            if t.tzinfo is None:
                t = t.replace(tzinfo=dt.timezone.utc)
            if (now - t).total_seconds() > KEEP_HOURS * 3600 or t > now + dt.timedelta(hours=1):
                continue
            out.append({"id": link, "url": link, "time": t.astimezone(dt.timezone.utc).isoformat(timespec="seconds"),
                        "label": c[0], "name": name, "ja": c[1], "title_en": title})
    seen, uniq = set(), []
    for x in sorted(out, key=lambda x: x["time"], reverse=True):
        if x["url"] in seen:
            continue
        seen.add(x["url"]); uniq.append(x)
    res = {"updated_at": now.isoformat(timespec="seconds"), "items": uniq[:20], "failed": errors, "bls_state": bstate}
    json.dump(res, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(len(uniq), "items; failed:", errors)

main()
