"""Close-only 100-year DJIA scenario study; not OHLC or executable orders."""
from pathlib import Path
from datetime import date
import numpy as np
import pandas as pd
import hashlib,json,math
ROOT=Path(__file__).resolve().parent
START='1925-03-28';END='2025-03-28'
NAMES={'C1':'前低／箱底失守','C2':'M頭頸線跌破','C3':'頭肩頂頸線跌破','C4':'空頭旗形續跌','C5':'破底回抽失敗','C6':'下降高低點續跌','C7':'假突破反轉'}
RULES={
'C1':'前20個收盤分成兩個10日箱體，低點差≤2%、箱高≥3%，收盤首次低於兩段低點。',
'C2':'過去30日兩個峰分隔≥6日，峰差≤2%、頸線距峰≥3%，右峰後首次收破頸線。',
'C3':'過去36日三段峰值，中峰高出雙肩≥2%、肩差≤2%、兩谷低點差≤2%，收破兩谷較低值。',
'C4':'前14至6日高點至5日前下跌≥3%（且≥3倍前14日平均絕對收盤變動）；前4日反彈小於旗桿2/3，今日收破旗底。',
'C5':'前20日低點收破後2至6日內，昨日收盤回到原頸線下1%範圍，今天再次收低並跌回頸線下。',
'C6':'過去兩組10日高點和低點均下降至少1%，今日收盤跌破近期10日低點。',
'C7':'過去1至5日首次收穿前20日高點，今日首次收回突破前高之下。',
}
EXITS={'P1':(1.8,3.5,2),'P2':(3.6,3,4),'P3':(8.5,3.5,8),'P4':(10,4,20)}
ENV={'all':'不限制環境','trend':'收盤在200日線下且200日線較20日前下降','drawdown':'收盤較前252交易日最高收盤下跌至少10%'}
ENTRY={'range':'次收盤在訊號收盤±1.5%','rebound':'次收盤在訊號收盤至+1.5%'}
def flags(prices):
 c=np.asarray(prices,float)
 marks={k:np.zeros(len(c),bool) for k in NAMES}
 env={k:np.zeros(len(c),bool) for k in ENV}
 f=pd.Series(c);ma=f.rolling(200).mean().to_numpy()
 draw=f.shift(1).rolling(252).max().to_numpy()
 for i in range(252,len(c)):
  p=c[i];w=c[i-20:i];a,b=w[:10],w[10:];floor=min(a.min(),b.min());top=max(a.max(),b.max())
  marks['C1'][i]=abs(a.min()/b.min()-1)<=.02 and top/floor-1>=.03 and p<floor and c[i-1]>=floor
  w=c[i-30:i];l=int(w[:15].argmax());r=15+int(w[15:].argmax())
  if r-l>=6:
   n=w[l+1:r].min()
   marks['C2'][i]=abs(w[l]/w[r]-1)<=.02 and min(w[l],w[r])/n-1>=.03 and w[r:].min()>=n and p<n
  w=c[i-36:i];l=int(w[:12].argmax());m=12+int(w[12:24].argmax());r=24+int(w[24:].argmax())
  if m-l>=4 and r-m>=4:
   n1=w[l+1:m].min();n2=w[m+1:r].min();n=min(n1,n2)
   marks['C3'][i]=w[m]/max(w[l],w[r])-1>=.02 and abs(w[l]/w[r]-1)<=.02 and abs(n1/n2-1)<=.02 and min(w[l],w[r])>max(n1,n2) and w[r:].min()>=n and p<n
  b0=c[i-5];pole=c[i-14:i-5].max()-b0;flag=c[i-4:i];atr=np.abs(np.diff(c[i-15:i])).mean()
  marks['C4'][i]=pole/b0>=.03 and pole>=3*atr and c[i-1]>b0 and flag.max()-b0<=2*pole/3 and flag.max()-flag.min()<pole and p<flag.min()
  for d in range(2,7):
   bi=i-d;level=c[bi-20:bi].min()
   if c[bi]<level and level*.99<=c[i-1]<=level*1.01 and p<min(level,c[i-1]) and c[bi+1:i-1].max(initial=-np.inf)<level*.99:
    marks['C5'][i]=True;break
  w=c[i-20:i];a,b=w[:10],w[10:]
  marks['C6'][i]=b.max()<=.99*a.max() and b.min()<=.99*a.min() and p<b.min()
  for d in range(1,6):
   bi=i-d;level=c[bi-20:bi].max()
   if c[bi]>level and c[bi:i].min()>=level and p<level:
    marks['C7'][i]=True;break
  env['all'][i]=True
  env['trend'][i]=p<ma[i] and ma[i]<ma[i-20]
  env['drawdown'][i]=p<=.90*draw[i]
 return marks,env
