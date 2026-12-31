# CFTC COT (Legacy, futures only) for COMEX gold -> flows.json
import json, urllib.request, datetime as dt, sys
URL=("https://publicreporting.cftc.gov/resource/6dca-aqww.json?"
     "cftc_contract_market_code=088691&$order=report_date_as_yyyy_mm_dd%20DESC&$limit=140")
rows=json.load(urllib.request.urlopen(urllib.request.Request(URL,headers={"User-Agent":"gold-cockpit"}),timeout=60))
if not rows: sys.exit("no data")
def n(r,k): return int(float(r.get(k,0) or 0))
recs=[]
for r in rows:
    d=r["report_date_as_yyyy_mm_dd"][:10]
    L,S=n(r,"noncomm_positions_long_all"),n(r,"noncomm_positions_short_all")
    recs.append(dict(d=d,L=L,S=S,net=L-S,oi=n(r,"open_interest_all"),
        net_chg=n(r,"change_in_noncomm_long_all")-n(r,"change_in_noncomm_short_all"),
        oi_chg=n(r,"change_in_open_interest_all")))
recs.sort(key=lambda x:x["d"])
last=recs[-1]; ld=dt.date.fromisoformat(last["d"])
yr=[r for r in recs if dt.date.fromisoformat(r["d"])>ld-dt.timedelta(days=365)]
mn=min(r["net"] for r in yr); mx=max(r["net"] for r in yr)
pct=round((last["net"]-mn)/(mx-mn)*100) if mx>mn else 50
hist=[{"d":r["d"],"net":r["net"]} for r in recs if dt.date.fromisoformat(r["d"])>ld-dt.timedelta(days=183)]
out={"updated_at":dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="minutes"),
     "cot":{"date":last["d"],"long":last["L"],"short":last["S"],"net":last["net"],"net_chg":last["net_chg"],
            "oi":last["oi"],"oi_chg":last["oi_chg"],"net_1y_min":mn,"net_1y_max":mx,"net_1y_pct":pct,
            "long_ratio":round(last["L"]/(last["L"]+last["S"])*100) if last["L"]+last["S"] else 50,
            "history":hist},
     "source":"U.S. CFTC Commitments of Traders (Legacy, Futures Only), COMEX Gold"}
json.dump(out,open(sys.argv[1] if len(sys.argv)>1 else "flows.json","w"),ensure_ascii=False,separators=(",",":"))
print(last)
