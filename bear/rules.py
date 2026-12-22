"""Pre-specified Taiwan short-side families. The same functions serve historical and EOD screens.
All rolling calculations are backward-looking. A passed close is never a fill.
"""
import math
import numpy as np
import pandas as pd
from simulator import size

STOCK={
 "S0":"原五燈・放量破位後反抽",
 "S1":"破底回抽・量縮轉弱",
 "S2":"下彎月線・反彈遇壓",
 "S3":"前高假突破・收盤反轉",
 "S4":"波段急漲・爆量長上影",
 "S5":"跌破平台・相對弱勢",
 "S6":"前高假突破・短線對照",
}
ETF={
 "E0":"原反一・破底反抽",
 "E1":"反一・跌破月線",
 "E2":"反一・空頭反彈失敗",
 "E3":"反一・跌破十日低",
 "E4":"反一・高檔假突破",
 "E5":"反一・月線下轉弱",
 "E6":"反一・短線對照",
}
# The exploratory last variant on each side relaxes the ratio, never eligible for publication as a signal.
RULES={**STOCK,**ETF}
def lag(x,n=1):
    z=np.full(len(x),np.nan)
    z[n:]=x[:-n]
    return z

def roll(a,n,how='mean'):
    return getattr(pd.Series(a,copy=False).rolling(n),how)().to_numpy()

def wilder(a):
    vals=np.asarray(a,float)
    x=np.flatnonzero(np.isfinite(vals))
    if not len(x) or x[0]+14>len(vals):return np.full(len(vals),np.nan)
    k=x[0]+13
    b=vals.copy()
    b[:k]=np.nan
    b[k]=vals[k-13:k+1].mean()
    return pd.Series(b).ewm(alpha=1/14,adjust=False).mean().to_numpy()

def tick(v,etf=False,up=True):
    if etf:step=.01 if v<50 else .05
    else:step=.01 if v<10 else .05 if v<50 else .1 if v<100 else .5 if v<500 else 1 if v<1000 else 5
    return round((math.ceil(v/step-1e-7) if up else math.floor(v/step+1e-7))*step,2)

def prices(c,stop,target,hold,etf=False,rr=2,legacy=False):
    stop=tick(stop,etf,not etf)
    target=tick(target,etf,etf)
    if not etf and not .01-1e-8 <= stop/c-1 <= .04+1e-8:return None
    amount=size(c,stop,target,etf=etf)
    if not amount["lots"] or amount["rr"]<rr:return None
    lo=tick(c*.99,etf,True)
    hi=tick(c*1.01,etf,False)
    if not etf:
        lo=max(lo,tick(stop/1.04,False,True))
        hi=min(hi,tick(stop/1.01,False,False))
    # Shrink the open range to prices with enough lots and actual net R/R.
    def ok(x):
        a=size(x,stop,target,etf=etf)
        return a["lots"] and a["rr"]>=rr
    while lo<=hi and not ok(lo):lo=tick(lo+.0001,etf,True)
    while hi>=lo and not ok(hi):hi=tick(hi-.0001,etf,False)
    if hi<lo:return None
    return dict(lo=lo,hi=hi,stop=stop,target=target,hold=hold,min_rr=rr,rr=round(amount['rr'],3))

def bench(q):
    # Dates MUST be in actual TWSE session order. Price index, not total return.
    x=q["close"].to_numpy(float)
    a,b=roll(x,5),roll(x,20)
    prev=lag(x);lo=lag(roll(x,20,'min'))
    weak=(x<a)&(a<b)&(b<lag(b))
    j=np.full(len(x),np.nan);base=j.copy()
    for d in range(5,1,-1):
        broke=lag(x,d)<lag(lo,d)
        j[broke]=d
        base[broke]=lag(lo,d)[broke]
    bounce=np.zeros(len(x),bool)
    for d in range(2,6):
        bounce |= (j==d)&(lag(roll(x,d-1,"max"))>=lag(x,d)*1.006)&(roll(x,d,"max")<base)&(x<prev)
    return pd.DataFrame(dict(x=x,a=a,b=b,weak=weak,rebound=bounce,level=base,
        lower=(x<b)&(x<a),slope=b<lag(b),under=x<b,ret=x/prev-1,down=x<prev,
        cross=(x<b)&(prev>=lag(b)),low10=x<lag(roll(x,10,"min")),
        fail=(lag(x)>=lag(a))&(x<a),top=(prev>=lag(roll(x,20,"max"))*.99)&(x<prev*.993),
        prev=prev),index=q.date)

