"""Reproducible no-leverage, close-to-next-close century downswing research."""
from pathlib import Path
import sys, json, hashlib, subprocess, tempfile, itertools
from datetime import date
import numpy as np
import pandas as pd
# century.py is kept in the same directory on the deployed repository
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'optimize_bear'))
from century import flags, NAMES, RULES
START='1926-12-24'; END='2026-12-24'
PERIODS=['full','train','validation','test']
ENV={
 'all':'不限制大盤',
 'ma200':'收盤低於200日線、200日線20日下降',
 'dd10':'收盤低於前252日最高價10%',
 'maStack':'收盤低於20日線、20日線低於50日線、50日線低於200日線',
 'bearVol':'收盤低於200日線且20日波動率高於前252日平均波動率',
}
ENTRIES={'next':'訊號後下一筆收盤模擬進場，不限制價差','bounce':'下一筆收盤反彈0～3%確認，於再下一筆收盤模擬進場'}
def extended(p):
 names=dict(NAMES);rules=dict(RULES)
 a,b=flags(p)
 marks={k:v.copy() for k,v in a.items()}
 for w in (40,60):
  for k,name,rule in [
   ('M','M頭頸線跌破','兩半窗最高峰相差≤3%、相隔至少窗長1/5，中間頸線深≥5%，右峰後首次收破頸線'),
   ('H','頭肩頂頸線跌破','三分窗高峰，頭高於雙肩≥3%、肩差≤3%、谷差≤3%，谷底下方首次收破'),
   ('F','空頭旗形下破','旗桿長窗長1/3、旗面長窗長1/6，前跌≥6%、反彈不超過旗桿2/3，收盤破旗底'),
   ('T','下降三角形','兩半窗低點差≤2%、後段高點低於前段≥3%，箱高≥6%，收盤首次跌破共同低點'),
   ('B','箱底破位','兩半窗低點差≤3%、箱高≥6%，收盤首次跌破共同低點')]:
   id=f'{k}{w}';names[id]=f'{w}日{name}';rules[id]=rule;marks[id]=np.zeros(len(p),bool)
  h=w//2;t=w//3;f=w//6
  for i in range(252,len(p)):
   x=p[i-w:i];l=int(x[:h].argmax());r=h+int(x[h:].argmax());q=p[i]
   low1=x[:h].min();low2=x[h:].min();floor=min(low1,low2);ht=x.max()/floor-1
   marks[f'T{w}'][i]=abs(low1/low2-1)<=.02 and x[h:].max()<=.97*x[:h].max() and ht>=.06 and q<floor
   marks[f'B{w}'][i]=abs(low1/low2-1)<=.03 and ht>=.06 and q<floor
   if r-l>=w//5:
    n=x[l+1:r].min()
    marks[f'M{w}'][i]=abs(x[l]/x[r]-1)<=.03 and min(x[l],x[r])/n-1>=.05 and x[r:].min()>=n and q<n
   l=int(x[:t].argmax());m=t+int(x[t:2*t].argmax());r=2*t+int(x[2*t:].argmax())
   if m-l>=t//3 and r-m>=t//3:
    a1=x[l+1:m].min();a2=x[m+1:r].min();n=min(a1,a2)
    marks[f'H{w}'][i]=x[m]/max(x[l],x[r])-1>=.03 and abs(x[l]/x[r]-1)<=.03 and abs(a1/a2-1)<=.03 and min(x[l],x[r])>max(a1,a2) and x[r:].min()>=n and q<n
   base=p[i-f-1];peak=p[i-f-t-1:i-f-1].max();pole=peak-base;flag=p[i-f:i]
   marks[f'F{w}'][i]=pole/base>=.06 and flag.max()>base and flag.max()-base<=pole*2/3 and flag.max()-flag.min()<pole and p[i-1]>base and q<flag.min()
 s=pd.Series(p);ma={n:s.rolling(n).mean().to_numpy() for n in (20,50,200)}
 prev=s.shift(1);low=prev.rolling(200).min().to_numpy()
 marks['D200']=p<low;names['D200']='200日新低破位';rules['D200']='今日收盤低於前200個收盤最低價'
 marks['MAcross']=(ma[50]<ma[200]) & (np.roll(ma[50],1)>=np.roll(ma[200],1));marks['MAcross'][0]=False
 names['MAcross']='50/200日均線死叉';rules['MAcross']='50日均線首次跌破200日均線'
 vol=s.pct_change().rolling(20).std();volref=vol.shift(1).rolling(252).mean()
 env={'all':b['all'],'ma200':b['trend'],'dd10':b['drawdown'],'maStack':(p<ma[20])&(ma[20]<ma[50])&(ma[50]<ma[200]),'bearVol':(p<ma[200])&(vol.to_numpy()>volref.to_numpy())}
 return names,rules,marks,env
