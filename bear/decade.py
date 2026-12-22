"""Frozen, cost-aware, non-overlapping per-symbol hypothetical trades.
Data selection uses the 2026-12-21 stock snapshot. No claims of borrow availability.
"""
import csv, json, sys, math
from pathlib import Path
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
import numpy as np
from rules import bench,stock_signals,etf_signals,STOCK,ETF,RULES,prices,tick
from simulator import simulate,summarize

CUTS=["2016-12-23","2022-12-23","2024-12-23","2026-12-23"]
PHASE=["train","validation","test"]
HOME=Path(__file__).parent

def inverse(path):
    f=pd.read_csv(path)
    multi=np.where(f.date<"2024-12-11",7.,1.)
    for k in ["open","high","low","close"]: f[k]=f["raw_"+k]*multi
    f["adjclose"]=f["close"]
    f["volume"]=f.raw_volume/multi
    f["splits"]=np.where(f.date=="2024-12-11",1/7,0.)
    f["dividends"]=0.
    return f

def draw(trades):
    # One open idea per session at most; no overlapping positions. Same-day ties by ticker.
    # A supplemental constrained book, not the selection objective.
    end=""; equity=peak=1e6;dd=0;book=[]
    for t in sorted(trades,key=lambda v:(v["entry_date"],v["symbol"])):
        if t['entry_date']<=end:continue
        end=t["exit_date"];book.append(t)
        equity+=t["net"];peak=max(equity,peak);dd=max(dd,1-equity/peak)
    return dict(**summarize(book),closed_dd_pct=dd*100,return_on_million=(equity/1e6-1)*100)

def stats(trades):
    s=summarize(trades)
    bydate=defaultdict(list)
    for t in trades:bydate[t['entry_date']].append(t["ret"])
    s["day_weighted"]=float(np.mean([np.mean(a) for a in bydate.values()])) if bydate else None
    return s

def early(seq,raw,etf,near):
    # Post-study sensitivity check. Keep original setup, stop and opening range.
    # Never feed altered exits or lower-R/R examples into the selection.
    for signal in seq:
        s=dict(signal,hold=2)
        if near:
            c=raw[s["i"]]
            s.update(target=tick(c*(1.015 if etf else .975),etf,etf),min_rr=.01)
        yield s

def process(ticker):
    etf=ticker=="00632R.TW"
    f=inverse(DATA/"inverse_history/inverse.csv") if etf else pd.read_csv(DATA/"history"/(ticker+".csv.gz"))
    if not f.date.is_monotonic_increasing or f.date.duplicated().any():raise ValueError("unsorted series")
    f=f[f.date.isin(CALENDAR)].reset_index(drop=True)
    f["session"]=f.date.map(CALENDAR)
    days=f.date.to_numpy();first=np.searchsorted(days,CUTS[0])
    if len(f)<(26 if etf else 110) or first==len(f):return None
    signals,gates,_=(etf_signals if etf else stock_signals)(f,M,first)
    result={}
    for key,group in signals.items():
        if not group:continue
        # The strict control reuses JS structure; round exit levels to nominal ticks.
        if key=="S0":
            rounded=[]
            for g in group:
                plan=prices(f.raw_close.iloc[g['i']],g['stop'],g['target'],g['hold'])
                if plan: rounded.append(dict(i=g['i'],**plan))
            group=rounded
        buckets=defaultdict(list)
        for sig in group:
            i=sig['i']; phase=0 if days[i]<CUTS[1] else 1 if days[i]<CUTS[2] else 2
            buckets[phase].append(sig)
        for part,seq in buckets.items():
            end=np.searchsorted(days,CUTS[part+1]);hist=f.iloc[:end]
            audit={"signals":len(seq)}
            trades=simulate(hist,seq,symbol=ticker,etf=etf,audit=audit)
            if key[1] in "12345":
                for near in (False,True):
                    short_seq=list(early(seq,f.raw_close.to_numpy(),etf,near))
                    closed=simulate(hist,short_seq,symbol=ticker,etf=etf)
                    result[key+("near" if near else "fast"),part]=closed,{}
            result[key,part]=trades,audit
    return gates,result,int(len(f)-first),int(first>=240),int(f.date.iloc[-1]==END)

