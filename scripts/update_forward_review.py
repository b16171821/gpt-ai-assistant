"""Auditable strategy-card review, with timestamped historical snapshots. Does not modify scanners or original plans."""
import json
import math
from datetime import date, datetime, time, timedelta, timezone
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/forward_review.json"
TW = timezone(timedelta(hours=8))
ARCHIVE_START = "2026-11-22"  # current five-light generation; older plans not comparable
COST = dict(shares=1000, feeRate=.001425, minimumFee=20, stockTax=.003, etfTax=.001,
            slippageRate=.0005, shortBorrowAnnual=.06)
def apply_cost(r):
    if r.get("status") not in {"TARGET","STOP","TIMEOUT"} or not number(r.get("entry")) or not number(r.get("exit")):
        return
    a,b=r["entry"]*COST["shares"],r["exit"]*COST["shares"]
    short=r["side"]=="short"
    fees=max(COST["minimumFee"],a*COST["feeRate"])+max(COST["minimumFee"],b*COST["feeRate"])
    tax=(a if short else b)*(COST["etfTax"] if r["side"]=="inverse" else COST["stockTax"])
    slip=(a+b)*COST["slippageRate"]
    calendar=max(1,(date.fromisoformat(r["exitDate"])-date.fromisoformat(r["entryDate"])).days+1)
    borrow=a*COST["shortBorrowAnnual"]*calendar/365 if short else 0
    total=fees+tax+slip+borrow
    gross=(a-b if short else b-a)
    r.update(cost=dict(fee=round(fees,2),tax=round(tax,2),slippage=round(slip,2),
                       borrow=round(borrow,2),calendarDays=calendar,total=round(total,2)),
             netPnL=round(gross-total,2),netReturnPct=round((gross-total)/a*100,4))
TERMINAL = {"TARGET", "STOP", "TIMEOUT", "NO_ENTRY", "NO_SIGNAL", "ARCHIVE_ONLY"}
def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))
def number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0
def valid_bar(b):
    return b and all(number(b.get(k)) for k in ("open","high","low","close")) and b["low"] <= min(b["open"],b["close"]) <= max(b["open"],b["close"]) <= b["high"]
def record(side, day, code, name, rule, cohort, lo, hi, stop, target, hold, close):
    if not all(number(x) for x in (lo,hi,stop,target,close)) or not isinstance(hold,int) or not 1 <= hold <= 60:
        return None
    if not (target < lo <= hi < stop if side == "short" else stop < lo <= hi < target):
        return None
    return dict(id=f"{side}:{day}:{code}:{rule}",side=side,date=day,code=code,name=name,rule=rule,cohort=cohort,
                lo=lo,hi=hi,stop=stop,target=target,hold=hold,signalClose=close,status="WAIT",lastDate=day,
                days=0,entry=None,entryDate=None,exit=None,exitDate=None,returnPct=None,bars=[])
def seed(main,wave,bear,day):
    rows=[]
    for x in main["stocks"]:
        if x.get("priceVerified") is not True or x.get("dataFresh") is not True or x.get("date") != day or x.get("lightsPassed",0)<4:
            continue
        formal=x.get("lightsPassed")==5 and x.get("strictOk") is True and x.get("marketFilterAllowsEntry") is True
        rows.append(record("long",day,x["code"],x["name"],str(x.get("pattern") or "五燈"),"qualified" if formal else "research",
                         x.get("chaseRangeLow"),x.get("chaseRangeHigh"),x.get("stopLoss"),x.get("target"),20,x["close"]))
    if wave.get("date")==day:
        for i,x in enumerate(wave.get("rows",[]),1):
            p=x["plan"]
            r=record("short",day,x["code"],x["name"],str(p["key"]),"qualified" if x.get("status")=="validated" else "research",
                     p["lo"],p["hi"],p["stop"],p["target"],p["hold"],x["close"])
            if r:
                stats=x.get("stats") or {}
                r["originalCard"]=dict(sourceOrder=i,pattern=x.get("pattern"),ruleText=x.get("rule"),
                    winRate=stats.get("win_rate"),sample=stats.get("n"),wins=stats.get("wins"),
                    meanReturn=stats.get("mean_ret"),gain=p.get("gain"),gainTop=p.get("gainTop"))
                rows.append(r)
    if bear.get("date")==day:
        exp=bear.get("experiments",{}).get("inverseV2",{})
        quote=bear.get("etf") or {}
        if exp.get("version")==2 and exp.get("asOf")==day:
            for p in exp.get("plans",[]):
                try: hold=int(p["key"].split("-")[-1])
                except (ValueError,KeyError): continue
                rows.append(record("inverse",day,"00632R","元大台灣50反一",p["key"],"research",p.get("lo"),p.get("hi"),p.get("stop"),p.get("target"),hold,quote.get("close")))
            if not exp.get("plans"):
                rows.append(dict(id=f"inverse:{day}:00632R:none",side="inverse",date=day,code="00632R",name="元大台灣50反一",rule="V2 無符合型態",cohort="research",status="NO_SIGNAL",lastDate=day,signalClose=quote.get("close"),bars=[]))
    return [r for r in rows if r is not None]