def calc(data_path,outdir,taiwan_path=None):
 raw=data_path.read_bytes();d=pd.read_csv(data_path);d=pd.DataFrame(dict(date=pd.to_datetime(d.Date,format='%m/%d/%Y'),price=pd.to_numeric(d.DJIA)))
 assert d.date.is_monotonic_increasing and not d.date.duplicated().any() and (d.price>0).all() and d.date.max()>=pd.Timestamp(END)
 d=d[(d.date<=END)&(d.date>=pd.Timestamp(START)-pd.Timedelta(days=700))].reset_index(drop=True)
 dates=d.date;price=d.price.to_numpy();inside=(dates>=START).to_numpy();period=np.where(dates<'1975-01-01',1,np.where(dates<'2000-01-01',2,3))
 names,rules,masks,env=extended(price)
 anchor=pd.Timestamp('1929-10-01')
 day=(dates-pd.Timestamp('1900-01-01')).dt.days.to_numpy();after=(dates-anchor).dt.days.to_numpy()
 phases={'all':np.ones(len(d),bool)}
 for years in [45,50,55]:
  part=np.floor(np.mod(after/(365.2425),years)/(years/4)).astype(int)
  for idx,season in enumerate('冬春夏秋'):phases[f'{years}-{season}']=(part==idx)&(after>=0)
 with tempfile.TemporaryDirectory() as td:
  td=Path(td);data=td/'input.txt';bin=td/'runner';output=td/'grid.csv'
  with data.open('w') as f:
   f.write(f'{len(d)} {len(masks)} {len(env)} {len(ENTRIES)} {len(phases)}\n')
   np.savetxt(f,np.column_stack([price,day,period,inside]),fmt=['%.12g','%d','%d','%d'])
   for groups in (masks,env,phases):
    for a in groups.values():np.savetxt(f,a[np.newaxis,:],fmt='%d')
  subprocess.run(['g++','-std=c++17','-O3',str(Path(__file__).with_suffix('.cpp')),'-o',str(bin)],check=True)
  subprocess.run([str(bin),str(data),str(output)],check=True)
  df=pd.read_csv(output)
 for k,c in [('pattern',list(masks)),('env',list(env)),('entry',list(ENTRIES)),('phase',list(phases))]:df[k]=df[k].map(dict(enumerate(c)))
 for p in PERIODS:df[p+'_win']=100*df[p+'_wins']/df[p+'_n'].replace(0,np.nan)
 rawhit=(df.full_win>=60)&(df.full_mean>=10)
 hit=rawhit&(df.full_n>=100)
 ok=hit.copy()
 for p,n in zip(PERIODS,[100,40,25,30]):
  ok&=(df[p+'_n']>=n)&(df[p+'_win']>=60)&(df[p+'_mean']>=10)&(df[p+'_stress']>0)&((df[p+'_pf']>=2)|((df[p+'_wins']==df[p+'_n'])& (df[p+'_n']>0)))
 df['qualified']=ok
 df['fullHit']=rawhit
 def entry(r):
  o={k:(int(r[k]) if k in ('target','stop','hold') else str(r[k])) for k in ('pattern','env','entry','phase','target','stop','hold')}
  for p in PERIODS:
   o[p]={k:(int(r[p+'_'+k]) if k in ('n','wins') else (round(float(r[p+'_'+k]),4) if pd.notna(r[p+'_'+k]) else None)) for k in ('n','wins','win','mean','stress','pf','worst')}
  o['qualified']=bool(r.qualified);return o
 def top(d,sort,maxn=5):return [entry(r) for _,r in d.sort_values(sort,ascending=False).head(maxn).iterrows()]
 def summarize(x):
  credible=x[x.full_n>=100];win=credible[credible.full_win>=60];ret=credible[credible.full_mean>=10]
  return dict(tested=len(x),with100=len(credible),rawHits=int(x.fullHit.sum()),hits100=int((x.fullHit&(x.full_n>=100)).sum()),qualified=int(x.qualified.sum()),bestMean=top(credible,['full_mean','full_win'],1),bestWin=top(credible,['full_win','full_mean'],1),win60Best=top(win,['full_mean','full_win'],1),ret10Best=top(ret,['full_win','full_mean'],1),smallSamples=top(x[x.fullHit&(x.full_n<100)],['full_n','full_mean'],1))
 groups={k:summarize(df[df.phase==k]) for k in phases}
 # Compact reproducible results: full baseline CSV, phase summaries and cross-cycle robustness.
 # All phase combination rows are retained locally for audit (not raw prices).
 outdir.mkdir(parents=True,exist_ok=True)
 df.to_csv(outdir/'deep-bear-all.csv.gz',index=False,compression='gzip',float_format='%.5f')
 df[df.phase=='all'].to_csv(outdir/'deep-bear-grid.csv.gz',index=False,compression='gzip',float_format='%.5f')
 pd.DataFrame([dict(phase=k,tested=v['tested'],n100=v['with100'],rawHits=v['rawHits'],hits100=v['hits100'],qualified=v['qualified']) for k,v in groups.items()]).to_csv(outdir/'deep-bear-phase-summary.csv',index=False)
 robust=df[(df.phase!='all')&df.qualified].assign(season=lambda x:x.phase.str.split('-').str[1]).groupby(['pattern','env','entry','target','stop','hold','season'])['phase'].nunique()
 summary=dict(rawHits=int(rawhit.sum()),maxHitN=int(df.loc[rawhit,'full_n'].max()) if rawhit.any() else 0,hits30=int((rawhit&(df.full_n>=30)).sum()),mainWave=summarize(df[(df.phase=='all')&(df.hold>=20)]),macroWave=summarize(df[(df.phase!='all')&(df.hold>=20)]),macroOverall=summarize(df[df.phase!='all']),macroBest30=top(df[(df.phase!='all')&(df.full_n>=30)],['full_mean','full_win'],1),version=1,start=START,end=END,observations=int(inside.sum()),sha256=hashlib.sha256(raw).hexdigest(),patterns=names,rules=rules,environments=ENV,entries=ENTRIES,targets=[15,20,25,30,40],stops=[3,4,5,6],holds=[5,10,20,40,60],group=groups['all'],phaseGroups={k:v for k,v in groups.items() if k!='all'},total=int(len(df)),macroTested=int(len(df)-groups['all']['tested']),macroHits100=int(hit[df.phase!='all'].sum()),macroQualified=int(ok[df.phase!='all'].sum()),robust=int((robust==3).sum()),qualified=int(ok.sum()),allHits100=int(hit.sum()))
 if taiwan_path is not None:
  old=json.loads(taiwan_path.read_text())
  good=[r for r in old if r['full']['n']>=100 and r['full']['mean'] is not None]
  descriptive=[r for r in old if r['full']['n']>=30 and r['full']['win'] is not None and r['full']['win']>=60]
  shape=lambda r:dict(id=r['id'],name=r.get('name'),filter=r['filterLabel'],full=r['full'],train=r['train'],validation=r['validation'],test=r['test'])
  summary['taiwanArchive']=dict(tested=len(old),hits=sum(r['full']['n']>=100 and (r['full']['win'] or 0)>=60 and (r['full']['mean'] or 0)>=10 for r in old),bestMean100=shape(max(good,key=lambda r:r['full']['mean'])),bestWin60n30=shape(max(descriptive,key=lambda r:r['full']['mean'])),notes='既有十年策略紀錄重新核對；不是新60日個股回測。')
 (outdir/'deep-bear.json').write_text(json.dumps(summary,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 print(json.dumps({k:summary[k] for k in ('observations','total','macroTested','macroHits100','macroQualified','robust','qualified','allHits100')},ensure_ascii=False));print('base',json.dumps(groups['all'],ensure_ascii=False))
 return summary
if __name__=='__main__':calc(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]) if len(sys.argv)>3 else None)
