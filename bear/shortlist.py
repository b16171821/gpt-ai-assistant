"""Build compact daily bearish stock cards from same-session checked bars."""
from collections import Counter
from datetime import date
import json
import math
from pathlib import Path
import re
import sys

from short_patterns import NAMES, MIN_NET, detect, plan


def select(report, history):
    day=report['date']
    x=report.get('experiments',{})
    if not (date.fromisoformat(day).isoformat()==day and history.get('version')==1 and
            history['to_date']<day and len(history['stats'])==history['stocks'] and
            report['market'].get('ready') is True and x.get('asOf')==day and x.get('shapeVersion')==1 and
            x.get('shapeCharts') and report['stats']['total']==len(report['rows'])):
        raise ValueError('incorrect date, coverage, or history')
    rows=[]
    counts=Counter()
    for row in report['rows']:
        code=row['code']
        bars=x['shapeCharts'].get(code)
        if not (re.fullmatch(r'[0-9]{4}',code) and row.get('history') and row.get('liquid') and
                row['market'] in ('上市','上櫃') and bars and len(bars)==60 and
                bars[-1][0]==day and abs(bars[-1][4]-row['close'])<=.005001):
            continue
        if not all(b[0]<c[0] for b,c in zip(bars,bars[1:])):
            continue
        if not all(0 < lo <= min(o,c) <= max(o,c) <= hi and math.isfinite(hi) for _,o,hi,lo,c in bars):
            continue
        counts['checked']+=1
        seq=detect([b[1:] for b in bars])
        if not seq:
            continue
        counts['pattern']+=1
        p=None
        for signal in seq:
            if signal['i']!=59:
                continue
            p=plan(signal,row['close'],1)
            if p:
                break
        if not p:
            continue
        counts['enough_room']+=1
        track=history['stats'].get(code)
        if not track or track['n']<5:
            counts['thin']+=1
            continue
        if track['mean_ret']<=0:
            counts['not_profitable']+=1
            continue
        p.pop('i')
        rows.append(dict(code=code,name=row['name'],market=row['market'],close=row['close'],
                     change=row.get('changePct'),pattern=NAMES[p['key']],plan=p,bars=bars,
                     stats={k:track[k] for k in ('n','wins','win_rate','mean_ret','test','stress')},
                     same=track.get('byRule',{}).get(p['key'])))
    rows.sort(key=lambda r:(-r['stats']['win_rate'],-r['plan']['gain'],r['code']))
    if not counts['checked']:
        raise ValueError('no verified candles')
    counts['shown']=len(rows)
    return dict(version=1,date=day,min_net=MIN_NET,from_date=history['from_date'],to_date=history['to_date'],
                counts=dict(counts),rows=rows,universe=report['stats']['total'],
                allStocks=history.get('full'),test=history.get('test'),stocks=history['stocks'])


if __name__=='__main__':
    a,b,c=map(Path,sys.argv[1:])
    data=select(json.loads(a.read_text()),json.loads(b.read_text()))
    print(data['date'],data['counts'])
    c.write_text(json.dumps(data,allow_nan=False,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')