def legacy_seed(payload,day,side):
    # Only original persisted literal plans, never reconstruct prices from old masks.
    exp=payload.get("experiments",{})
    if exp.get("asOf")!=day:return []
    out=[]
    quotes={x["code"]:x for x in payload.get("rows",[])} if side=="short" else {"00632R":payload.get("etf") or {}}
    plans=exp.get("stocks",{}) if side=="short" else {"00632R":exp.get("etf",{})}
    prefix="S" if side=="short" else "E"
    for code,variants in plans.items():
        quote=quotes.get(code,{})
        if quote.get("history") is not True:continue
        for key,v in variants.items():
            if key not in {prefix+str(i) for i in range(1,6)} or not isinstance(v,dict):continue
            p=v.get("plan")
            if not isinstance(p,dict) or v.get("market") is not True or sum(flag is True for flag in v.get("flags",[]))<4:continue
            r=record(side,day,code,quote.get("name",code),"legacy-"+key,"legacy",p.get("lo"),p.get("hi"),p.get("stop"),p.get("target"),p.get("hold"),quote.get("close"))
            if r:out.append(r)
    return out

def finish(r,status,day,price=None):
    r.update(status=status,exitDate=day,exit=price)
    if price is not None and r["entry"]:
        r["returnPct"]=round((1 if r["side"]!="short" else -1)*(price/r["entry"]-1)*100,4)
        apply_cost(r)
def advance(r,day,b):
    if r["status"] in TERMINAL or day <= r["lastDate"]: return
    if not valid_bar(b):
        r.update(gapDate=day)
        return
    # Raw-price jump may be a corporate action. Do not guess an execution.
    prior=r["bars"][-1]["close"] if r["bars"] else r["signalClose"]
    if not number(prior) or abs(b["open"]/prior-1)>.15:
        r.update(gapDate=day,gapReason="疑似公司行動或價格異常")
        return
    r.pop("gapDate",None);r.pop("gapReason",None)
    r["lastDate"]=day
    r["bars"].append(dict(date=day,**{k:b[k] for k in ("open","high","low","close")}))
    if r["entry"] is None:
        # Only the first confirmed session's open; no intraday fill assumption.
        if not r["lo"] <= b["open"] <= r["hi"] or b["high"]==b["low"]:
            finish(r,"NO_ENTRY",day);return
        r.update(entry=b["open"],entryDate=day,status="ACTIVE")
    r["days"]+=1
    short=r["side"]=="short"
    stop_open=b["open"]>=r["stop"] if short else b["open"]<=r["stop"]
    target_open=b["open"]<=r["target"] if short else b["open"]>=r["target"]
    stop=b["high"]>=r["stop"] if short else b["low"]<=r["stop"]
    target=b["low"]<=r["target"] if short else b["high"]>=r["target"]
    if stop_open: finish(r,"STOP",day,b["open"])
    elif target_open: finish(r,"TARGET",day,b["open"])
    elif stop: 
        if target:r["sameDayBoth"]=True
        finish(r,"STOP",day,r["stop"])
    elif target:finish(r,"TARGET",day,r["target"])
    elif r["days"]>=r["hold"]:finish(r,"TIMEOUT",day,b["close"])
def preserve_original_card(existing, candidate):
    """Fill missing display metadata only from a matching frozen original plan."""
    if ("originalCard" not in existing and candidate.get("originalCard")
        and all(existing.get(k)==candidate.get(k) for k in
                ("id","lo","hi","stop","target","hold","signalClose"))):
        existing["originalCard"]=candidate["originalCard"]

