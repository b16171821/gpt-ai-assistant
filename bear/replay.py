"""Fixed opportunity grid. Raw quotes are read from Actions cache only.

Orders are conditional on the next opening print. No high, low or close
is used to choose opening entry or protective prices. A single-price day
is treated as an unavailable fill, not an assumed profit. Each policy is
independent and never stacks a second position in the same name.
"""
import csv,sys,math,json,gzip
from pathlib import Path
from collections import defaultdict,Counter
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from rules import tick
from patterns import LABELS,flags
from simulator import simulate,size,_settle,_exit
import decade as dec
ROOT=Path(__file__).parent
# Percentages. The last two presets exit in the same session at the closing print.
POLICIES={
 'stock':[
    ('兩日近目標',-1.5,1.5,3.5,1.8,2),
    ('四日均衡',-1.5,1.5,3,3.6,4),
    ('八日波段',-1.5,1.5,3.5,8.5,8),
    ('開高反轉',.8,4,3,2.4,2),
    ('開低續跌',-2.5,-.25,2.8,4.5,3),
    ('日內回補',-2,2,3.5,2,0),
    ('跳高日內回補',1.5,6,3.5,2.5,0)],
 'etf':[
    ('兩日近目標',-1,1,2,1.15,2),
    ('三日均衡',-1,1,1.8,2.3,3),
    ('五日波段',-1,1,2,5.5,5),
    ('開低反轉',-2.5,-.3,1.8,1.5,2),
    ('開高續強',.2,2,1.6,2.4,3),
    ('日內賣出',-1.5,1.5,2,1.3,0),
    ('跳低日內賣出',-4,-.65,2,1.6,0)]
}
YEARS=list(range(2017,2027))
def year(s):
    return int(s[:4])+int(s[5:] >= '12-23')

def terms(policy,close,entry,etf):
    name,a,b,r,g,h=policy
    lo,hi=tick(close*(1+a/100),etf,True),tick(close*(1+b/100),etf,False)
    if not lo<=entry<=hi:return None
    direction=1 if etf else -1
    st=tick(entry*(1-direction*r/100),etf,not etf)
    tg=tick(entry*(1+direction*g/100),etf,etf)
    return dict(lo=lo,hi=hi,stop=st,target=tg,hold=h,min_rr=0.)

def intraday(f,seq,ticker,etf,audit):
    closed=[]
    for s in seq:
        i=s['i'];j=i+1
        d=f.date.iat[j]
        if f.session.iat[j]!=f.session.iat[i]+1:
            audit['missing_open']+=1;continue
        if f.splits.iat[j] not in (0.,1.) or f.dividends.iat[j]!=0:
            audit['corporate_action_open']+=1;continue
        entry,hi,lo,c,v=(f[k].iat[j] for k in ('raw_open','raw_high','raw_low','raw_close','raw_volume'))
        if not (0<lo<=min(entry,c)<=max(entry,c)<=hi and hi>lo and v>0):
            audit['unavailable_open']+=1;continue
        stop,target=s['stop'],s['target']
        plan=size(entry,stop,target,etf)
        if not plan['lots'] or plan['rr']<0:
            audit['size_or_geometry']+=1;continue
        price,reason=_exit(entry,hi,lo,stop,target,etf,None)
        if price is None:price,reason=c,'close'
        shares=plan['lots']*1000
        settle=_settle(entry,price,shares,etf,.0005,1)
        closed.append(dict(symbol=ticker,signal_date=f.date.iat[i],entry_date=d,exit_date=d,
            entry=entry,exit=price,lots=plan['lots'],reason=reason,sessions=1,calendar_days=1,
            ret=settle['net']*100/(entry*shares),rr=plan['rr'],risk=plan['loss'],split_factor=1.,
            **{k:s[k] for k in ('lo','hi','stop','target','hold')},**settle))
    audit['closed']+=len(closed)
    return closed

def run_one(ticker):
    etf=ticker=='00632R.TW'
    side='etf' if etf else 'stock'
    f=dec.inverse(dec.DATA/'inverse_history/inverse.csv') if etf else pd.read_csv(dec.DATA/'history'/(ticker+'.csv.gz'))
    f=f[f.date.isin(dec.CALENDAR)].reset_index(drop=True)
    if len(f)<(26 if etf else 65):return {}
    if not f.date.is_monotonic_increasing or not f.date.is_unique:raise ValueError(ticker)
    f['session']=f.date.map(dec.CALENDAR)
    eligible,masks=flags(f,dec.M,etf)
    eligible &= f.date.to_numpy()>=dec.CUTS[0]
    eligible[-1]=False
    c,o=(f[k].to_numpy(float) for k in ('raw_close','raw_open'))
    result={}
    for code,bits in masks.items():
        ix=np.flatnonzero(eligible&np.logical_and.reduce(bits))
        if not len(ix):continue
        for pos,policy in enumerate(POLICIES[side],1):
            seq=[]
            for i in ix:
                plan=terms(policy,c[i],o[i+1],etf)
                if plan:seq.append(dict(i=int(i),**plan))
            audit=Counter(signals=len(ix),outside_range=len(ix)-len(seq))
            trades=[]
            if seq:
                trades=(simulate(f,seq,symbol=ticker,etf=etf,audit=audit) if policy[-1]
                        else intraday(f,seq,ticker,etf,audit))
            result[code+'-'+str(pos)]=(trades,audit)
    return result

