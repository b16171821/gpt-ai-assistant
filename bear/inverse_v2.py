"""00632R trend-only experimental plans. Signals use only daily closes.
No broker integration. The fixed 6 variants are hypotheses, not selected
after inspecting results, and the entire prior window is retrospective.
"""
from collections import Counter
import json
import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from rules import bench, prices, tick
from simulator import simulate, size

NAMES = {
    "V2A": "空頭續跌・10日收盤新低",
    "V2B": "弱勢反彈失敗・5日線再破",
    "V2C": "月線轉空・首次跌破",
}
HOLD = (5, 8)
START, END = "2016-12-23", "2026-12-22"
GAPS = {"2024-12-04", "2024-12-05", "2024-12-06", "2024-12-09", "2024-12-10"}


def candidates(f, m):
    """All prices are on the signal-day basis; outputs nominal TWD.
    Reject missing dates, split windows, bad OHLC, and oversize volatility.
    The 26-session input is identical for daily and historical decisions.
    """
    if not f.date.is_monotonic_increasing or not f.date.is_unique:
        raise ValueError("ETF dates must be sorted and unique")
    if not m.index.is_monotonic_increasing or not m.index.is_unique:
        raise ValueError("index dates must be sorted and unique")
    out = {f"{key}-{h}": [] for key in NAMES for h in HOLD}
    loc = m.index.get_indexer(f.date)
    x = m.x.reindex(f.date).to_numpy(float)
    o, h, l, c, raw, v, split, sess = (f[k].to_numpy(float) for k in (
        "open", "high", "low", "close", "raw_close", "raw_volume", "splits", "session"))
    valid = np.logical_and.reduce([np.isfinite(a) & (a > 0) for a in (x,o,h,l,c,raw,v)])
    valid &= (loc >= 0) & (l <= np.minimum(o,c)) & (h >= np.maximum(o,c))
    ratio = np.divide(raw,c,out=np.zeros_like(c),where=c>0)
    for i in range(25,len(f)):
        w = slice(i-25,i+1)
        if (not valid[w].all() or h[i]<=l[i] or np.any(np.diff(loc[w])!=1)
                or np.any(np.diff(sess[w])!=1) or np.any(split[w]!=0)
                or not np.allclose(ratio[w],ratio[i],rtol=1e-6,atol=0)
                or np.any(abs(np.diff(c[w]))>.11*c[i-25:i])
                or np.any(abs(np.diff(x[w]))>.12*x[i-25:i])
                or np.mean((raw*v)[i-20:i]) < 30e6):
            continue
        x5,x20,prev5,prev20 = (np.mean(x[a:b]) for a,b in
            ((i-4,i+1),(i-19,i+1),(i-5,i),(i-20,i)))
        c5,c20 = np.mean(c[i-4:i+1]),np.mean(c[i-19:i+1])
        # Trade only on a down session when the ETF itself confirms. No chasing.
        if not (0.97*x[i-1]<x[i]<x[i-1] and c[i-1]<c[i]<=1.025*c[i-1]
                and c[i]>c5 and c[i]>c20 and c[i]<=1.06*c[i-5]
                and c[i]<=1.04*c20 and v[i]>=.7*np.mean(v[i-20:i])
                and (c[i]-l[i])/(h[i]-l[i])>=.5):
            continue
        weak = x[i]<x5<x20 and x20<prev20 and x[i]>=.94*x20
        flags = {
            "V2A": weak and x[i]<min(x[i-10:i]),
            "V2B": weak and x[i-1]>=prev5 and x[i-1]>x[i-2],
            "V2C": x[i]<x20 and x[i-1]>=prev20 and x20<=prev20,
        }
        atr = np.mean(np.maximum(h[i-14:i],c[i-15:i-1]) -
                      np.minimum(l[i-14:i],c[i-15:i-1])) / c[i]
        risk = max(.015,atr)
        if not math.isfinite(risk) or risk>.03:
            continue
        p0 = float(raw[i])
        for key,pass_ in flags.items():
            if not pass_:
                continue
            for hold in HOLD:
                p = prices(p0,p0*(1-risk),p0*(1+3*risk+.007),hold,True,rr=2)
                if not p:
                    continue
                # Stop distance hard cap 4% throughout the permitted open range.
                p["hi"] = min(p["hi"],tick(p["stop"]/.96,True,False))
                if not p["lo"]<=p0<=p["hi"] or p["stop"]>=p["lo"]:
                    continue
                if size(p["hi"],p["stop"],p["target"],True)["rr"]<2:
                    continue
                out[f"{key}-{hold}"].append(dict(i=i,**p))
    return out


def daily(f,m):
    return [{"key":key, **{k:v for k,v in p.items() if k!="i"}}
            for key,rows in candidates(f,m).items() for p in rows if p["i"]==len(f)-1]


def research(folder):
    import decade
    import replay
    path=Path(folder)
    q=pd.read_csv(path/"benchmark/tw50.csv")
    m=bench(q)
    f=decade.inverse(path/"inverse_history/inverse.csv")
    sessions=q.date[(q.date>=START)&(q.date<=END)].tolist()
    if (len(sessions)<2400 or sessions[-1]!=END or f.date.iloc[-1]!=END
            or set(sessions)-set(f.date)!=GAPS):
        raise ValueError("incomplete official history")
    f=f[f.date.isin(q.date)&(f.date<=END)].reset_index(drop=True)
    f["session"]=f.date.map({d:i for i,d in enumerate(q.date)})
    results={}
    for key,rows in candidates(f,m).items():
        chosen=[p for p in rows if START<=f.date.iat[p["i"]]<=END]
        audit=Counter(signals=len(chosen))
        trades=simulate(f,chosen,symbol="00632R.TW",etf=True,audit=audit)
        stats=replay.periods(trades)
        reasons=replay.assess(stats)
        results[key]=dict(key=key,name=NAMES[key.split("-")[0]],hold=int(key.split("-")[1]),
                          audit=dict(audit),qualified=not reasons,reasons=reasons,**stats)
    return dict(version=2,from_date=START,to_date=END,sessions=len(sessions),
                retrospective=True,results=results)


if __name__=="__main__":
    obj=research(sys.argv[1])
    output=Path(sys.argv[2])
    output.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2)+"\n",encoding="utf-8")
    for key,r in obj["results"].items():
        print(key,r["full"]["n"],r["full"]["mean_ret"],r["qualified"])