def update(old, main, wave, bear, sessions, quotes, day, archived=(), coverage=None):
    # Append-only signal identity; a rerun never replaces frozen prices or a result.
    rows={r["id"]:r for r in old.get("records",[])}
    for r in archived:
        if r["id"] not in rows or rows[r["id"]]["status"]=="ARCHIVE_ONLY" and r["status"]!="ARCHIVE_ONLY":
            rows[r["id"]]=r
        else:
            preserve_original_card(rows[r["id"]],r)
    for r in rows.values():
        if r["status"] in TERMINAL:
            apply_cost(r)
            continue
        for d in sessions:
            if r["lastDate"]<d<=day:
                advance(r,d,quotes.get(d,{}).get(r["code"]))
                if r.get("gapDate") or r["status"] in TERMINAL:break
    for r in seed(main,wave,bear,day):
        r["source"]="forward"
        existing=rows.setdefault(r["id"],r)
        preserve_original_card(existing,r)
    for r in rows.values():r.setdefault("source","forward")
    return dict(version=2,costModel=COST,archiveCoverage=coverage or old.get("archiveCoverage",{}),asOf=day,sourceDates={"long":day,"short":wave.get("date"),"inverse":bear.get("date")},records=sorted(rows.values(),key=lambda r:(r["date"],r["side"],r["code"],r["rule"]),reverse=True))
def quote_rows(payload, day):
    return {x["code"]:x for x in payload.get("stocks",[]) if x.get("date")==day
            and x.get("priceVerified") is True and x.get("dataFresh") is True and valid_bar(x)}

def snapshot_day(side,payload):
    if side=="long":
        days={x.get("date") for x in payload.get("stocks",[]) if x.get("priceVerified") is True and x.get("dataFresh") is True}
        return next(iter(days)) if len(days)==1 else None
    return payload.get("date")

def admissible(day,stamp,sessions):
    """The original file must have existed after its close and before the next session opens."""
    next_day=next((d for d in sessions if d>day),None)
    if not next_day:return False
    local=datetime.fromisoformat(stamp).astimezone(TW)
    return (datetime.combine(date.fromisoformat(day),time(13,30),TW)<=local
            <datetime.combine(date.fromisoformat(next_day),time(9),TW))

def archive(sessions,day,old):
    paths={"long":"data/latest.json","short":"bear/tw-wave.json","inverse":"bear/report.json","legacyShort":"bear/report.json","legacyInverse":"bear/report.json"}
    coverage={side:{"datedSnapshots":[],"eligibleDates":[],"lateDates":[]} for side in paths}
    archived=[];quotes={}
    # Repeat scan on each run: recovers skipped publication dates, never recomputes historical signals.
    floor=max(ARCHIVE_START,(date.fromisoformat(day)-timedelta(days=60)).isoformat())
    for side,path in paths.items():
        logs=subprocess.check_output(["git","log","--first-parent","--reverse",f"--since={floor}T00:00:00+08:00",
                                      "--format=%H %cI","--",path],cwd=ROOT,text=True).splitlines()
        seen=set(); all_days=set();late=set(); late_records={}
        for line in logs:
            sha,stamp=line.split(" ",1)
            try: payload=json.loads(subprocess.check_output(["git","show",f"{sha}:{path}"],cwd=ROOT))
            except (subprocess.CalledProcessError,ValueError):continue
            d=snapshot_day(side,payload)
            if not d or d<floor or d>=day or d not in sessions:continue
            # Only the current versions: older bear plans are not V2 or downswing cards.
            if side=="inverse" and not (payload.get("experiments",{}).get("inverseV2",{}).get("version")==2 and payload["experiments"]["inverseV2"].get("asOf")==d):continue
            if side=="short" and not isinstance(payload.get("rows"),list):continue
            if side.startswith("legacy") and payload.get("experiments",{}).get("asOf")!=d:continue
            all_days.add(d)
            if side=="long":quotes.setdefault(d,{}).update(quote_rows(payload,d))
            if d in seen:continue
            timely=admissible(d,stamp,sessions)
            args=({"stocks":[]},{},{})
            if side=="long":args=(payload,{}, {})
            elif side=="short":args=({"stocks":[]},payload,{})
            else:args=({"stocks":[]},{},payload)
            records=legacy_seed(payload,d,"short" if side=="legacyShort" else "inverse") if side.startswith("legacy") else seed(*args,d)
            if side.startswith("legacy") and not records:continue
            for r in records:r.update(source="archive",snapshotSha=sha,snapshotTime=stamp)
            if not timely:
                late.add(d)
                late_records.setdefault(d,records)
                continue
            archived.extend(records)
            seen.add(d)
        for d,records in late_records.items():
            if d in seen:continue
            for r in records:
                r.update(status="ARCHIVE_ONLY",archiveReason="無法證明原始檔於次日開盤前存在")
                archived.append(r)
        previous=old.get("archiveCoverage",{}).get(side,{})
        coverage[side]={"datedSnapshots":sorted(all_days|set(previous.get("datedSnapshots",[]))),
                        "eligibleDates":sorted(seen|set(previous.get("eligibleDates",[]))),
                        "lateDates":sorted((late|set(previous.get("lateDates",[])))-seen)}
    return archived,quotes,coverage

