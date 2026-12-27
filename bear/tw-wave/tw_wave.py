"""Taiwan individual daily OHLC pattern study and latest-close observation list."""
from pathlib import Path
import argparse, json, math, subprocess, tempfile, sys, collections
import numpy as np
import pandas as pd
from datetime import datetime,timezone,timedelta
PATS={'B20':'20日平台跌破','B60':'60日平台跌破','F':'空頭旗形下破','M':'M頭頸線跌破','H':'頭肩頂頸線跌破','T':'下降三角形跌破','R':'破底回抽失敗','W':'下降趨勢續跌'}
RULES={'B20':'收盤跌破前20日最低價，前20日高低幅≥12%。','B60':'收盤跌破前60日最低價，前60日高低幅≥20%。','F':'前段下跌≥8%，反彈回復旗桿15%～65%，收破旗面低點。','M':'前60日兩峰距≥12日、峰差≤4%、頸線深度≥10%，收盤跌破頸線。','H':'前60日三峰，中峰高出兩肩≥4%、兩肩差≤5%、谷差≤5%，收破頸線。','T':'前40日兩段低點相差≤3%、後段高點降低≥5%，收破低點。','R':'前20日支撐破位後2～8日，回測原支撐遇壓再收低。','W':'月線低於季線且下彎，反彈低於月線附近後收破前10日低點。'}
START='2016-12-23'
P=['full','train','validation','test']
def validnum(v):return isinstance(v,(int,float)) and math.isfinite(v) and v>0
def load(p,row,day,repairs,closed):
 r=json.loads(p.read_text())['chart']['result'][0];q=r['indicators']['quote'][0]
 ts=pd.to_datetime(r['timestamp'],unit='s',utc=True).tz_convert('Asia/Taipei').strftime('%Y-%m-%d')
 d=pd.DataFrame({**{k:q[k] for k in ['open','high','low','close','volume']},'date':ts,'adj':r['indicators']['adjclose'][0]['adjclose']})
 d=d[~((d.volume.fillna(0)==0)&d.date.isin(closed))].reset_index(drop=True)
 for dt,values in repairs.get(p.stem,{}).items():
  d.loc[(d.date==dt)&d.volume.fillna(0).eq(0),['open','high','low','close','volume','adj']]=values
 if d.date.duplicated().any() or not d.date.is_monotonic_increasing or d.date.iloc[-1]!=day:return None,'日期不符'
 if not all(validnum(d[k].iloc[-1]) and abs(d[k].iloc[-1]-row[k])<max(.005,row[k]*1e-5) for k in ['open','high','low','close']):return None,'官方開高低收與來源不符'
 d['valid']=d[['open','high','low','close','adj']].apply(pd.to_numeric,errors='coerce').gt(0).all(axis=1)&d.volume.gt(0)&(d.low<=d[['open','close']].min(axis=1))&(d.high>=d[['open','close']].max(axis=1))
 d['div']=0.;d['action']=False
 for key in ['dividends','splits','capitalGains']:
  for ev in r.get('events',{}).get(key,{}).values():
   dt=pd.Timestamp(ev['date'],unit='s',tz='UTC').tz_convert('Asia/Taipei').strftime('%Y-%m-%d')
   if key=='dividends' and validnum(ev.get('amount')):d.loc[d.date==dt,'div']+=ev['amount']
   else:d.loc[d.date==dt,'action']=True
 # Large adjustment without matching corporate event is not a reliably priced trade.
 fac=d.adj/d.close;ratio=fac/fac.shift();d['action']|=(abs(ratio-1)>.004)&(d['div']<=0)
 # Exclude abnormal adjusted return and invalid runs; original data never filled.
 d['valid']&=(d.adj.pct_change(fill_method=None).abs()<=.125)|d.adj.pct_change(fill_method=None).isna()
 if len(d)<140 or not d.valid.iloc[-100:].all():return None,'近100日不連續'
 return d,None