def aligned(f,m):
    b=m.reindex(f.date)
    return {k:b[k].to_numpy(float) if k in ('x','a','b','level','ret','prev') else b[k].eq(True).to_numpy(bool)
            for k in b.columns}

def stock_signals(f,m,first,*,screen=False):
    # price levels on dividend-adjusted scale; orders in that day's nominal TWD
    def vec(k):return f[k].to_numpy(float)
    c=vec('adjclose');raw=vec('raw_close');scale=c/vec('close')
    h=vec('high')*scale;l=vec('low')*scale;o=vec('open')*scale
    v=vec('volume');d=vec('session');val=raw*vec('raw_volume')
    last=lag(c);vr=v/lag(roll(v,20));ret=c/last-1
    x,y,z=roll(c,20),roll(c,60),roll(c,240)
    up=h-lag(h);dn=lag(l)-l
    tr=wilder(np.maximum.reduce([h-l,h-last,last-l]))
    p=wilder(np.where(np.isnan(up),np.nan,np.where((up>dn)&(up>0),up,0)))
    n=wilder(np.where(np.isnan(dn),np.nan,np.where((dn>up)&(dn>0),dn,0)))
    with np.errstate(divide='ignore',invalid='ignore'):
        plus=100*p/tr;minus=100*n/tr;adx=wilder(100*np.abs(p-n)/(p+n))
    b=aligned(f,m)
    # Reject discontinuous windows and suspicious corporate actions.
    ok=(np.arange(len(c))>=first)&(d-lag(d,109)==109)&(h>l)&(b['x']>0)
    ok &= roll(((abs(ret)>.11)|(vec("splits")>0)).astype(float),110,"max")==0
    ok &= (val>=5e7)&(lag(roll(val,20))>=3e7)
    clean240=(d-lag(d,239)==239)&(roll((vec("splits")>0).astype(float),240,"max")==0)
    longterm=(c<x)&(x<y)&(y<z)&(c>=x*.85)&(c>=y*.70)&clean240
    dmi=(adx>=25)&(minus>plus)
    flags=ok&b['weak']&longterm&dmi
    out={k:[] for k in STOCK}
    if not screen and flags.any():
        import strict
        tmp=f.assign(adjma20=x,adjma60=y,adjma240=z,adx=adx,plus=plus,minus=minus)
        out["S0"]=strict.stock(tmp,flags)
    audit=dict(liquid=int(ok.sum()),market=int((ok&b['weak']).sum()),trend=int((ok&b['weak']&longterm).sum()),
               dmi=int(flags.sum()),old=int(len(out['S0'])))
    # Four setup lights followed by a separate executable net reward/risk light.
    down=(c<o)&(ret<0)&(ret>-.045)
    lose=(minus>plus)&(adx>=18)
    prior=lag(roll(l,20,'min'));peak=lag(roll(h,20,'max'))
    base=np.full(len(c),np.nan);retest=np.zeros(len(c),bool)
    for k in range(8,0,-1):
        mask=(lag(c,k)<lag(prior,k))&(lag(vr,k)>=1.3)
        base[mask]=lag(prior,k)[mask]
        retest[mask]=((roll(c,k,'max')<base)&(roll(h,k,'max')>=base*.985)&(c>=base*.96))[mask]
    ceiling=(h>=.99*x)&(c<x)&(c>=x*.96)
    failed=(h>=peak)&(c<peak)&(c>=peak*.96)
    prev5=lag(roll(h,5,"max"));closeLow=(c-l)<=.35*(h-l)
    noChase=(c>=x*.88)&(c>=y*.78)
    # Each family uses its own price context and market filter; no threshold search on holdout.
    filters={
       "S1":(b["under"],(c<x)&(x<y)&noChase,lose,(vr>=.4)&(vr<=1.3),down&retest,base),
       "S2":(b["lower"],(c<y)&(x<lag(x,5))&noChase,lose,(vr>=.5)&(vr<=1.5),down&ceiling,x),
       "S3":(b["down"],(x>y)&(c>x),closeLow,vr>=1.3,down&failed,peak),
       "S4":(b["down"],(c>=1.08*x)&(c>=1.15*lag(c,20)),closeLow,vr>=1.7,
              (h>=prev5)&(h>=1.025*c)&(c<o)&(ret>-.045),prev5),
       "S5":(b["lower"],(c<x)&(x<y)&noChase,(ret<b["ret"]-.01)&lose,vr>=1.5,
              down&(c<prior)&(c>=prior*.975),prior),
    }
    filters['S6']=filters['S3']
    latest={}
    for key,(market,t1,t2,t3,t4,level) in filters.items():
        passed=ok&market&t1&t2&t3&t4
        candidates=np.flatnonzero(passed)
        if screen:
            candidates=[len(c)-1] if ok[-1] else []
        for i in candidates:
            C=raw[i]
            # structural invalidation above the signal high / original resistance
            ceiling_i=max(h[i],level[i]) if np.isfinite(level[i]) else h[i]
            risk=max(.016,ceiling_i*1.004/c[i]-1)
            gain=.055 if key=='S6' else min(.15,max(.08,2.25*risk+.028))
            plan=prices(C,C*(1+risk),C*(1-gain),5 if key in ("S3","S4","S6") else 10,False,
                        1.1 if key=="S6" else 2)
            if plan and passed[i]:out[key].append(dict(i=int(i),**plan))
            if screen:
                latest[key]=dict(flags=list(map(bool,[t1[i],t2[i],t3[i],t4[i],plan is not None])),
                    market=bool(market[i]),plan=plan,watch=round(level[i]*C/c[i],2) if np.isfinite(level[i]) else None,
                    vr=round(vr[i],2),adx=round(adx[i],2) if np.isfinite(adx[i]) else None)
    return out,audit,latest