def main():
    from check_update_freshness import latest_completed_session, assess_payload, session_dates, request_json, SOURCE
    latest=read(ROOT/"data/latest.json");day=latest_completed_session()
    assert not assess_payload(latest,day)["needsUpdate"],"主站尚無已核對正式收盤，停止更新復盤"
    wave=read(ROOT/"bear/tw-wave.json");bear=read(ROOT/"bear/report.json")
    assert wave.get("date")==day and bear.get("date")==day and bear.get("experiments",{}).get("inverseV2",{}).get("asOf")==day,"三策略尚未同日更新，保留原帳本，等待下次觸發"
    old=read(OUT) if OUT.exists() else {"records":[]}
    if old.get("asOf","")>day: raise ValueError("拒絕回寫舊日期")
    floor=max(ARCHIVE_START,(date.fromisoformat(day)-timedelta(days=60)).isoformat())
    start=date.fromisoformat(min([day,floor]+[r["lastDate"] for r in old["records"] if r["status"] not in TERMINAL])).replace(day=1)
    end=date.fromisoformat(day); sessions=[]
    while start<=end:
        sessions.extend(str(d) for d in session_dates(request_json(f"{SOURCE}?date={start:%Y%m%d}&response=json")) if d<=end)
        start=(start.replace(day=28)+timedelta(days=4)).replace(day=1)
    sessions=sorted(set(sessions));assert day in sessions
    archived,quotes,coverage=archive(sessions,day,old)
    quotes[day]=quote_rows(latest,day)
    # Only exact-day verified snapshots or exact-date exchange responses supply bars.
    combined={r["id"]:r for r in archived}
    combined.update({r["id"]:r for r in old["records"]})
    pending=[r for r in combined.values() if r["status"] not in TERMINAL]
    needed={d for r in pending for d in sessions if r["lastDate"]<d<=day}
    for d in sorted(needed):
        holes={r["code"] for r in pending if r["lastDate"]<d and r["code"] not in quotes.get(d,{})}
        if not holes:continue
        try:
            payload=request_json("https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date="+d.replace("-","")+"&type=ALLBUT0999&response=json")
            assert payload.get("stat")=="OK" and payload.get("date")==d.replace("-","")
            labels={"open":"開盤價","high":"最高價","low":"最低價","close":"收盤價"}
            for table in payload.get("tables",[]):
                fields=table.get("fields",[])
                if not {"證券代號",*labels.values()}.issubset(fields):continue
                for values in table.get("data",[]):
                    code=str(values[fields.index("證券代號")]).strip()
                    if code not in holes:continue
                    try: b={k:float(str(values[fields.index(v)]).replace(",","")) for k,v in labels.items()}
                    except (ValueError,TypeError):continue
                    if valid_bar(b):quotes.setdefault(d,{})[code]=b
        except Exception as e:print("WARN exact-session quotes unavailable",d,type(e).__name__)
    result=update(old,latest,wave,bear,sessions,quotes,day,archived,coverage)
    OUT.parent.mkdir(parents=True,exist_ok=True);tmp=OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8");tmp.replace(OUT)
    print("Strategy review",day,len(result["records"]),result["sourceDates"],"coverage",coverage)
if __name__=="__main__":main()