def signals(d):
 c=d.adj;fac=d.adj/d.close;h=d.high*fac;l=d.low*fac;o=d.open*fac
 ma20=c.rolling(20).mean();ma60=c.rolling(60).mean()
 env=(c<ma60)&(ma20<ma60)&(ma60<ma60.shift(10))
 low20=l.shift(1).rolling(20).min();high20=h.shift(1).rolling(20).max()
 low60=l.shift(1).rolling(60).min();high60=h.shift(1).rolling(60).max()
 low10=l.shift(1).rolling(10).min()
 flaglow=l.shift(1).rolling(5).min();flaghigh=h.shift(1).rolling(5).max()
 polehigh=h.shift(8).rolling(18).max();base=l.shift(6).rolling(3).min();pole=polehigh-base
 bearish=c<o
 a={'B20':(c<low20)&(high20/low20>=1.12),'B60':(c<low60)&(high60/low60>=1.20),
 'F':(pole/base>=.08)&(flaghigh-base>=pole*.15)&(flaghigh-base<=pole*.65)&(c<flaglow)&bearish,
 'W':env&(ma20<ma20.shift(5))&(h.shift(1).rolling(5).max()<ma20*1.05)&(c<low10)&bearish}
 levels={'B20':low20,'B60':low60,'F':flaglow,'W':low10}
 al=l.shift(21).rolling(20).min();bl=l.shift(1).rolling(20).min();ah=h.shift(21).rolling(20).max();bh=h.shift(1).rolling(20).max()
 floor=np.minimum(al,bl);a['T']=(abs(al/bl-1)<=.03)&(bh<=.95*ah)&(ah/floor>=1.12)&(c<floor);levels['T']=floor
 a['R']=pd.Series(False,index=d.index);levels['R']=pd.Series(np.nan,index=d.index)
 for k in range(2,9):
  level=low20.shift(k)
  ok=(c.shift(k)<level)&(h.shift(1)>=level*.98)&(h.shift(1)<=level*1.03)&(c<level)&(c<c.shift(1))&bearish
  a['R']|=ok;levels['R']=levels['R'].where(~ok,level)
 for k in ['M','H']:
  a[k]=pd.Series(False,index=d.index);levels[k]=pd.Series(np.nan,index=d.index)
 # Explicit actual highs/lows for multi-peak shapes; all windows precede signal.
 H=h.to_numpy();L=l.to_numpy();C=c.to_numpy()
 for i in range(60,len(d)):
  w=H[i-60:i];z=L[i-60:i]
  if not np.isfinite(w).all() or not np.isfinite(z).all():continue
  x=int(w[:30].argmax());y=30+int(w[30:].argmax())
  if y-x>=12:
   n=z[x+1:y].min()
   if n>0 and abs(w[x]/w[y]-1)<=.04 and min(w[x],w[y])/n>=1.10 and z[y:].min()>=n*.99:
    levels['M'].iat[i]=n;a['M'].iat[i]=C[i]<n
  x=int(w[:20].argmax());y=20+int(w[20:40].argmax());v=40+int(w[40:].argmax())
  if y-x>=7 and v-y>=7:
   n1=z[x+1:y].min();n2=z[y+1:v].min();n=min(n1,n2)
   if n>0 and w[y]>=1.04*max(w[x],w[v]) and abs(w[x]/w[v]-1)<=.05 and abs(n1/n2-1)<=.05 and min(w[x],w[v])/n>=1.10 and z[v:].min()>=n*.99:
    levels['H'].iat[i]=n;a['H'].iat[i]=C[i]<n
 # liquidity measured with preceding 20 sessions only, no use of future volume.
 # Use split-normalized nominal turnover; recent official filter separately checked.
 liquid=(d.close*d.volume).shift(1).rolling(20).mean()>=20e6
 ok=d.valid.rolling(100).sum().eq(100)&liquid
 mask=np.zeros(len(d),dtype=int)
 for i,k in enumerate(PATS):mask|=(a[k].fillna(False)&ok).to_numpy(dtype=int)<<i
 return mask,env.fillna(False).to_numpy(bool),levels,fac
def metrics(r,p):
 n=int(r[p+'_n']);w=int(r[p+'_wins'])
 return dict(n=n,wins=w,win_rate=round(100*w/n,5) if n else None,mean_ret=round(r[p+'_sum']/n,5) if n else None,stress=round(r[p+'_stress']/n,5) if n else None,pf=round(r[p+'_pos']/r[p+'_neg'],4) if r[p+'_neg']>0 else None)
def tick(x,up=False):
 t=.01 if x<10 else .05 if x<50 else .1 if x<100 else .5 if x<500 else 1 if x<1000 else 5
 return round((math.ceil(x/t-1e-9) if up else math.floor(x/t+1e-9))*t,2)
def plan(ref,tgt,stop,hold,level):
 lo=tick(ref*.985,True);hi=tick(ref*1.015,False);entry=tick(ref);target=tick(ref*(1-tgt/100),True);loss=tick(ref*(1+stop/100),False)
 if not 0<target<lo<=entry<=hi<loss:return None
 def net(e,x,days):
  return 100*(e-x)/e-(.1425+.05)*(1+x/e)-.3-6*days/365
 return dict(lo=lo,hi=hi,entry=entry,target=target,stop=loss,level=round(level,2),hold=int(hold),gain=round(net(lo,target,hold*7/5),4),gainTop=round(net(hi,target,hold*7/5),4),risk=round(net(lo,loss,hold*7/5),4),riskTop=round(net(hi,loss,hold*7/5),4),grossTarget=int(tgt),stopPct=int(stop))