def run_scenario(data,mask,environment,entrymode,terms,start=START,end=END):
 ds=data.date.to_numpy(dtype='datetime64[D]');p=data.price.to_numpy(float)
 start,end=np.datetime64(start),np.datetime64(end)
 tgt,stop,hold=terms;rows=[];busy=-1
 for i in np.flatnonzero(mask&environment):
  if i<=busy or ds[i]<start or i+1>=len(p) or ds[i+1]>end:continue
  j=i+1;e=p[j];rel=e/p[i]-1
  if not ((0 if entrymode=='rebound' else -.015)-1e-9<=rel<=.015+1e-9):continue
  # Actual observed close is the hypothetical transaction price; no intra-day
  # levels, fabricated open quotes, or close chosen with future information.
  for k in range(j+1,min(j+hold+1,len(p))):
   if ds[k]>end:break
   ret=100*(e-p[k])/e
   if ret<=-stop or ret>=tgt or k==j+hold:
    days=int((ds[k]-ds[j])/np.timedelta64(1,'D'))
    # Hypothetical round-trip friction, lender fee and dividend drag; not actual historical fees.
    net=ret-.70-9*max(days,1)/365
    stress=net-.20
    rows.append(dict(signal_date=str(ds[i]),entry_date=str(ds[j]),exit_date=str(ds[k]),ret=net,stress=stress,gross=ret,entry=e,exit=float(p[k])))
    busy=k;break
 return rows
def metrics(rows):
 n=len(rows)
 if not n:return dict(n=0,wins=0,win=None,mean=None,stress=None,pf=None,days=0,years=0,worst=None)
 v=np.array([r['ret'] for r in rows]);s=np.array([r['stress'] for r in rows]);w=int((v>0).sum());loss=-v[v<0].sum()
 return dict(n=n,wins=w,win=round(100*w/n,4),mean=round(float(v.mean()),5),stress=round(float(s.mean()),5),pf=round(float(v[v>0].sum()/loss),4) if loss else None,days=len({r['entry_date'] for r in rows}),years=len({r['entry_date'][:4] for r in rows}),worst=round(float(v.min()),5))
def subset(rows,a,b):return [r for r in rows if r['signal_date']>=a and r['exit_date']<=b]
def phase(dt,period):
 d=date.fromisoformat(dt);anchor=date(1929,10,1)
 if d<anchor:return '未分期'
 a=((d-anchor).days/365.2425)%period;return ['冬','春','夏','秋'][min(3,int(a/(period/4)))]
