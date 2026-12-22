"""Actual traded units for 00632R from exchange monthly data."""
import csv, math, sys, time
from datetime import date
from pathlib import Path
import requests

def month(c,y,m):
    errors=[]
    for url in ["https://www.twse.com.tw/exchangeReport/STOCK_DAY",
                "https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY"]*2:
        time.sleep(2.2)
        try:
            r=c.get(url,params=dict(response="json",date=f"{y}{m:02d}01",stockNo="00632R"),timeout=20)
            r.raise_for_status()
            v=r.json()
            if "00632R" not in v['title'] or v["stat"]!="OK":raise ValueError("instrument")
            rows=[]
            for row in v["data"]:
                yr,mo,day=map(int,row[0].split('/'))
                d=date(yr+1911 if yr<1911 else yr,mo,day).isoformat()
                if d[:7]!=f"{y}-{m:02d}":raise ValueError("month mismatch")
                if d>'2026-12-22' or '2024-12-04'<=d<='2024-12-10':continue
                op,hi,lo,cl,vol=[float(str(row[j]).replace(",","")) for j in (3,4,5,6,1)]
                if not (0<lo<=min(op,cl)<=max(op,cl)<=hi and vol>0 and math.isfinite(vol)):
                    raise ValueError("bad bar")
                rows.append((d,op,hi,lo,cl,int(vol)))
            if len(rows)<8:raise ValueError("truncated")
            return rows
        except Exception as e:
            errors.append(str(e)[:120])
            time.sleep(3)
    raise RuntimeError((y,m,errors))

def run(path):
    data=[]
    with requests.Session() as c:
        c.headers.update({"User-Agent":"Mozilla/5.0 (compatible; ApoResearch/1.0)"})
        for y in range(2016,2027):
            for m in range(1,13):
                if y==2016 and m<10:continue
                data+=month(c,y,m)
            print("TWSE 00632R",y,len(data),flush=True)
    if not (len(data)>=2400 and data[-1][0]=="2026-12-22" and all(a[0]<b[0] for a,b in zip(data,data[1:]))):
        raise ValueError("incomplete")
    last=next(t for t in data if t[0]=='2024-12-03')
    after=next(t for t in data if t[0]=='2024-12-11')
    if abs(after[4]/last[4]/7-1)>.11:raise ValueError("requires unadjusted prices")
    print("TWSE before/after",last,after,"latest",data[-1])
    path.mkdir(parents=True,exist_ok=True)
    with (path/"inverse.csv").open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f);w.writerow(["date","raw_open","raw_high","raw_low","raw_close","raw_volume"]);w.writerows(data)

if __name__=='__main__':run(Path(sys.argv[1]))