def book(trades):
    # Fixed initial risk budget, one active position. A subsequent choice
    # can only be made after the preceding position has been closed.
    end='';equity=peak=1.e6;dd=0;n=0
    for t in trades:
        if t['entry_date']<=end:continue
        n+=1;end=t['exit_date']
        equity+=t['net'];peak=max(peak,equity);dd=max(dd,(1-equity/peak)*100)
    return dict(book_n=n,book_ret=(equity/1.e6-1)*100 if n else None,dd=dd if n else None)

def metric(logs,years):
    n=len(logs)
    net=np.array([t['net'] for t in logs])
    ups=net[net>0].sum();loss=-net[net<0].sum()
    days=defaultdict(list);monthly=set();annual=Counter()
    rets=[];stress=[];stress_cash=0.
    for t in logs:
        days[t['entry_date']].append(t['ret'])
        monthly.add(t['entry_date'][:7])
        annual[year(t['entry_date'])]+=t['net']
        rets.append(t['ret'])
        v=t['net']-2*t['slippage']
        stress_cash+=v
        stress.append(v*100/(t['entry']*t['lots']*1000))
    wins=int((net>0).sum())
    return dict(n=n,wins=wins,days=len(days),months=len(monthly),years=sum(v>0 for v in annual.values()),
        total_years=years,win_rate=100.*wins/n if n else None,mean_ret=sum(rets)/n if n else None,
        mean_net=float(net.sum()/n) if n else None,pf=float(ups/loss) if loss else None,
        net=float(net.sum()),worst_ret=min(rets) if n else None,stress=sum(stress)/n if n else None,
        stress_net=stress_cash,day_weighted=sum(sum(x)/len(x) for x in days.values())/len(days) if days else None,
        **book(logs))

def enough(m):
    y=m['total_years']
    return m['n']>=10*y and m['days']>=6*y

def positive(m):
    return bool(m['n'] and min(m['mean_ret'],m['mean_net'],m['day_weighted'])>0 and
        (m['pf'] is None or m['pf']>=1.1))

def assess(row):
    fail=[]
    if not all(enough(row[k]) for k in ('full','train','validation','test','oot')):fail.append('分期交易筆數或進場天數不足')
    if any((row[k]['win_rate'] or 0)<55 for k in ('full','oot','test')):fail.append('全期、後六年或近兩年勝率低於 55%')
    if not all(positive(row[k]) for k in ('full','train','validation','test','oot')):fail.append('分期淨報酬、日均、淨利或獲利因子不足')
    if any((row[k]['stress'] or 0)<=0 or row[k]['stress_net']<=0 for k in ('full','test','oot')):fail.append('三倍滑價後未持續獲利')
    if row['full']['years']<7 or row['oot']['years']<4:fail.append('獲利年數不足')
    if any((row[k]['book_ret'] or 0)<=0 for k in ('full','oot','test')):fail.append('限一個部位後未持續獲利')
    return fail

def choose(options):
    # Given only earlier years, pick by lower win bound after rejecting
    # insufficient, unprofitable or fragile candidates. Abstention is valid.
    pool=[k for k,v in options.items() if enough(v) and positive(v)
          and v['stress']>0 and v['stress_net']>0 and v['book_ret']>0
          and v['years']>=3 and v['win_rate']>=55]
    return max(pool,key=lambda k:(dec.wilson(options[k]),options[k]['mean_ret'],k)) if pool else None

def folds(groups,side):
    out=[];alltrades=[]
    subset=[k for k in sorted(groups) if k.startswith('A' if side=='stock' else 'B')]
    for y in YEARS[4:]:
        metrics={}
        for k in subset:
            prior=[t for t in groups[k] if year(t['signal_date'])>=y-4 and year(t['exit_date'])<y]
            metrics[k]=metric(prior,4)
        winner=choose(metrics)
        after=([t for t in groups[winner] if year(t['signal_date'])==y and year(t['exit_date'])==y] if winner else [])
        out.append(dict(year=y,key=winner,result=metric(after,1)))
        alltrades.extend(after)
    return dict(steps=out,combined=metric(alltrades,6))

def periods(logs):
    # Whole trades only. Cross-boundary closes are excluded from both adjacent
    # sub-periods, not back-filled into the earlier year's training.
    return {k:metric([t for t in logs if year(t['signal_date'])>=a and year(t['exit_date'])<=b],b-a+1)
        for k,a,b in [('train',2017,2022),('validation',2023,2024),('test',2025,2026),
                      ('oot',2021,2026),('full',2017,2026)]}

