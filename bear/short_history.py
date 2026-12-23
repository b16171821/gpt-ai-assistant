"""Frozen per-stock history of the daily bearish shortlist.

Each symbol runs one book across all patterns. The public win rate only counts
completed, costed trades for that symbol. A separate pooled summary is provided
for auditing. It is not assigned to stocks without trades.
"""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import re
import sys

import numpy as np
import pandas as pd

import decade as dec
import replay
from simulator import simulate

ROOT = Path(__file__).parent
WINDOW = 60
FIELDS = ('n', 'wins', 'win_rate', 'mean_ret')
DETAIL = FIELDS + ('days', 'net', 'stress')


def inputs(f):
    """Adjusted pattern geometry, eligibility, then original quote units."""
    def values(k):
        return f[k].to_numpy(float)

    ohlc = f[['open', 'high', 'low', 'close']].to_numpy(float)
    raw = f[['raw_open', 'raw_high', 'raw_low', 'raw_close']].to_numpy(float)
    adj = values('adjclose')
    daily = values('session')
    with np.errstate(divide='ignore', invalid='ignore'):
        bars = ohlc * (adj / ohlc[:, 3])[:, None]
        unit = raw[:, 3] / adj
        amount = raw[:, 3] * values('raw_volume')
        changes = np.abs(adj[1:] / adj[:-1] - 1)
    good = np.isfinite(unit) & (unit > 0) & np.isfinite(amount) & (amount > 0)
    for quotes in (ohlc, raw, bars):
        o, h, low, c = quotes.T
        good &= np.isfinite(quotes).all(axis=1) & (low > 0)
        good &= (low <= np.minimum(o, c)) & (h >= np.maximum(o, c))
    good &= (values('splits') == 0) & (values('dividends') >= 0)
    good &= np.isfinite(values('dividends'))
    # A break at the *left* edge precedes the 60 observations being used.
    link = (np.diff(daily) == 1) & (changes <= .11000001)
    valid = np.zeros(len(f), dtype=bool)
    if len(f) >= WINDOW:
        def windows(a, width):
            return np.lib.stride_tricks.sliding_window_view(a, width)
        valid[WINDOW-1:] = windows(good, WINDOW).all(axis=1) & windows(link, WINDOW-1).all(axis=1)
        valid[20:] &= windows(amount[:-1], 20).mean(axis=1) >= 30_000_000
        valid &= (amount >= 50_000_000) & (raw[:, 1] > raw[:, 2])
    return bars, valid, unit


def backtest(f, ticker, detect, plan):
    if not f.date.is_monotonic_increasing or not f.date.is_unique:
        raise ValueError('unsequenced history: ' + ticker)
    audit = Counter()
    if len(f) < WINDOW:
        return [], audit
    dates = f.date.to_numpy()
    bars, valid, unit = inputs(f)
    raw = f.raw_close.to_numpy(float)
    chosen = {}
    # Match daily tie-breaking: first valid plan per date, with no knowledge of
    # the next opening print, alternative fills or the stock's eventual score.
    for s in detect(bars):
        i = int(s['i'])
        if not 0 <= i < len(f):
            raise ValueError('pattern outside history: ' + ticker)
        if dates[i] < dec.CUTS[0] or dates[i] >= dec.CUTS[-1]:
            continue
        audit['patterns'] += 1
        if not valid[i]:
            audit['history_or_liquidity'] += 1
            continue
        if i in chosen:
            audit['duplicate_date'] += 1
            continue
        p = plan(s, round(float(raw[i]), 2), float(unit[i]))
        if not p:
            audit['rejected'] += 1
            continue
        if p['key'] != s['key'] or p['i'] != i:
            raise ValueError('changed signal identity')
        chosen[i] = p
    audit['signals'] += len(chosen)
    trades = simulate(f, list(chosen.values()), symbol=ticker, audit=audit, single_lot=True)
    by_date = {dates[i]:p for i,p in chosen.items()}
    previous = ''
    for t in trades:
        s = by_date[t['signal_date']]
        t['key'] = s['key']
        if not (previous < t['signal_date'] < t['entry_date'] <= t['exit_date'] < dec.CUTS[-1]
                and t['symbol'] == ticker and t['lots'] == 1 and t['lo'] <= t['entry'] <= t['hi']
                and t['rr'] >= s['min_rr'] and np.isfinite([t['ret'], t['net']]).all()):
            raise ValueError('inconsistent or overlapping fill: ' + ticker)
        previous = t['exit_date']
    if len(trades) != audit['closed']:
        raise ValueError('closed trade audit: ' + ticker)
    return trades, audit


