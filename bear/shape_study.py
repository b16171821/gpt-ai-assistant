"""Measured moves fixed at the close, shared by the daily and ten-year study.
The original 223 configurations are untouched. The whole sample has been
examined before. These splits are retrospective checks, not a new holdout.
"""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
import math
from pathlib import Path
import sys
import pandas as pd

import decade as dec
import replay
from rules import prices, tick
from simulator import simulate, size
import shape_stock
import shape_etf

ROOT = Path(__file__).parent
# The primary family requires net reward >= twice the loss at the open.
# The controls quantify the cost of that constraint. Neither enters the scan.
RATIOS = (2, 1, 0)
NAMES = {**shape_stock.NAMES, **shape_etf.NAMES}
RULES = {**shape_stock.RULES, **shape_etf.RULES}


def make_plan(s, c, etf, minimum):
    level, stop, target = (float(s[k]) for k in ('level', 'stop', 'target'))
    if not all(math.isfinite(v) and v > 0 for v in (c, level, stop, target)):
        return None
    if (not (stop < c < target and level < c) if etf
            else not (target < c < stop and level > c)):
        return None
    p = prices(c, stop, target, int(s['hold']), etf, rr=minimum)
    if not p or not (p['lo'] <= c <= p['hi']):
        return None
    if etf:
        p['lo'] = max(p['lo'], tick(level + .0001, True, True))
    else:
        p['hi'] = min(p['hi'], tick(level - .0001, False, False))
    if not p['lo'] <= c <= p['hi']:
        return None
    return dict(p, i=int(s['i']), level=round(level, 5), entry=c)


def daily(f, m, etf=False):
    if f.empty:
        return []
    data = (shape_etf if etf else shape_stock).setups(f, m)
    out = []
    for key, candidates in data.items():
        for s in candidates:
            if s['i'] != len(f)-1:
                continue
            c = round(float(f.raw_close.iloc[-1]), 2)
            if tick(c, etf) != c:
                continue
            p = make_plan(s, c, etf, 2)
            if p:
                out.append(dict(key=key, **{k:p[k] for k in
                    ('lo', 'hi', 'stop', 'target', 'entry', 'hold', 'level', 'rr')}))
    return out


def run_one(ticker):
    etf = ticker == '00632R.TW'
    f = (dec.inverse(dec.DATA/'inverse_history/inverse.csv') if etf
         else pd.read_csv(dec.DATA/'history'/(ticker+'.csv.gz')))
    f = f[f.date.isin(dec.CALENDAR) & (f.date <= dec.END)].reset_index(drop=True)
    if len(f) < (26 if etf else 65):
        return {}
    if not f.date.is_monotonic_increasing or not f.date.is_unique:
        raise ValueError(ticker)
    f['session'] = f.date.map(dec.CALENDAR)
    raw = f.raw_close.to_numpy(float)
    dates = f.date.to_numpy()
    data = (shape_etf if etf else shape_stock).setups(f, dec.M)
    res = {}
    for key, seq in data.items():
        valid = [s for s in seq if dec.CUTS[0] <= dates[s['i']] <= dec.END]
        if not valid:
            continue
        for rr in RATIOS:
            plans = []
            for s in valid:
                c = round(float(raw[s['i']]), 2)
                p = make_plan(s, c, etf, rr)
                if p:
                    plans.append(p)
            audit = Counter(signals=len(valid), rejected=len(valid)-len(plans))
            trades = simulate(f, plans, symbol=ticker, etf=etf, audit=audit)
            lookup = {dates[p['i']]:p for p in plans}
            for t in trades:
                p = lookup[t['signal_date']]
                t['level'] = p['level']
                t['reference'] = p['entry']
                assert t['signal_date'] < t['entry_date'] <= t['exit_date']
                assert t['rr'] >= rr and t['lo'] <= t['entry'] <= t['hi']
            res[(key, rr)] = (trades, audit)
    return res


def summarize(key, rr, rows, audit):
    rows.sort(key=lambda t:(t['entry_date'],t['symbol']))
    stats = replay.periods(rows)
    reasons = replay.assess(stats)
    if rr != 2:
        reasons.append('寬鬆對照組，僅比較用')
    example = None
    if rows:
        last = max(rows, key=lambda t:(t['exit_date'],t['entry_date'],t['symbol']))
        example = {k:last[k] for k in (
            'symbol','signal_date','entry_date','exit_date','level','reference','entry',
            'stop','target','lo','hi','lots','exit','reason','ret','hold','rr')}
    return dict(key=key, side='etf' if key in shape_etf.NAMES else 'stock',
        name=NAMES[key], rule=RULES[key], min_rr=rr, audit=dict(audit),
        reasons=reasons, qualified=not reasons, example=example, **stats)


def main(folder):
    dec.start(folder)
    meta = json.loads((dec.DATA/'history/summary.json').read_text())
    symbols = sorted(set(meta['symbols']) - {'00632R.TW','^TWII','0050.TW'})
    sessions = [d for d in dec.M.index if dec.CUTS[0] <= d <= dec.END]
    if meta['snapshot'] != '2026-12-21' or len(symbols) < 1800 or sessions[-1] != dec.END or len(sessions)<2400:
        raise ValueError('history coverage')
    gaps = sorted(set(sessions)-set(dec.inverse(dec.DATA/'inverse_history/inverse.csv').date))
    if gaps != ['2024-12-04','2024-12-05','2024-12-06','2024-12-09','2024-12-10']:
        raise ValueError('unexpected ETF gaps')
    logs, audit = defaultdict(list), defaultdict(Counter)
    with ProcessPoolExecutor(max_workers=3,initializer=dec.start,initargs=(folder,)) as pool:
        for i, group in enumerate(pool.map(run_one, ['00632R.TW'] + symbols, chunksize=12)):
            if not i % 400:
                print('processed', i, flush=True)
            for k, (trades, counts) in group.items():
                logs[k].extend(trades)
                audit[k].update(counts)
    results = {}
    for key in NAMES:
        for rr in RATIOS:
            k = (key,rr)
            result = summarize(key, rr, logs[k], audit[k])
            if rr == 2:
                results[key] = result
                results[key]['controls'] = []
            else:
                results[key]['controls'].append(result)
            a = result['full']
            print(key, rr, a['n'], a['win_rate'], a['mean_ret'], a['stress'], result['test']['mean_ret'], result['qualified'])
    if not all(any(r['audit'].get('signals') for r in results.values() if r['side']==s) for s in ('etf','stock')):
        raise ValueError('No setups. Inspect coverage.')
    data = dict(version=1, from_date=dec.CUTS[0], to_date=dec.END, stocks=len(symbols),
                sessions=len(sessions), gaps=gaps, results=results)
    replay.archive({key+'-R'+str(rr):v for (key,rr),v in logs.items()}, 'shape-trades.csv.gz')
    (ROOT/'shapes.json').write_text(json.dumps(dec.tidy(data), ensure_ascii=False,
        allow_nan=False, separators=(',',':'))+'\n', encoding='utf-8')


if __name__ == '__main__':
    main(sys.argv[1])