def analysis(path):
 raw=path.read_bytes();d=pd.read_csv(path)
 d=pd.DataFrame({'date':pd.to_datetime(d.Date,format='%m/%d/%Y'),'price':pd.to_numeric(d.DJIA)})
 assert not d.date.duplicated().any() and d.date.is_monotonic_increasing and (d.price>0).all()
 assert d.date.min()<pd.Timestamp(START) and d.date.max()>=pd.Timestamp(END)
 d=d[d.date<=END].reset_index(drop=True)
 m,e=flags(d.price)
 results=[];logs={}
 for key in NAMES:
  for en in ENV:
   for mode in ENTRY:
    for ex,terms in EXITS.items():
     id=f'{key}-{en}-{mode}-{ex}';rows=run_scenario(d,m[key],e[en],mode,terms)
     q=dict(id=id,key=key,env=en,entry=mode,exit=ex,full=metrics(rows),train=metrics(subset(rows,START,'1974-12-31')),validation=metrics(subset(rows,'1975-01-01','1999-12-31')),test=metrics(subset(rows,'2000-01-01',END)))
     results.append(q);logs[id]=rows
 def gate(m,n,w=55):return m['n']>=n and m['win']>=w and m['mean']>0 and m['stress']>0 and (m['pf'] or 0)>=1.1
 eligible=[r for r in results if gate(r['train'],45) and gate(r['validation'],25)]
 eligible.sort(key=lambda r:(min(r['train']['win'],r['validation']['win']),min(r['train']['stress'],r['validation']['stress'])),reverse=True)
 for r in results:
  r['qualified']=r in eligible and gate(r['test'],30) and gate(r['full'],100)
 # Nonqualified examples are explicitly descriptive, not selections.
 historical=sorted([r for r in results if r['full']['n']>=30 and r['full']['win']>=55 and r['full']['mean']>0],key=lambda r:(r['full']['win'],r['full']['mean']),reverse=True)
 base=eligible[0] if eligible else (historical[0] if historical else max([r for r in results if r['full']['n']>=30],key=lambda r:r['full']['mean']))
 sensitivity={}
 for period in (45,50,55):
  sensitivity[str(period)]={ph:metrics([r for r in logs[base['id']] if phase(r['signal_date'],period)==ph]) for ph in ('春','夏','秋','冬','未分期')}
 # Rerun each strategy using the phase known from the assumed calendar at
 # signal time. No filtering after exit, no inherited busy periods.
 macro=[]
 dates=d.date.dt.strftime('%Y-%m-%d').to_list()
 for duration in (45,50,55):
  labels=np.array([phase(dt,duration) for dt in dates])
  for ph in ('春','夏','秋','冬'):
   pm=(labels==ph)
   for q in results:
    rr=run_scenario(d,m[q['key']]&pm,e[q['env']],q['entry'],EXITS[q['exit']])
    item=dict(id=q['id'],duration=duration,phase=ph,full=metrics(rr),train=metrics(subset(rr,START,'1974-12-31')),validation=metrics(subset(rr,'1975-01-01','1999-12-31')),test=metrics(subset(rr,'2000-01-01',END)))
    item['qualified']=gate(item['train'],45) and gate(item['validation'],25) and gate(item['test'],30) and gate(item['full'],100)
    macro.append(item)
 robust=sum(all(z['qualified'] for z in macro if z['id']==q['id'] and z['phase']==ph) for q in results for ph in ('春','夏','秋','冬'))
 desc=[q for q in macro if q['full']['n']>=30 and q['full']['win']>=55 and q['full']['mean']>0]
 desc.sort(key=lambda q:(q['full']['win'],q['full']['mean']),reverse=True)
 # Full grids are aggregate results only; no raw prices leave the local dataset.
 import csv
 cols=['id','duration','phase','qualified']+[f'{p}_{k}' for p in ('full','train','validation','test') for k in ('n','win','mean','stress','pf')]
 with (ROOT/'century-phase-grid.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=cols);w.writeheader()
  for q in macro:w.writerow({**{k:q[k] for k in cols[:4]},**{f'{p}_{k}':q[p].get(k) for p in ('full','train','validation','test') for k in ('n','win','mean','stress','pf')}})
 macro_summary=dict(tested=len(macro),qualified=sum(q['qualified'] for q in macro),robust=robust,historicalPositive=len(desc),examples=desc[:5])
 return dict(begin=START,end=END,observations=int(d.date.between(START,END).sum()),sourceSha256=hashlib.sha256(raw).hexdigest(),source='MeasuringWorth DJIA daily closing values, mirror ending 2025-03-28',patterns=NAMES,rules=RULES,filters=ENV,openFilters=ENTRY,exits=EXITS,tested=len(results),qualified=sum(r['qualified'] for r in results),selection=eligible[:10],historical=historical[:10],phaseCandidate=base['id'],phase=sensitivity,macroStudy=macro_summary,results=results),logs
if __name__=='__main__':
 import sys
 if len(sys.argv)>1:
  END=sys.argv[2];START=date.fromisoformat(END).replace(year=date.fromisoformat(END).year-100).isoformat()
  path=Path(sys.argv[1])
 else:path=ROOT/'dow-long.csv'
 r,logs=analysis(path)
 r['source']='MeasuringWorth DJIA daily closing values; original mirror plus verified primary exports' if len(sys.argv)>1 else r['source']
 if (ROOT/'dow-provenance.json').exists() and len(sys.argv)>1:r['provenance']=json.loads((ROOT/'dow-provenance.json').read_text())
 r['bestMean']=sorted([q for q in r['results'] if q['full']['n']>=30],key=lambda q:q['full']['mean'],reverse=True)[:5]
 print('index observations',r['observations'],'tested',r['tested'],'qualified',r['qualified'],'eligible',len(r['selection']),'historical',len(r['historical']))
 for k in ('selection','historical'):
  print(k)
  for q in r[k][:8]:print(q['id'],q['full'],q['train'],q['validation'],q['test'],q['qualified'])
 print('phase',r['phaseCandidate'],r['phase']);print('macro',r['macroStudy'])
 (ROOT/'century.json').write_text(json.dumps(r,ensure_ascii=False,separators=(',',':')),encoding='utf8')
