import json,urllib.request,urllib.parse,concurrent.futures,time,datetime,os,sys,collections
from pathlib import Path
ROOT=Path(__file__).resolve().parent
(ROOT/'raw').mkdir(exist_ok=True)
d=json.load(open(sys.argv[1]));day=d['meta']['officialDataDate']
start=int(datetime.datetime(2016,6,1,tzinfo=datetime.timezone.utc).timestamp())
end=int((datetime.datetime.fromisoformat(day).replace(tzinfo=datetime.timezone.utc)+datetime.timedelta(days=1)).timestamp())
rows=[x for x in d['stocks'] if x.get('priceVerified') and x.get('dataFresh') and x.get('date')==day and x.get('liquidityOk') and x.get('market') in ('上市','上櫃')]
rows.sort(key=lambda x:-x.get('turnover',0))
print('universe',len(rows),day,flush=True)
def one(r):
 s=r['code']+('.TW' if r['market']=='上市' else '.TWO');p=ROOT/'raw'/f'{s}.json'
 if p.exists():
  try:
   j=json.loads(p.read_text());ts=j['chart']['result'][0]['timestamp'];assert ts and datetime.datetime.fromtimestamp(ts[-1],datetime.timezone(datetime.timedelta(hours=8))).date().isoformat()==day;return s,'cached'
  except Exception:p.unlink(missing_ok=True)
 for j in range(2):
  try:
   url='https://query'+str(1+j)+'.finance.yahoo.com/v8/finance/chart/'+s+'?'+urllib.parse.urlencode({'period1':start,'period2':end,'interval':'1d','events':'div,splits','includeAdjustedClose':'true'})
   with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=20) as resp: b=resp.read()
   x=json.loads(b);a=x['chart']['result'][0];assert a['timestamp'] and a['meta']['symbol']==s
   p.write_bytes(b);return s,'ok'
  except Exception as e:
   err=str(e)[:100];time.sleep(.4+j)
 return s,err
stats=collections.Counter()
with concurrent.futures.ThreadPoolExecutor(max_workers=10) as exe:
 for i,(s,status) in enumerate(exe.map(one,rows),1):
  stats[status]+=1
  if status not in ('ok','cached'):print('error',s,status,flush=True)
  if i%20==0 or i==len(rows):print(i,dict(stats),flush=True)
(ROOT/'fetch-meta.json').write_text(json.dumps(dict(day=day,universe=len(rows),results=stats),ensure_ascii=False))