def archive(groups, name):
    """Supplemental closed trades for a separate research pass."""
    import io
    data=io.StringIO()
    with data as file:
        w=csv.writer(file,lineterminator='\n')
        cols='symbol signal_date entry_date exit_date lo hi entry lots stop target exit reason gross fees tax slippage borrow_cost distributions net ret rr'.split()
        w.writerow(['策略','代號','訊號','進場日','退出日','下緣','上緣','進場','張數','停損','目標','退出','原因','毛額','手續費','稅','滑價','券費','息值調整','淨額','淨報酬百分點','淨風報比'])
        for key,rows in sorted(groups.items()):
            for t in sorted(rows,key=lambda t:(t['entry_date'],t['symbol'])):
                w.writerow([key]+[dec.tidy(t[k]) for k in cols])
        with gzip.GzipFile(filename=str(ROOT/name),mode='wb',mtime=0) as out:
            out.write(file.getvalue().encode('utf-8-sig'))

def main(folder):
    dec.start(folder)
    meta=json.loads((dec.DATA/'history/summary.json').read_text())
    symbols=sorted(set(meta['symbols'])-{'00632R.TW','^TWII','0050.TW'})
    sessions=[d for d in dec.M.index if dec.CUTS[0]<=d<=dec.END]
    if meta['snapshot']!='2026-12-21' or len(symbols)<1800 or sessions[-1]!=dec.END or len(sessions)<2400:
        raise ValueError('history coverage')
    gaps=sorted(set(sessions)-set(dec.inverse(dec.DATA/'inverse_history/inverse.csv').date))
    if gaps!=['2024-12-04','2024-12-05','2024-12-06','2024-12-09','2024-12-10']:
        raise ValueError('unexpected ETF gaps')
    logs=defaultdict(list);audit=defaultdict(Counter)
    with ProcessPoolExecutor(max_workers=3,initializer=dec.start,initargs=(folder,)) as pool:
        for i,res in enumerate(pool.map(run_one,['00632R.TW']+symbols,chunksize=8)):
            if not i%200:print('processed',i,flush=True)
            for key,(trades,counts) in res.items():
                audit[key].update(counts);logs[key].extend(trades)
    results={}
    with (ROOT/'ranked-trades.csv').open('w',encoding='utf-8-sig',newline='') as file:
        w=csv.writer(file,lineterminator='\n')
        cols='symbol signal_date entry_date exit_date lo hi entry lots stop target exit reason gross fees tax slippage borrow_cost distributions net ret rr'.split()
        w.writerow(['策略','代號','訊號','進場日','退出日','下緣','上緣','進場','張數','停損','目標','退出','原因','毛額','手續費','稅','滑價','券費','息值調整','淨額','淨報酬百分點','淨風報比'])
        for name,label in LABELS.items():
            side='stock' if name.startswith('A') else 'etf'
            for idx,policy in enumerate(POLICIES[side],1):
                key=name+'-'+str(idx)
                rows=logs[key]
                rows.sort(key=lambda t:(t['entry_date'],t['symbol']))
                for t in rows:
                    w.writerow([key]+[dec.tidy(t[k]) for k in cols])
                if len(rows)!=audit[key]['closed']:raise ValueError(key)
                examples=[dict(t,market='ETF' if side=='etf' else ('上櫃' if t['symbol'].endswith('.TWO') else '上市')) for t in rows[-3:]]
                ann=defaultdict(list)
                for t in rows:ann[year(t['entry_date'])].append(t)
                annual={y:metric(ann[y],1) for y in YEARS}
                e,lo,hi,r,g,h=policy
                detail=f'{e}｜開盤較前收 {lo:+g}% 至 {hi:+g}%，停損 {r:g}%，目標 {g:g}%，'+(f'持滿 {h} 日後次日開盤退' if h else '未觸價當天收盤退')
                result=dict(key=key,name=label[0],side=side,labels=label[1:],exit_label=detail,policy=policy,
                    annual=annual,examples=examples,audit=dict(audit[key]),selected=False,**periods(rows))
                reasons=assess(result)
                result.update(qualified=not reasons,reasons=reasons)
                results[key]=result
    walk={s:folds(logs,s) for s in ['stock','etf']}
    for group in walk.values():
        for step in group['steps']:
            if step['key']:results[step['key']]['selected']=True
    report=dict(version=4,from_date=dec.CUTS[0],to_date=dec.END,universe=meta['snapshot'],
        stocks=len(symbols),sessions=len(sessions),etf_sessions=len(sessions)-len(gaps),
        results=results,walk=walk)
    (ROOT/'rankings.json').write_text(json.dumps(dec.tidy(report),ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n')
    # The archive is served as a downloadable file, never as quote input.
    csvfile=ROOT/'ranked-trades.csv'
    with gzip.GzipFile(filename=str(csvfile)+'.gz',mode='wb',mtime=0) as out:
        out.write(csvfile.read_bytes())
    csvfile.unlink()
    for side in walk:
        rr=[r for r in results.values() if r['side']==side]
        print(side,'records',sum(r['full']['n'] for r in rr),'frequent',sum(enough(r['full']) for r in rr),
              'positive',sum(positive(r['full']) for r in rr),'pass',[r['key'] for r in rr if r['qualified']])
        for r in sorted((r for r in rr if enough(r['full'])),key=lambda r:-r['full']['win_rate'])[:5]:
            print(side,r['key'],r['full'],r['test'])
if __name__=='__main__':main(sys.argv[1])
