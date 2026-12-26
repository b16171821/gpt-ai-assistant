import json, math, gzip, csv
from datetime import date
from pathlib import Path
from simulator import _settle,_exit
from rules import tick
ROOT=Path(__file__).resolve().parent
PROFILES={
 '原始出場':(None,None,None),
 '短線2%':(2,2,3),
 '均衡3.5%':(3.5,2.5,5),
 '波段5%':(5,3,7),
 '波段8%':(8,3,8),
 '波段10%':(10,None,10),
}
def play(t,p):
 e,s,g,h=t['entry'],t['stop'],t['target'],t['hold']
 gain,risk,hold=p
 if gain is not None:g=max(g,tick(e*(1-gain/100),False,False))
 if risk is not None:s=min(s,tick(e*(1+risk/100),False,True))
 if hold is not None:h=min(h,hold)
 if not g<e<s:raise ValueError('geometry')
 due=None
 for i,(dt,o,hi,lo,c) in enumerate(t['after']):
  price,reason=_exit(o,hi,lo,s,g,False,due)
  if hi==lo:
   if price is not None:due='locked_exit'
  elif price is not None:
   n=max(1,(date.fromisoformat(dt)-date.fromisoformat(t['entry_date'])).days)
   net=_settle(e,price,t['lots']*1000,False,.0005,n)['net']
   stress=_settle(e,price,t['lots']*1000,False,.0015,n)['net']
   return dict(exit_date=dt,exit=price,reason=reason,ret=100*net/(e*t['lots']*1000),stress=100*stress/(e*t['lots']*1000),net=net,stop=s,target=g,hold=h)
  if i+1>=h and not due:due='time'
 raise ValueError('missing exit: '+t['symbol']+' '+t['entry_date'])
def run(folder=ROOT/'shape-bars'):
 trades=[]
 for key in ['M1','M2','M3','M4','M5']:
  files=sorted(folder.glob(key+'-*.json'),key=lambda p:int(p.stem.split('-')[-1]))
  part=[];expected=None
  for f in files:
   v=json.loads(f.read_text())
   assert v['key']==key and v['offset']==len(part)
   expected=v['total'];part+=v['trades']
  assert len(part)==expected
  trades += [(key,t) for t in part]
 assert len(trades)==1447, len(trades)
 # Every original archived record and original simulated return must agree.
 originals={}
 with gzip.open(ROOT/'shape-trades.csv.gz','rt',encoding='utf-8-sig') as f:
  for v in csv.DictReader(f):
   if v['策略'] in [f'M{i}-R2' for i in range(1,6)]:
    originals[(v['策略'].split('-')[0],v['代號'],v['訊號'],v['進場日'])]=v
 assert len(originals)==len(trades)
 rows=[];actions=0;maxerr=0;unmatched=0
 for key,t in trades:
  original=originals[(key,t['symbol'],t['signal_date'],t['entry_date'])]
  assert abs(float(original['淨報酬百分點'])-t['ret'])<1e-6
  if t['actions']:
   actions+=1;continue
  q=play(t,PROFILES['原始出場'])
  if q['exit_date']!=t['exit_date'] or q['reason']!=t['reason'] or abs(q['exit']-t['exit'])>.0003 or abs(q['ret']-t['ret'])>.001:
   unmatched+=1;print('mismatch',key,t['symbol'],t['entry_date'],q,t['exit_date'],t['exit'],t['reason'],t['ret'])
   continue
  maxerr=max(maxerr,abs(q['ret']-t['ret']))
  for name,profile in PROFILES.items():
   r=play(t,profile)
   rows.append(dict(key=key,profile=name,symbol=t['symbol'],signal_date=t['signal_date'],entry_date=t['entry_date'],entry=t['entry'],reference=t['reference'],lo=t['lo'],hi=t['hi'],lots=t['lots'],**r))
 assert unmatched==0, unmatched
 return rows,dict(records=len(trades),actionsExcluded=actions,verified=len(trades)-actions,baselineMaxError=maxerr,profiles=len(PROFILES))
if __name__=='__main__':
 rows,meta=run()
 print(meta)
 import pandas as pd
 d=pd.DataFrame(rows);d['win']=d.ret>0
 print(d.groupby(['key','profile']).agg(n=('ret','size'),win=('win','mean'),mean=('ret','mean'),stress=('stress','mean')).round(4).to_string())
 d.to_csv(ROOT/'shape-replay.csv',index=False)
 (ROOT/'shape-replay-meta.json').write_text(json.dumps(meta))