def etf_signals(f,m,first,*,screen=False):
    b=aligned(f,m)
    q=f["close"].to_numpy(float)
    raw=f.raw_close.to_numpy(float)
    d=f.session.to_numpy(float)
    val=raw*f.raw_volume.to_numpy(float)
    c5=roll(q,5);c20=roll(q,20)
    liquid=lag(roll(val,20))>=3e7
    ok=(np.arange(len(q))>=first)&(d-lag(d,25)==25)&(f.high.to_numpy()>f.low.to_numpy())&liquid
    strong=(q>c5)&(q>c20)
    x=b["x"];a=b["a"];y=b["b"]
    noChase=(b["ret"]>-.03)&(x>=y*.93)
    rising=(q>lag(q))&(q>c5)
    filters={
      "E0":(b["weak"],b["rebound"],(x>=b['level']*.97)&(x<b['level'])&(b['ret']>-.03),strong),
      "E1":(b["under"],b["cross"],noChase,rising),
      "E2":(b["under"],b["fail"]&b["down"],noChase,strong),
      "E3":(b["lower"],b["low10"],noChase,strong),
      "E4":(x>y,b["top"],noChase,rising),
      "E5":(b["under"],b["down"]&b["slope"],noChase,rising),
    }
    filters['E6']=filters['E5']
    out={k:[] for k in ETF};latest={}
    for key,tests in filters.items():
        passed=ok & np.logical_and.reduce(tests)
        for i in ([len(q)-1] if screen else np.flatnonzero(passed)):
            c=raw[i]
            st,tg,hold,rr=(.025,.075,5,2) if key=="E0" else ((.02,.035,4,1.1) if key=="E6" else (.018,.055,5,2))
            plan=prices(c,c*(1-st),c*(1+tg),hold,True,rr)
            if plan and passed[i]:out[key].append(dict(i=int(i),**plan))
            if screen:
                latest[key]=dict(flags=[bool(v[i]) for v in tests]+[bool(plan and ok[i])],market=bool(tests[0][i]),
                                 plan=plan,watch=round(float(y[i]),2))
    return out,{},latest
