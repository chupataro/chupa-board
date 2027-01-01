# Yearly outlook signals -> outlook.json
# usage: python3 outlook.py <flows.json> <out.json>
import json, sys, os, urllib.request, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
JST = dt.timezone(dt.timedelta(hours=9))

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

def get(url, timeout=45, tries=2):
    last = None
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8-sig")
        except Exception as e:
            last = e
    raise last

def treasury_10y():
    """US Treasury daily par yield curve, 10 Yr column. Returns [(date, value)] oldest first."""
    y = dt.date.today().year
    rows = []
    for yr in (y - 1, y):
        try:
            txt = get("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
                      "daily-treasury-rates.csv/%d/all?type=daily_treasury_yield_curve&field_tdr_date_value=%d&page&_format=csv" % (yr, yr))
        except Exception as e:
            print("treasury", yr, e); continue
        lines = txt.strip().splitlines()
        head = [h.strip('"') for h in lines[0].split(",")]
        i = head.index("10 Yr")
        for line in lines[1:]:
            p = [c.strip('"') for c in line.split(",")]
            try:
                m, d, yy = p[0].split("/")
                rows.append(("%s-%s-%s" % (yy, m, d), float(p[i])))
            except (ValueError, IndexError):
                pass
    if not rows:
        raise RuntimeError("no treasury data")
    return sorted(rows)

def bls_core_cpi():
    """BLS public API v1 (no key): core CPI, seasonally adjusted. Returns [(YYYY-MM-01, value)] oldest first."""
    j = json.loads(get("https://api.bls.gov/publicAPI/v1/timeseries/data/CUSR0000SA0L1E"))
    rows = []
    for d in j["Results"]["series"][0]["data"]:
        if d["period"].startswith("M") and d["period"] != "M13":
            rows.append(("%s-%s-01" % (d["year"], d["period"][1:]), float(d["value"])))
    if len(rows) < 4:
        raise RuntimeError("no bls data")
    return sorted(rows)

def first_ok(*fns):
    last = None
    for fn in fns:
        try:
            return fn()
        except Exception as e:
            print("source failed:", getattr(fn, "__name__", fn), e); last = e
    raise last

def fred(sid):
    """Return [(date, value)] from FRED's public CSV. OUTLOOK_FAKE_DIR lets tests use local files."""
    fake = os.environ.get("OUTLOOK_FAKE_DIR")
    if fake:
        txt = open(os.path.join(fake, sid + ".csv"), encoding="utf-8").read()
    else:
        url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + sid
        txt = get(url, 45)
    out = []
    for line in txt.strip().splitlines()[1:]:
        p = line.split(",")
        if len(p) < 2 or p[1] in (".", ""):
            continue
        try:
            out.append((p[0], float(p[1])))
        except ValueError:
            pass
    return out

def safe(fn):
    try:
        return fn()
    except Exception as e:
        print("signal failed:", fn.__name__, e)
        return {"on": None, "value": "取得できませんでした", "date": ""}

def s_cpi():
    s = first_ok(bls_core_cpi, lambda: fred("CPILFESL"))
    mom = [(s[i][0], (s[i][1] / s[i - 1][1] - 1) * 100) for i in range(len(s) - 3, len(s))]
    vals = [round(v, 1) for _, v in mom]
    return {"on": all(v <= 0.2 for v in vals),
            "value": "直近3か月：" + " / ".join("%.1f%%" % v for v in vals),
            "date": mom[-1][0][:7]}

def s_10y():
    s = first_ok(treasury_10y, lambda: fred("DGS10"))
    last5 = [v for _, v in s[-5:]]
    avg = sum(last5) / len(last5)
    return {"on": s[-1][1] < 5.0 and avg < 5.0,
            "value": "%.2f%%（5日平均 %.2f%%）" % (s[-1][1], avg),
            "date": s[-1][0]}

def s_usd():
    s = fred("DTWEXBGS")
    v = [x for _, x in s]
    ma50 = sum(v[-50:]) / 50
    ma50_prev = sum(v[-70:-20]) / 50
    return {"on": v[-1] < ma50 and ma50 < ma50_prev,
            "value": "%.1f（50日平均 %.1f、平均は%s）" % (v[-1], ma50, "下向き" if ma50 < ma50_prev else "上向き"),
            "date": s[-1][0]}

def s_cot(flows):
    h = flows["cot"]["history"]
    now, before = h[-1]["net"], h[-5]["net"]
    return {"on": now > before,
            "value": "%s枚（4週間前 %s枚）" % (format(now, ","), format(before, ",")),
            "date": h[-1]["d"]}

def main():
    flows = json.load(open(sys.argv[1], encoding="utf-8"))
    man = json.load(open(os.path.join(HERE, "outlook_manual.json"), encoding="utf-8"))
    sig = [
        dict(key="fed", label="FRBの金利見通しで、利上げの回数が減る",
             on=bool(man["fed_fewer_hikes"]), value=man["fed_note"], date="", auto=False),
        dict(key="cpi", label="物価の伸び（コアCPIの前月比）が3か月続けて0.2%以下", auto=True, **safe(s_cpi)),
        dict(key="y10", label="米10年金利が5%を下回って落ち着く", auto=True, **safe(s_10y)),
        dict(key="usd", label="ドルの強さが下向きに変わる", auto=True, **safe(s_usd)),
        dict(key="cot", label="大口投機筋の買いが増え始める", auto=True, **safe(lambda: s_cot(flows))),
    ]
    out = {"updated_at": dt.datetime.now(JST).isoformat(timespec="minutes"),
           "as_of": man["as_of"], "view": man["view"], "view_note": man["view_note"],
           "fomc": man["fomc"], "signals": sig,
           "lit": sum(1 for x in sig if x["on"]), "total": len(sig),
           "source": "米労働統計局（CPI）、米財務省（10年金利）、FRED（ドルの強さ）、CFTC、FRB"}
    json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(out["lit"], "/", out["total"], [(x["key"], x["on"]) for x in sig])

main()
