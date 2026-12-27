"""Repair verified market-wide zero-volume source anomalies, preserving basis."""
import json,glob,urllib.request,collections,datetime,concurrent.futures,sys,math
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def day(t):return datetime.datetime.fromtimestamp(t,datetime.timezone.utc).strftime('%Y-%m-%d')
def quotes(dt,market):
 url=('https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date='+dt.replace('-','')+'&type=ALLBUT0999&response=json') if market=='TW' else ('https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes?date='+dt.replace('-','/')+'&id=&response=json')
 x=json.load(urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=30))
 if str(x.get('date'))!=dt.replace('-',''):raise ValueError('date mismatch '+dt)
 fields=['證券代號','開盤價','最高價','最低價','收盤價','成交股數'] if market=='TW' else ['代號','開盤','最高','最低','收盤','成交股數']
 for t in x.get('tables',[]):
  f=t.get('fields',[])
  if set(fields).issubset(f):
   idx=[f.index(k) for k in fields];result={}
   for v in t['data']:
    key=str(v[idx[0]])
    if len(key)!=4 or not key.isdigit():continue
    try:
     vals=[float(str(v[i]).replace(',','')) for i in idx[1:]]
     if all(z>0 and math.isfinite(z) for z in vals) and vals[2]<=min(vals[0],vals[3])<=max(vals[0],vals[3])<=vals[1]:result[key]=vals
    except (ValueError,TypeError):pass
   return result
 raise ValueError('no matching table')
def main(raw,out):
 # These dates verified as actual trading sessions via TWSE 2330 daily history.
 missing=['2016-06-04','2016-09-10','2017-02-18','2017-06-03','2025-08-01']
 closed=['2016-07-08','2016-09-27','2016-09-28','2026-10-23']
 total=collections.Counter();zero=collections.Counter()
 for p in raw.glob('*.json'):
  r=json.load(open(p))['chart']['result'][0]
  for t,v in zip(r['timestamp'],r['indicators']['quote'][0]['volume']):
   dt=day(t);total[dt]+=1;zero[dt]+=int(not v)
 # Future universal zero-volume bars need an official session check.
 for dt in sorted(zero):
  if dt in missing or dt in closed or total[dt]<50 or zero[dt]!=total[dt]:continue
  try:
   url='https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY?date='+dt[:7].replace('-','')+'01&stockNo=2330&response=json'
   q=json.load(urllib.request.urlopen(url,timeout=20));sessions=[]
   for r in q.get('data',[]):
    y,m,d=map(int,r[0].split('/'));sessions.append(f'{y+1911 if y<1911 else y:04d}-{m:02d}-{d:02d}')
   if not sessions or q.get('stat')!='OK':continue
   if dt in sessions:missing.append(dt)
   else:closed.append(dt)
  except Exception as e:print('calendar unavailable',dt,str(e)[:100],flush=True)
 f=json.load(open(raw/'2330.TW.json'))['chart']['result'][0];ds=list(map(day,f['timestamp']));vol=f['indicators']['quote'][0]['volume']
 missing=[d for d in missing if d in ds];prev={d:next(ds[i] for i in range(ds.index(d)-1,-1,-1) if vol[i] and vol[i]>0) for d in missing}
 args=[(d,m) for d in sorted(set(missing+list(prev.values()))) for m in ['TW','TWO']]
 cache={}
 def get(a):
  try:return a,quotes(*a)
  except Exception as e:print('official unavailable',a,str(e)[:110],flush=True);return a,{}
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
  for a,v in ex.map(get,args):cache[a]=v
 repaired={};counts=collections.Counter()
 for p in raw.glob('*.json'):
  sym=p.stem;code,m=sym.split('.');r=json.load(open(p))['chart']['result'][0];q=r['indicators']['quote'][0];adj=r['indicators']['adjclose'][0]['adjclose'];date=list(map(day,r['timestamp']));index={d:i for i,d in enumerate(date)}
  action={day(x['date']) for z in r.get('events',{}).values() for x in z.values()}
  for dt in missing:
   if dt not in index or prev[dt] not in index:continue
   i=index[dt];j=index[prev[dt]]
   if q['volume'][i] or dt in action:continue
   a=cache[(dt,m)].get(code);b=cache[(prev[dt],m)].get(code)
   if not a or not b or q['close'][j] is None or q['close'][j]<=0 or not adj[j]:continue
   factor=q['close'][j]/b[3]
   if not all(q[k][j] and abs(q[k][j]-v*factor)<=max(.01,abs(q[k][j])*.00015) for k,v in zip(['open','high','low','close'],b[:4])):continue
   # Factor is only carried from previous real close if no action on repair date.
   ratio=adj[j]/q['close'][j]
   row=[round(v*factor,8) for v in a[:4]]
   row+=[round(a[4]/factor),round(row[3]*ratio,8)]
   repaired.setdefault(sym,{})[dt]=row;counts[dt]+=1
 out.write_text(json.dumps({'bars':repaired,'closedDates':closed},separators=(',',':')),encoding='utf-8')
 print('repaired',sum(counts.values()),dict(counts),flush=True)
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
