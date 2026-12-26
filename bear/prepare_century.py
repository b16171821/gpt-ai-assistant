"""Merge the published DJIA mirror and complete MeasuringWorth export slices.
No raw source index prices are redistributed. Supply files locally.
"""
from pathlib import Path
import pandas as pd
import json,hashlib,sys
from datetime import date
ROOT=Path(__file__).resolve().parent
def parse(p,primary=False):
 fred=p.name.startswith('fred-')
 a=pd.read_csv(p,skiprows=1 if primary and not fred else 0)
 if fred:a=a.rename(columns={'observation_date':'Date'}).dropna(subset=['DJIA'])
 a=a[['Date','DJIA']]
 a['Date']=pd.to_datetime(a.Date,format='%Y-%m-%d' if fred else '%m/%d/%Y');a['DJIA']=pd.to_numeric(a.DJIA)
 assert a.Date.is_unique and a.Date.is_monotonic_increasing and (a.DJIA>0).all()
 return a
def merge(base,parts,end):
 raw=parse(base);checks=[];merged=raw
 for p in parts:
  v=parse(p,True)
  overlap=merged.merge(v,on='Date');assert len(overlap)>0 or v.Date.min()<=merged.Date.max()+pd.Timedelta(days=7)
  if len(overlap):assert (abs(overlap.DJIA_x-overlap.DJIA_y)<.00001).all()
  checks.append(dict(filename=p.name,n=len(v),first=str(v.Date.min().date()),last=str(v.Date.max().date()),overlap=len(overlap),sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
  merged=pd.concat([merged,v]).drop_duplicates('Date',keep='last').sort_values('Date')
 assert merged.Date.max()>=pd.Timestamp(end)
 merged=merged[merged.Date<=end]
 assert merged.Date.max()==pd.Timestamp(end)
 # Date range is chronological, and no unobserved extended tail is silently merged.
 assert merged[merged.Date>='2025-03-28'].Date.diff().dt.days.max()<=7
 out=merged.copy();out.Date=out.Date.dt.strftime('%m/%d/%Y')
 return out,checks
if __name__=='__main__':
 end=sys.argv[1];parts=[Path(p) for p in sys.argv[2:]]
 out,checks=merge(ROOT/'dow-long.csv',parts,end)
 path=ROOT/'dow-verified.csv';out.to_csv(path,index=False)
 (ROOT/'dow-provenance.json').write_text(json.dumps({'end':end,'mirror':{'path':'dow-long.csv','url':'https://raw.githubusercontent.com/yauheniyadrozd/DJIA-Time-Series-Analysis-1896-2025/main/DJIA_ClosingValues_1896-10-07-2025-03-28.csv','sha256':hashlib.sha256((ROOT/'dow-long.csv').read_bytes()).hexdigest()},'primary':'https://measuringworth.com/datasets/DJA/index.php','fred':'https://fred.stlouisfed.org/graph/fredgraph.csv?id=DJIA&cosd=2025-01-01&coed=2026-12-24','parts':checks},separators=(',',':')))
 print(end,len(out),checks)
