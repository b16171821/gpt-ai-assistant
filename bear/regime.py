"""Exploratory breadth study. Never filters previously executed trades.

Build breadth on each date using the frozen (surviving) universe. Require
65 contiguous sessions, clean adjustments and a two-price session as for
the stock setup runner, but use no turnover ranking in breadth itself.
Entry eligibility and execution apply replay's original filters separately.
"""
import sys
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
import replay
import decade as dec
from patterns import flags, LABELS
from rules import lag, roll
from simulator import simulate

REGIMES = {
    'R1': '至少六成在月線下',
    'R2': '月線下占比五日增加至少 10 個百分點',
    'R3': '臺灣 50 收漲但過半個股收跌',
    'R4': '近五日至少三天下跌家數占比達 55%',
}
BASES = {'stock': ('A07-1', 'A07-3', 'A00-2'), 'etf': ('B08-1', 'B08-2', 'B00-2')}
CONTROLS = {
    'A00': ['基準・跌破月線', '個股符合共同入選條件', '昨收在昨月線或以上',
            '今收低於月線', '不限制 K 棒方向', '不限制量比'],
    'B00': ['基準・反一不限型態', '反一符合共同入選條件', '不限制均線位置',
            '不限制漲跌方向', '不限制 K 棒形態', '不限制量比'],
}


def load(ticker):
    f = (dec.inverse(dec.DATA / 'inverse_history/inverse.csv') if ticker == '00632R.TW'
         else pd.read_csv(dec.DATA / 'history' / (ticker + '.csv.gz')))
    f = f[f.date.isin(dec.CALENDAR)].reset_index(drop=True)
    if not f.date.is_monotonic_increasing or not f.date.is_unique:
        raise ValueError(ticker)
    f['session'] = f.date.map(dec.CALENDAR)
    return f


def contributions(f):
    c, s = f.adjclose.to_numpy(float), f.session.to_numpy(int)
    with np.errstate(invalid='ignore', divide='ignore'):
        reject = (np.abs(c / lag(c) - 1) > .11) | (f.splits.to_numpy() > 0)
    ok = (s-lag(s,64) == 64) & (roll(reject.astype(float),64,'max') == 0)
    ok &= (f.high.to_numpy() > f.low.to_numpy()) & (f.raw_volume.to_numpy() > 0)
    return s[ok], (c < roll(c,20))[ok], (c < lag(c))[ok]


def breadth(ticker):
    return contributions(load(ticker))


def market_flags(total, below, down, index_up):
    # A broken market snapshot remains unknown, rather than an all-clear
    # or a negative breadth observation.
    valid = total >= 500
    share = np.divide(below, total, out=np.full(len(total),np.nan), where=valid)
    history = roll(valid.astype(float), 5, 'min') == 1
    return {
        'R1': valid & (below*10 >= total*6),
        'R2': share - lag(share, 5) >= .10 - 1e-12,
        'R3': valid & index_up & (down*2 > total),
        'R4': history & (roll((100*down >= 55*total).astype(float), 5, 'sum') >= 3),
    }


def init(folder, regimes):
    global ENV
    dec.start(folder)
    ENV = regimes


def run_one(ticker):
    etf = ticker == '00632R.TW'
    side = 'etf' if etf else 'stock'
    f = load(ticker)
    if len(f) < (26 if etf else 65):
        return {}
    eligible, setups = flags(f, dec.M, etf)
    eligible &= (f.date.to_numpy() >= dec.CUTS[0]) & (f.date.to_numpy() < dec.CUTS[-1])
    eligible[-1] = False
    c, o = f.raw_close.to_numpy(float), f.raw_open.to_numpy(float)
    idx = f.session.to_numpy(int)
    base = eligible.copy()
    if not etf:
        adj = f.adjclose.to_numpy(float)
        ma = roll(adj, 20)
        base &= (adj < ma) & (lag(adj) >= lag(ma))
    result = {}
    for key in BASES[side]:
        code, num = key.split('-')
        policy = replay.POLICIES[side][int(num)-1]
        mask = base if code in CONTROLS else eligible & np.logical_and.reduce(setups[code])
        for suffix, env in ENV.items():
            # Intersect at the close before the next open or any overlap checks.
            ix = np.flatnonzero(mask & env[idx])
            if not ix.size:
                continue
            seq = []
            for i in ix:
                plan = replay.terms(policy, c[i], o[i+1], etf)
                if plan:
                    seq.append(dict(i=int(i), **plan))
            audit = Counter(signals=len(ix), outside_range=len(ix)-len(seq))
            trades = simulate(f, seq, symbol=ticker, etf=etf, audit=audit)
            result[key+suffix] = trades, audit
    return result


