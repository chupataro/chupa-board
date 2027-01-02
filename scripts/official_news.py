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
    ("bls_cpi", "https://www.bls.gov/feed/cpi.rss", "米労働統計局"),
    ("bls_jobs", "https://www.bls.gov/feed/empsit.rss", "米労働統計局"),
    ("bls_ppi", "https://www.bls.gov/feed/ppi.rss", "米労働統計局"),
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

def main():
    now = dt.datetime.now(dt.timezone.utc)
    out, errors = [], []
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
    res = {"updated_at": now.isoformat(timespec="seconds"), "items": uniq[:20], "failed": errors}
    json.dump(res, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(len(uniq), "items; failed:", errors)

main()
