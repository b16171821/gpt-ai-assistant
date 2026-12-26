"""Taiwan ten-year retrospective optimization, using archived simulated transactions.
Run: python bear/optimize_report.py (from any folder, existing bear archives required).
No outcome-dependent filter; do not interpret retrospective splits as fresh holdouts.
"""
from pathlib import Path
import math,hashlib,json
import numpy as np
import pandas as pd
from replay_shapes import run,PROFILES
ROOT=Path(__file__).resolve().parent
FILES=['ranked','regime','shape','short']
FILTERS={
'base':('原條件',lambda a:np.ones(len(a),bool)),
'upperHalf':('開盤在原區間上半部',lambda a:a.rel>=.5),
'upperThird':('開盤在原區間上三分之一',lambda a:a.rel>=2/3),
'lowerHalf':('開盤在原區間下半部',lambda a:a.rel<=.5),
'lowerThird':('開盤在原區間下三分之一',lambda a:a.rel<=1/3),
'middle':('開盤在原區間中間三分之一（含邊界）',lambda a:(a.rel>=1/3)&(a.rel<=2/3)),
'rr1':('原淨風報比≥1',lambda a:a.rr>=1),
'rr1_5':('原淨風報比≥1.5',lambda a:a.rr>=1.5),
'rr2':('原淨風報比≥2',lambda a:a.rr>=2),
'rr3':('原淨風報比≥3',lambda a:a.rr>=3),
'upperRisk4':('區間上半部，價格停損距離≤4%',lambda a:(a.rel>=.5)&(a.risk<=4)),
'upperRR1':('區間上半部，原淨風報比≥1',lambda a:(a.rel>=.5)&(a.rr>=1)),
'upperRR2':('區間上半部，原淨風報比≥2',lambda a:(a.rel>=.5)&(a.rr>=2)),
'risk2':('價格停損距離≤2%',lambda a:a.risk<=2),
'risk4':('價格停損距離≤4%',lambda a:a.risk<=4),
'goal3':('原目標毛跌幅≥3%',lambda a:a.goal>=3),
'goal5':('原目標毛跌幅≥5%',lambda a:a.goal>=5),
'goal10':('原目標毛跌幅≥10%',lambda a:a.goal>=10),
'price20':('開盤價≥20元',lambda a:a.entry>=20),
'price50':('開盤價≥50元',lambda a:a.entry>=50)}
NAMES={'D1':'前高假突破','D2':'箱底破位','D3':'反彈遇壓','D4':'一底比一底低'}
PERIODS={'train':('2016-12-23','2022-12-22'),'validation':('2022-12-23','2024-12-22'),'test':('2024-12-23','2026-12-22')}
def stats(d):
 n=len(d)
 if not n:return dict(n=0,wins=0,win=None,mean=None,stress=None,pf=None,days=0,years=0,positiveYears=0,dayMean=None,wilson=None,worst=None)
 wins=int((d.net>0).sum());p=wins/n;z=1.95996398454;den=1+z*z/n
 net=d.net;loss=-net[net<0].sum()
 years=d.groupby(d.signal_date.str[:4].astype(int)+(d.signal_date.str[5:]>='12-23').astype(int)).ret.mean()
 return dict(n=n,wins=wins,win=round(100*p,4),mean=round(float(d.ret.mean()),5),stress=round(float(d.stress.mean()),5),pf=round(float(net[net>0].sum()/loss),4) if loss else None,days=int(d.entry_date.nunique()),years=int(len(years)),positiveYears=int((years>0).sum()),dayMean=round(float(d.groupby('entry_date').ret.mean().mean()),5),wilson=round(100*((p+z*z/(2*n)-z*math.sqrt(p*(1-p)/n+z*z/(4*n*n)))/den),4),worst=round(float(d.ret.min()),5))
def periods(d):
 return dict(full=stats(d),**{k:stats(d[(d.signal_date>=a)&(d.exit_date<=b)]) for k,(a,b) in PERIODS.items()})
def pass_period(m,n,w=55):
 return m['n']>=n and m['days']>=math.ceil(n*.6) and m['win']>=w and min(m['mean'],m['stress'],m['dayMean'])>0 and (m['pf'] or 0)>=1.1
def qualify(r):
 return all(pass_period(r[k],n) for k,n in [('full',100),('train',40),('validation',20),('test',30)]) and r['full']['positiveYears']>=7
def read_source(source):
 a=pd.read_csv(ROOT/(source+'-trades.csv.gz'));a=a[a['策略'].str.startswith(('A','M','D'))].copy()
 d=a.rename(columns={'策略':'key','代號':'symbol','訊號':'signal_date','進場日':'entry_date','退出日':'exit_date','進場':'entry','下緣':'lo','上緣':'hi','停損':'stop','目標':'target','張數':'lots','淨額':'net','淨報酬百分點':'ret','淨風報比':'rr'})
 d['stress']=d.ret-200*d['滑價']/(d.lots*1000*d.entry)
 d['rel']=(d.entry-d.lo)/(d.hi-d.lo);d['risk']=(d.stop-d.entry)/d.entry*100;d['goal']=(d.entry-d.target)/d.entry*100;d['source']=source
 assert (d.entry_date>d.signal_date).all() and (d.exit_date>=d.entry_date).all()
 return d
def source_description(src,key,meta):
 if src=='shape':k=key.split('-')[0];r=meta['shape'][k];return r['name'],r['rule'],'原型態目標／停損；'+key.split('-')[1]+' 淨風報比門檻'
 if src=='short':return NAMES[key],'原D1-D4逐筆模擬訊號','原目標與停損；最多7交易日'
 d=meta[src][key];return d['name'],'；'.join(d['labels']),d['exit_label']