def summarize(groups, audit):
    results = {}
    for side, bases in BASES.items():
        for base in bases:
            code, num = base.split('-')
            info = CONTROLS[code] if code in CONTROLS else LABELS[code]
            policy = replay.POLICIES[side][int(num)-1]
            e, lo, hi, r, g, h = policy
            detail = f'{e}｜開盤較前收 {lo:+g}% 至 {hi:+g}%，停損 {r:g}%，目標 {g:g}%，持滿 {h} 日後次日開盤退'
            for suffix, name in REGIMES.items():
                key = base+suffix
                rows = groups[key]
                rows.sort(key=lambda t:(t['entry_date'],t['symbol']))
                if audit[key]['closed'] != len(rows):
                    raise ValueError(key)
                examples = [dict(t, market='ETF' if side=='etf' else ('上櫃' if t['symbol'].endswith('.TWO') else '上市')) for t in rows[-3:]]
                ann = defaultdict(list)
                for t in rows:
                    ann[replay.year(t['entry_date'])].append(t)
                annual = {y:replay.metric(ann[y],1) for y in replay.YEARS}
                item = dict(key=key, base_key=base, regime=suffix, side=side, name=info[0]+'・'+name,
                            labels=info[1:], policy=policy, exit_label=detail, examples=examples,
                            audit=dict(audit[key]), annual=annual, selected=False, **replay.periods(rows))
                reasons = replay.assess(item)
                item.update(qualified=not reasons, reasons=reasons)
                results[key] = item
    return results


def main(folder):
    dec.start(folder)
    meta = json.loads((dec.DATA/'history/summary.json').read_text())
    symbols = sorted(set(meta['symbols'])-{'00632R.TW','^TWII','0050.TW'})
    sessions = [d for d in dec.M.index if dec.CUTS[0] <= d <= dec.END]
    if meta['snapshot'] != '2026-12-21' or len(symbols) != 1883 or len(sessions)<2400 or sessions[-1] != dec.END:
        raise ValueError('history coverage')
    gaps = sorted(set(sessions)-set(dec.inverse(dec.DATA/'inverse_history/inverse.csv').date))
    if gaps != ['2024-12-04','2024-12-05','2024-12-06','2024-12-09','2024-12-10']:
        raise ValueError('unexpected ETF gaps')
    total, below, down = np.zeros((3,len(dec.CALENDAR)),dtype=int)
    with ProcessPoolExecutor(3, initializer=dec.start, initargs=(folder,)) as pool:
        for t, b, d in pool.map(breadth, symbols, chunksize=12):
            total[t] += 1
            below[t] += b
            down[t] += d
    days = [dec.CALENDAR[d] for d in sessions]
    up = np.zeros_like(total,dtype=bool)
    up[days] = dec.M.loc[sessions,'ret'].to_numpy()>0
    env = market_flags(total, below, down, up)
    regimes = {k:dict(label=v, days=int(env[k][days].sum())) for k,v in REGIMES.items()}
    print('regimes',regimes,'minimum coverage',int(total[days].min()),flush=True)
    groups, audit = defaultdict(list), defaultdict(Counter)
    with ProcessPoolExecutor(3, initializer=init, initargs=(folder, env)) as pool:
        for res in pool.map(run_one, ['00632R.TW']+symbols, chunksize=8):
            for key,(trades,counts) in res.items():
                audit[key].update(counts)
                groups[key].extend(trades)
    replay.archive(groups, 'regime-trades.csv.gz')
    results = summarize(groups, audit)
    walk = {side:replay.folds(groups, side) for side in BASES}
    for group in walk.values():
        for step in group['steps']:
            if step['key']:
                results[step['key']]['selected'] = True
    report = dict(version=4, experimental=True, from_date=dec.CUTS[0], to_date=dec.END,
                  universe=meta['snapshot'], stocks=len(symbols), sessions=len(sessions),
                  etf_sessions=len(sessions)-len(gaps), regimes=regimes, results=results, walk=walk,
                  min_coverage=int(total[days].min()), max_coverage=int(total[days].max()))
    (replay.ROOT/'regime.json').write_text(json.dumps(dec.tidy(report),ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n')
    for k,v in results.items():
        print(k,'n',v['full']['n'],'win',v['full']['win_rate'],'ret',v['full']['mean_ret'],'pass',v['qualified'])


if __name__ == '__main__':
    main(sys.argv[1])