def study(latest,raw,out):
 x=json.load(open(latest));day=x['meta']['officialDataDate']; rows={r['code']:r for r in x['stocks'] if r.get('priceVerified') and r.get('dataFresh') and r.get('date')==day and r.get('liquidityOk') and r.get('market') in ('上市','上櫃')}
 disabled=collections.Counter();data={};repairfile=raw.parent/'repairs.json';repairdata=json.loads(repairfile.read_text()) if repairfile.exists() else {};repairs=repairdata.get('bars',repairdata);closed=repairdata.get('closedDates',['2016-07-08','2016-09-27','2016-09-28','2026-10-23'])
 for code,r in rows.items():
  p=raw/(code+('.TW' if r['market']=='上市' else '.TWO')+'.json')
  if not p.exists():disabled['下載未完成']+=1;continue
  try:
   d,why=load(p,r,day,repairs,closed)
   if d is None:disabled[why]+=1;continue
   mask,env,levels,fac=signals(d);data[code]=(d,mask,env,levels,fac)
  except Exception as e:disabled['格式錯誤']+=1;print(code,str(e)[:100],flush=True)
 if len(data)<max(20,.90*len(rows)):raise ValueError(f'insufficient verified coverage {len(data)}/{len(rows)}: {disabled}')
 print('verified',len(data),'excluded',dict(disabled),flush=True)
 with tempfile.TemporaryDirectory() as tmp:
  tmp=Path(tmp);inp=tmp/'input';res=tmp/'results.csv';runner=tmp/'engine'
  with inp.open('w') as f:
   f.write(f'{len(data)} {len(PATS)}\n')
   for code,(d,mask,env,levels,fac) in data.items():
    daynum=(pd.to_datetime(d.date)-pd.Timestamp('2000-01-01')).dt.days
    period=np.where(d.date<START,0,np.where(d.date<'2023-01-01',1,np.where(d.date<'2025-01-01',2,3)))
    f.write(f'{code} {len(d)}\n')
    values=np.column_stack([daynum,period,d.valid,env,mask,d.action,d.open,d.high,d.low,d.close,d.adj,d['div'],d.close*d.volume])
    np.savetxt(f,np.nan_to_num(values.astype(float),nan=0,posinf=0,neginf=0),fmt=['%d']*6+['%.8g']*7)
  subprocess.run(['g++','-std=c++17','-O3',str(Path(__file__).with_suffix('.cpp')),'-o',str(runner)],check=True)
  subprocess.run([str(runner),str(inp),str(res)],check=True)
  g=pd.read_csv(res,dtype={'code':str})
 ids=['pattern','env','target','stop','hold']
 a=g.groupby(ids,as_index=False).sum(numeric_only=True)
 for p in P:
  a[p+'_win']=100*a[p+'_wins']/a[p+'_n'].replace(0,np.nan);a[p+'_mean']=a[p+'_sum']/a[p+'_n'].replace(0,np.nan);a[p+'_stressmean']=a[p+'_stress']/a[p+'_n'].replace(0,np.nan);a[p+'_pf']=a[p+'_pos']/a[p+'_neg'].replace(0,np.nan)
 strict=np.ones(len(a),bool)
 for p,n in zip(P,[100,40,25,30]):
  strict&=(a[p+'_n']>=n)&(a[p+'_win']>=60)&(a[p+'_mean']>=10)&(a[p+'_stressmean']>0)&(a[p+'_pf']>=2)
 a['qualified']=strict
 # Rank exclusively by train/validation (test shown separately). No retrospective claim.
 a['researchScore']=np.minimum(a.train_mean,a.validation_mean);a['researchWin']=np.minimum(a.train_win,a.validation_win)
 a['researchReady']=(a.train_n>=40)&(a.validation_n>=25)&(a.train_mean>0)&(a.validation_mean>0)&(a.train_stressmean>0)&(a.validation_stressmean>0)
 def summary(r):
  return dict(key=list(PATS)[int(r.pattern)],name=list(PATS.values())[int(r.pattern)],env=int(r.env),target=int(r.target),stop=int(r.stop),hold=int(r.hold),qualified=bool(r.qualified),researchReady=bool(r.researchReady),**{p:metrics(r,p) for p in P})
 # choose one profile per pattern & environment, preference strict gates then training validation payoff.
 top=a.sort_values(['qualified','researchReady','researchScore','researchWin','train_n'],ascending=False).groupby(['pattern','env']).head(1)
 profiles={(int(r.pattern),int(r.env)):r for _,r in top.iterrows()}
 candidates=[]
 for code,(d,mask,env,levels,fac) in data.items():
  ref=float(d.close.iloc[-1]);r=rows[code]
  hits=[k for k in range(len(PATS)) if mask[-1]&(1<<k)]
  for k in hits:
   for e in [0,1]:
    if e and not env[-1]:continue
    model=profiles[(k,e)];key=list(PATS)[k]
    lev=float(levels[key].iloc[-1]/fac.iloc[-1])
    if not validnum(lev):continue
    pl=plan(ref,int(model.target),int(model.stop),int(model.hold),lev)
    if not pl:continue
    pl['key']=key
    sub=g[(g.code==code)&(g.pattern==k)&(g.env==e)&(g.target==model.target)&(g.stop==model.stop)&(g.hold==model.hold)]
    if len(sub)!=1:continue
    sr=sub.iloc[0];stat=metrics(sr,'full');stat['test']=metrics(sr,'test')
    pl['rule']=PATS[key]
    # Current chart uses adjusted signal units, anchored to today's exact official close.
    chart=[]
    for _,b in d.tail(100).iterrows():
     fac0=b.adj/b.close/(d.adj.iloc[-1]/ref)
     chart.append([b.date,*[round(float(b[q])*fac0,4) for q in ['open','high','low','close']]])
    candidates.append(dict(code=code,name=r['name'],market=r['market'],close=ref,change=r.get('changePct'),pattern=PATS[key],plan=pl,bars=chart,stats=stat,model=summary(model),status='validated' if model.qualified else 'watch',rule=RULES[key]))
 # One best research profile per stock, priority for proven model, positive per-stock data then sample/metrics.
 def sortkey(r):
  s=r['stats'];m=r['model'];return (r['status']=='validated',m['researchReady'],s['n']>=5 and (s['mean_ret'] or -999)>0,s['n']>=5,s['win_rate'] if s['win_rate'] is not None else -1,s['mean_ret'] if s['mean_ret'] is not None else -999,r['plan']['gain'])
 candidates.sort(key=sortkey,reverse=True)
 unique={};[unique.setdefault(r['code'],r) for r in candidates];candidates=list(unique.values())
 tested=a[a.full_n>=100];both=(a.full_n>=100)&(a.full_win>=60)&(a.full_mean>=10)
 comparison=a.sort_values(['researchReady','researchScore','researchWin'],ascending=False).head(8)
 complete=sum(d.date.iloc[0]<=START for d,*_ in data.values())
 report=dict(version=2,date=day,from_date=START,to_date=day,universe=len(rows),counts=dict(checked=len(data),fullTenYear=complete,repairs=sum(len(v) for v in repairs.values()),missingBars=int(sum((~d.valid).sum() for d,*_ in data.values())),positive=int(sum(r['stats']['n']>=5 and r['stats']['mean_ret']>0 for r in candidates)),shown=len(candidates),validated=sum(r['status']=='validated' for r in candidates),excluded=dict(disabled)),models=len(a),qualified=int(a.qualified.sum()),fullBoth=int(both.sum()),description='目前流動性股票池，非完整歷史上市母體；使用日OHLC、股息與公司行動資料。',rows=candidates,research=[summary(r) for _,r in comparison.iterrows()],bestMean=[summary(r) for _,r in tested.sort_values('full_mean',ascending=False).head(2).iterrows()],rules=RULES,source='Yahoo Finance chart; latest official OHLC matched against main scanner',observations=int(sum(d.valid.sum() for d,*_ in data.values())))
 out.mkdir(parents=True,exist_ok=True)
 (out/'tw-wave.json').write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(',',':'),default=lambda v:v.item()),encoding='utf8')
 a.to_csv(out/'tw-wave-grid.csv',index=False,float_format='%.6f')
 print('DONE',report['counts'],report['models'],report['qualified'],flush=True)
 for r in candidates[:15]:print(r['code'],r['name'],r['pattern'],r['plan']['grossTarget'],r['stats']['n'],r['stats']['win_rate'],r['stats']['mean_ret'],'model',r['model']['full'],flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('latest',type=Path);p.add_argument('raw',type=Path);p.add_argument('out',type=Path);a=p.parse_args();study(a.latest,a.raw,a.out)