def run_one(ticker):
    from short_patterns import detect, plan
    f = pd.read_csv(dec.DATA/'history'/(ticker+'.csv.gz'))
    f = f[f.date.isin(dec.CALENDAR) & (f.date <= dec.END)].reset_index(drop=True)
    f['session'] = f.date.map(dec.CALENDAR)
    return backtest(f, ticker, detect, plan)


def metric(rows, fields=FIELDS, years=10):
    x = replay.metric(rows, years)
    return {k:x[k] for k in fields}


def recent(rows):
    # Exclude cross-boundary trades; only signals and exits inside the window.
    return [t for t in rows if dec.CUTS[2] <= t['signal_date'] and t['exit_date'] < dec.CUTS[-1]]


def individual(ticker, rows):
    groups = defaultdict(list)
    for t in rows:
        if t['symbol'] != ticker:
            raise ValueError('mixed stock history')
        groups[t['key']].append(t)
    return dict(**metric(rows, DETAIL), test=metric(recent(rows), years=2),
                byRule={k:metric(g) for k,g in sorted(groups.items())})


def main(folder):
    dec.start(folder)
    meta = json.loads((dec.DATA/'history/summary.json').read_text())
    names = sorted(set(meta['symbols']) - {'00632R.TW', '0050.TW', '^TWII'})
    sessions = [d for d in dec.M.index if dec.CUTS[0] <= d <= dec.END]
    if (meta['snapshot'] != '2026-12-21' or len(names) < 1800 or
            len(sessions) < 2400 or sessions[-1] != dec.END or
            any(not re.fullmatch(r'[0-9]{4}\.TWO?', ticker) for ticker in names) or
            len({n[:4] for n in names}) != len(names)):
        raise ValueError('history coverage or ambiguous stock identifier')
    grouped, stats, audit, all_rows = defaultdict(list), {}, Counter(), []
    with ProcessPoolExecutor(max_workers=3, initializer=dec.start, initargs=(folder,)) as pool:
        for ticker, (rows, counts) in zip(names, pool.map(run_one, names, chunksize=12), strict=True):
            stats[ticker[:4]] = individual(ticker, rows)
            audit.update(counts)
            all_rows.extend(rows)
            for t in rows:
                grouped[t['key']].append(t)
            if len(stats) % 400 == 0:
                print('processed', len(stats), flush=True)
    if not all_rows or len(all_rows) != audit['closed'] or sum(r['n'] for r in stats.values()) != len(all_rows):
        raise ValueError('incomplete audit')
    all_rows.sort(key=lambda t:(t['entry_date'], t['symbol']))
    result = dict(version=1, from_date=dec.CUTS[0], to_date=dec.END, test_from=dec.CUTS[2],
                  snapshot=meta['snapshot'], stocks=len(names), sessions=len(sessions),
                  full=metric(all_rows, DETAIL), test=metric(recent(all_rows), DETAIL, 2),
                  byRule={k:metric(g, DETAIL) for k,g in sorted(grouped.items())},
                  audit=dict(audit), stats=stats)
    print('stocks', len(stats), 'trading', sum(r['n'] > 0 for r in stats.values()),
          'full', result['full'], 'last two years', result['test'])
    replay.archive(grouped, 'short-trades.csv.gz')
    (ROOT/'short-history.json').write_text(
        json.dumps(dec.tidy(result), ensure_ascii=False, allow_nan=False, separators=(',', ':'))+'\n',
        encoding='utf-8')


if __name__ == '__main__':
    main(sys.argv[1])