def build():
 meta={'ranked':json.loads((ROOT/'rankings.json').read_text())['results'],'regime':json.loads((ROOT/'regime.json').read_text())['results'],'shape':json.loads((ROOT/'shapes.json').read_text())['results']}
 allrows=[];results=[];sources={}
 for source in FILES:
  data=read_source(source);allrows.append(data)
  sources[source]=dict(n=len(data),variants=int(data.key.nunique()),sha256=hashlib.sha256((ROOT/(source+'-trades.csv.gz')).read_bytes()).hexdigest())
  for key,d in data.groupby('key'):
   for f,(label,fn) in FILTERS.items():
    m=periods(d.loc[fn(d)]);results.append(dict(id=f'{source}:{key}:{f}',source=source,key=key,filter=f,filterLabel=label,**m))
 rows,meta_replay=run();dr=pd.DataFrame(rows)
 for (key,profile),d in dr.groupby(['key','profile']):
  for f,label,mask in [('base','原進場樣本',np.ones(len(d),bool)),('floor','開盤不低於訊號收盤',d.entry>=d.reference),('upper','開盤在原區間上半部',(d.entry-d.lo)>=(d.hi-d.lo)/2)]:
   results.append(dict(id=f'replay:{key}:{profile}:{f}',source='replay',key=key,profile=profile,filter=f,filterLabel=label,**periods(d.loc[mask])))
 for r in results:
  r['qualified']=qualify(r)
  r['selectedOnEarlier']=pass_period(r['train'],40) and pass_period(r['validation'],20)
 def expanded(r):
  if r['source']=='replay':
   q=meta['shape'][r['key']];name,rule=q['name'],q['rule'];p=PROFILES[r['profile']]
   exit='原出場規則' if p[0] is None else f'目標最多跌幅{p[0]}%，停損距離最多{p[1] if p[1] else "原"}%，最多{p[2]}日（與原價位取較近）'
  else:name,rule,exit=source_description(r['source'],r['key'],meta)
  return dict(r,name=name,rule=rule,exitLabel=exit)
 qualified=sorted([r for r in results if r['qualified']],key=lambda x:min(x['train']['win'],x['validation']['win']),reverse=True)
 high=[r for r in results if r['full']['n']>=50 and r['full']['win']>=55 and r['full']['mean']>0]
 high.sort(key=lambda r:(r['full']['win'],r['full']['mean']),reverse=True)
 high_unique={}
 for r in high:high_unique.setdefault((r['source'],r['key']),r)
 durable=[r for r in results if r['full']['n']>=50 and all(r[k]['n']>=n and r[k]['win']>=50 and r[k]['stress']>0 and r[k]['mean']>0 for k,n in [('train',25),('validation',10),('test',10)])]
 durable.sort(key=lambda r:(min(r['train']['stress'],r['validation']['stress']),r['train']['win']),reverse=True)
 durable_unique={}
 for r in durable:durable_unique.setdefault((r['source'],r['key']),r)
 baselines=[r for r in results if r['source']=='replay' and r['filter']=='base' and r['profile']=='原始出場']
 replay_best=[]
 for key in meta['shape']:
  if key.startswith('M'):
   v=[r for r in results if r['source']=='replay' and r['filter']=='base' and r['key']==key]
   if v:replay_best.append(expanded(max(v,key=lambda x:x['full']['mean'])))
 all_data=pd.concat(allrows,ignore_index=True)
 assert len(all_data)==sum(x['n'] for x in sources.values())
 all_data_unique=all_data[['symbol','signal_date','entry_date']].drop_duplicates().shape[0]
 report=dict(version=1,start='2016-12-23',end='2026-12-22',stocks=1883,sessions=2435,records=len(all_data),uniqueOpportunities=all_data_unique,sources=sources,combos=len(results),archiveCombos=len(results)-len([x for x in results if x['source']=='replay']),replayCombos=len([x for x in results if x['source']=='replay']),replay=meta_replay,qualified=len(qualified),preselected=sum(r['selectedOnEarlier'] for r in results),eligible=[expanded(r) for r in qualified],highHistorical=[expanded(r) for r in list(high_unique.values())[:6]],durable=[expanded(r) for r in list(durable_unique.values())[:5]],baseline=[expanded(r) for r in baselines],replayBest=replay_best,periods=PERIODS)
 return report,results
if __name__=='__main__':
 j,r=build()
 print('summary', {k:j[k] for k in ('records','uniqueOpportunities','combos','archiveCombos','replayCombos','qualified','preselected')})
 for key in ('highHistorical','durable','eligible','replayBest'):
  print(key)
  for q in j[key]:print(q['id'],q['full'],q['train'],q['validation'],q['test'])
 (ROOT/'optimization.json').write_text(json.dumps(j,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 # Full audit stays locally reproducible—not required for daily scanner.
 (ROOT/'optimization-all.json').write_text(json.dumps(r,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 import csv
 columns=['id','source','key','filter','profile','qualified']+[f'{k}_{a}' for k in ('full','train','validation','test') for a in ('n','win','mean','stress','pf','days')]
 with (ROOT/'optimization-grid.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=columns);w.writeheader()
  for q in r:
   w.writerow({**{k:q.get(k) for k in columns[:6]},**{f'{k}_{a}':q[k].get(a) for k in ('full','train','validation','test') for a in ('n','win','mean','stress','pf','days')}})