def stressed(rows):
    alt=[]
    for t in rows:
        # Base slippage = .05% on both legs. Two extra such charges make .15%.
        n=t["net"]-2*t["slippage"]
        alt.append(dict(t,net=n,ret=n*100/(t['entry']*t['lots']*1000)))
    return alt

def wilson(s):
    if not s['n']:return 0.
    n=s["n"];p=s["wins"]/n;z=1.96
    return (p+z*z/(2*n)-z*math.sqrt((p*(1-p)+z*z/(4*n))/n))/(1+z*z/n)

def positive(s):
    return bool(s["n"] and s["mean_ret"]>0 and s["mean_net"]>0 and s["day_weighted"]>0)

def choose(keys,metrics,etf):
    # Freeze the choice without inspecting the last two years, including its trigger frequency.
    tr_n,vl_n,ts_n=(20,8,15) if etf else (60,20,30)
    choices=[k for k in keys if not k.endswith("6")]
    def score(k):
        a=metrics[k]['train'];b=metrics[k]['validation']
        enough=(a['n']>=tr_n and b['n']>=vl_n and a['days']>=tr_n//2 and b['days']>=vl_n//2)
        profitable=positive(a) and positive(b)
        return (enough and profitable,enough,profitable,min(wilson(a),wilson(b)),
                (a["mean_ret"] or 0)+(b["mean_ret"] or 0),a["n"]+b["n"])
    winner=max(choices,key=score)
    return {'key':winner,'qualified_before_test':score(winner)[0], 'minimums':[tr_n,vl_n,ts_n]}

def assess(pick,metric):
    test=metric["test"];stress=metric['stress_test']
    flags={
      'prior':pick["qualified_before_test"],
      'enough':test["n"]>=pick['minimums'][2] and test["days"]>=pick["minimums"][2]//2,
      'win55':bool(test['win_rate'] and test['win_rate']>=55),
      'edge':positive(test) and (test['pf'] is None or test['pf']>=1.1),
      'stress':positive(stress)
    }
    return {**pick,"checks":flags,"qualified":all(flags.values())}

def tidy(obj):
    if isinstance(obj,dict):return {str(k):tidy(v) for k,v in obj.items()}
    if isinstance(obj,list):return [tidy(v) for v in obj]
    if isinstance(obj,(np.bool_,bool)):return bool(obj)
    if isinstance(obj,(np.int64,np.int32)):return int(obj)
    if isinstance(obj,(float,np.floating)):return round(float(obj),5)
    return obj

def start(data):
    global DATA,CALENDAR,M,END
    DATA=Path(data);END='2026-12-22'
    benchmark=pd.read_csv(DATA/'benchmark/tw50.csv')
    M=bench(benchmark)
    warm=pd.read_csv(DATA/'history/^TWII.csv.gz',usecols=['date'])
    cal=list(warm.date[warm.date<benchmark.date.iloc[0]])+list(benchmark.date)
    CALENDAR={d:i for i,d in enumerate(cal)}

def main(data):
    start(data)
    meta=json.loads((DATA/"history/summary.json").read_text())
    if meta["snapshot"]!="2026-12-21":raise ValueError("Use the original stock universe")
    names=sorted([k for k in meta["symbols"] if k not in ["^TWII","0050.TW","00632R.TW"]])
    if len(names)<1000:raise ValueError("Insufficient Taiwan stock coverage")
    et=inverse(DATA/'inverse_history/inverse.csv')
    days=[d for d in M.index if CUTS[0]<=d<CUTS[-1]]
    if len(days)<2390 or days[-1]!=END:raise ValueError('trading dates')
    gaps=sorted(set(days)-set(et.date))
    if any(not '2024-12-04'<=x<='2024-12-10' for x in gaps):raise ValueError(str(gaps))
    if len(set(et.date)-set(M.index)):raise ValueError("TWSE session mismatch")
    volume=Counter();audits=defaultdict(Counter);trades=defaultdict(list)
    data_quality=Counter()
    tickers=['00632R.TW']+names
    with ProcessPoolExecutor(max_workers=3,initializer=start,initargs=(data,)) as pool:
        for i,resp in enumerate(pool.map(process,tickers,chunksize=12)):
            if i%200==0:print("studied",i,"/",len(tickers),flush=True)
            if not resp:continue
            gates,sets,n,warm,end=resp
            if i:
                volume.update(gates);data_quality.update(stocks=1,stock_sessions=n,full_warmup=warm,through_end=end)
            for (k,part),(log,audit) in sets.items():
                audits[k].update(audit);trades[k,part].extend(log)
    results={key:{"name":label,"audit":dict(audits[key])} for key,label in RULES.items()}
    for key in results:
        for i in [0,1]:results[key][PHASE[i]]=stats(trades[key,i])
    short=choose(STOCK,results,False);long=choose(ETF,results,True)
    for key,r in results.items():
        logs=sorted(trades[key,0]+trades[key,1]+trades[key,2],key=lambda x:(x['entry_date'],x['symbol']))
        r["test"]=stats(trades[key,2])
        r["full"]=stats(logs)
        r["stress_test"]=stats(stressed(trades[key,2]))
        r["stress_full"]=stats(stressed(logs))
        r["one_position"]=draw(logs)
        r["annual"]={y:summarize([t for t in logs if int(t["entry_date"][:4])==y]) for y in range(2016,2027)}
        r["examples"]=logs[-3:]
        r["by_exit"]=dict(Counter(x["reason"] for x in logs))
        print(key,r["name"],"signals",r["audit"].get("signals",0),"full",r["full"],"test",r["test"])
    picks=dict(stock=assess(short,results[short["key"]]),etf=assess(long,results[long["key"]]))
    print("Frozen selections",picks)
    explorations={}
    for key in RULES:
        if key[1] in "12345":
            explorations[key]={}
            for variant in ("fast","near"):
                groups=[trades[key+variant,i] for i in range(3)]
                explorations[key][variant]={"full":stats(sum(groups,[])),
                    **{PHASE[j]:stats(g) for j,g in enumerate(groups)}}
    # No raw market downloads or portfolio data in the output. Each row is one hypothetical round trip.
    fields=["symbol","signal_date","lo","hi","entry_date","entry","lots","stop","target","hold",
        "exit_date","exit","reason","gross","distributions","fees","tax","slippage","borrow_cost","net","ret","rr"]
    with (HOME/"simulated.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        w=csv.writer(stream,lineterminator="\n")
        w.writerow(["組別","期間","標的","收盤訊號日","區間下緣","區間上緣","進場日","進場價","張數","停損","目標","期限交易日",
                    "出場日","出場價","原因","毛損益","息值調整","手續費","交易稅","滑價","券費","淨損益","淨報酬百分點","進場淨風報比"])
        for (key,part),seq in sorted(trades.items()):
            for item in sorted(seq,key=lambda t:(t["entry_date"],t["symbol"])):
                w.writerow([key,PHASE[part]]+[tidy(item[field]) for field in fields])
    for key in explorations:
        for variant in explorations[key]:
            group=sorted(sum((trades[key+variant,j] for j in range(3)),[]),key=lambda t:(t["entry_date"],t["symbol"]))
            obj=explorations[key][variant]
            obj['stress_full']=stats(stressed(group))
            obj['examples']=group[-3:]
    report=dict(explorations=explorations,version=3,from_date=CUTS[0],to_date=END,cuts=CUTS,asof_pool=meta["snapshot"],
        quality={**data_quality,"requested":meta["requested"]-3,"turnover_source":"Yahoo Finance",
             "sessions":len(days),"etf_sessions":len(days)-len(gaps),"etf_gaps":gaps,
             "index_source":"TWSE TAI50I","etf_source":"TWSE STOCK_DAY","survivorship":True},
        funnel=volume,picks=picks,results=results)
    body=json.dumps(tidy(report),allow_nan=False,ensure_ascii=False,separators=(",",":"))
    (HOME/"decade.json").write_text(body+"\n",encoding="utf8")
    print("coverage",data_quality,volume)
if __name__=="__main__":main(sys.argv[1])
