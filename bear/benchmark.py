"""Read TWSE price index (not total return), one month at a time."""
from datetime import date
from pathlib import Path
import csv, sys, time, re, math, html
import requests

END="2026-12-22"
BASE="https://www.twse.com.tw/indicesReport/TAI50I"

def month_rows(rows, year, month):
    result={}
    for row in rows:
        if len(row)<2: continue
        m=re.fullmatch(r"(\d{3,4})/(\d{1,2})/(\d{1,2})",str(row[0]).strip())
        if not m: continue
        y,mo,day=map(int,m.groups())
        y+=1911 if y<1911 else 0
        if (y,mo)!=(year,month): raise ValueError("unexpected month")
        d=date(y,mo,day).isoformat()
        if d>END: continue
        v=float(str(row[1]).replace(",",""))
        if not math.isfinite(v) or v<=0 or d in result: raise ValueError("bad price")
        result[d]=v
    if len(result)<8: raise ValueError("monthly price index missing")
    return result

def read_month(client,y,m):
    errors=[]
    for mode in ("json","html","json"):
        try:
            time.sleep(2.3)
            resp=client.get(BASE,params={"date":f"{y}{m:02d}01","response":mode},timeout=18)
            resp.raise_for_status()
            if mode=="json":
                a=resp.json()
                if "50" not in a["fields"][1] or "報酬" in a["fields"][1]:raise ValueError("wrong index")
                rows=a["data"]
            else:
                raw=resp.content.decode("utf-8-sig")
                if '50指數' not in raw:raise ValueError("wrong table")
                rows=[[html.unescape(re.sub(r"<[^>]+>","",cell)).strip()
                        for cell in re.findall(r"<td\b[^>]*>(.*?)</td>",row,re.S|re.I)]
                        for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>",raw,re.S|re.I)]
            return month_rows(rows,y,m)
        except Exception as exc:
            errors.append(str(exc)[:100])
            time.sleep(2)
    raise RuntimeError((y,m,errors))

def collect(folder):
    folder.mkdir(exist_ok=True,parents=True)
    series={}
    with requests.Session() as c:
        c.headers.update({"User-Agent":"Mozilla/5.0 (compatible; ApoResearch/1.0)"})
        for year in range(2016,2027):
            for month in range(1,13):
                if (year,month)<(2016,10): continue
                series.update(read_month(c,year,month))
            print("TWSE TAI50I",year,len(series),flush=True)
    if max(series)!=END or len(series)<2400:raise ValueError("check TW50 coverage")
    dates=sorted(map(date.fromisoformat,series))
    if max((b-a).days for a,b in zip(dates,dates[1:]))>15:raise ValueError("incomplete calendar")
    with (folder/"tw50.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.writer(f);w.writerow(["date","close"]);w.writerows(sorted(series.items()))
    print("TW50",min(series),max(series),len(series),series[END])
if __name__=="__main__":
    collect(Path(sys.argv[1]))
