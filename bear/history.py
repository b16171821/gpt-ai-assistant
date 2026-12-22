"""Point-in-time price-unit reconstruction for a bounded, offline research run.

python bear/history.py --out "$RUNNER_TEMP/apo-history"
Nothing is uploaded. The universe is today's snapshot, not historical constituents.
"""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import time

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
START, FIRST, END, EXCLUSIVE = '2015-10-01', '2016-12-23', '2026-12-22', '2026-12-23'
BENCHMARKS = ['00632R.TW', '0050.TW', '^TWII']
# Issuer dates, last pre-split trading day and new shares per existing share.
# Yuanta disclosures 20241620 (2024-12-10) and 2025-06-17.
ETF_ACTIONS = {'00632R.TW': ('2024-12-03', '2024-12-11', 1 / 7),
               '0050.TW': ('2025-06-10', '2025-06-18', 4.)}
FIELDS = ['Open', 'High', 'Low', 'Close', 'Volume', 'Adj Close', 'Stock Splits', 'Dividends']
COLS = ['open', 'high', 'low', 'close', 'volume', 'adjclose', 'splits', 'dividends']


def universe(snapshot):
    stocks = {}
    for row in snapshot['stocks']:
        code = str(row['code'])
        if not re.fullmatch('[0-9]{4}', code) or row['market'] not in ('上市', '上櫃'):
            continue
        ticker = code + ('.TW' if row['market'] == '上市' else '.TWO')
        if ticker in stocks:
            raise ValueError('duplicate symbol in snapshot')
        stocks[ticker] = str(row['name'])
    if not stocks:
        raise ValueError('empty universe')
    return {**{t: t.split('.')[0] for t in BENCHMARKS}, **stocks}


def prepare(symbol, frame):
    if frame is None or frame.empty:
        raise ValueError('no history')
    data = frame[FIELDS].copy()
    data.columns = COLS
    index = pd.DatetimeIndex(data.index)
    if index.tz is not None:
        index = index.tz_convert('Asia/Taipei').tz_localize(None)
    data.index = index.normalize()
    data = data.loc[(data.index >= START) & (data.index <= END)].sort_index()
    data = data.dropna(how='all')
    if data.index.has_duplicates:
        raise ValueError('duplicate dates')
    values = data.to_numpy(dtype=float)
    op, hi, lo, cl, vol, adj, events, div = values.T
    valid = (np.isfinite(values).all(axis=1) & (lo > 0) & (hi >= np.maximum(op, cl))
             & (lo <= np.minimum(op, cl)) & (adj > 0) & (events >= 0) & (div >= 0)
             & (vol >= (0 if symbol == '^TWII' else 1)) & (vol == np.floor(vol)))
    if symbol in ETF_ACTIONS:
        last, launch, ratio = ETF_ACTIONS[symbol]
        last, launch = pd.Timestamp(last), pd.Timestamp(launch)
        valid &= ~((data.index > last) & (data.index < launch))
    info = {'invalid': int((~valid).sum()), 'splitSource': 'yfinance'}
    # Account for actions on non-trading days as well. Missing session bars never
    # become synthetic candles. A split on D affects D-1 and earlier only.
    factors = data['splits'].fillna(0).copy()
    if (factors < 0).any() or not np.isfinite(factors).all():
        raise ValueError('invalid split ratio')
    if symbol in ETF_ACTIONS and valid.any():
        ix = data.index[valid]
        if ix[0] < launch:
            if ix[-1] < launch:
                raise ValueError('ETF lacks post-action data')
            in_event = (factors.index > last) & (factors.index <= launch)
            if (factors.loc[~in_event] > 0).any():
                raise ValueError('unexpected additional ETF split')
            before = data.loc[valid & (data.index <= last), 'close']
            after = data.loc[valid & (data.index >= launch), 'close']
            if before.empty or after.empty or not .75 < after.iloc[0] / before.iloc[-1] < 1.25:
                raise ValueError('unverified ETF split normalization')
            if symbol == '0050.TW' and before.index[-1] == pd.Timestamp(last):
                if abs(before.iloc[-1] * ratio - 188.65) > .011:
                    raise ValueError('0050 pre-split close mismatch')
            # Use the issuer's ratio, including when the data vendor rounds 1/7
            # or records the action during the suspension. Keep YF events intact.
            factors.loc[in_event] = 0.
            factors.loc[after.index[0]] = ratio
            info['splitSource'] = 'Yuanta'
    factors = factors.where(factors.ne(0), 1.).shift(-1, fill_value=1.).iloc[::-1].cumprod().iloc[::-1]
    data = data.loc[valid].copy()
    if data.empty:
        raise ValueError('no valid bars')
    mult = factors.loc[data.index].to_numpy()
    if not (np.isfinite(mult).all() and (mult > 0).all()):
        raise ValueError('invalid cumulative split factor')
    # Yahoo Finance history is split-adjusted but not dividend-adjusted in Close.
    # The volume reconstruction can differ by a few shares from the exchange
    # because Yahoo reports whole shares even on the post-split basis.
    for field in COLS[:4]:
        data['raw_' + field] = np.round(data[field].to_numpy() * mult, 5)
    data['raw_volume'] = np.rint(data.volume.to_numpy() / mult).astype('int64')
    data['volume'] = data.volume.astype('int64')
    if symbol != '^TWII' and (data.raw_volume <= 0).any():
        raise ValueError('invalid reconstructed volume')
    dates = data.index.strftime('%Y-%m-%d')
    jump = data.adjclose.pct_change().abs() > .115
    raw_jump = data.close.pct_change().abs() > .15
    gaps = data.index.to_series().diff().dt.days > 14
    info.update(first=dates[0], last=dates[-1], bars=len(data), fullEnd=dates[-1] == END,
                warmup=int((data.index < FIRST).sum()), jumps=dates[jump].tolist(),
                priceJumps=dates[raw_jump].tolist(), gapsOver14d=dates[gaps].tolist(),
                splits={str(d.date()): float(x) for d, x in data.splits[data.splits > 0].items()})
    data.index = dates
    data.index.name = 'date'
    return data, info


def batch_download(tickers, download, workers):
    try:
        return download(' '.join(tickers), start=START, end=EXCLUSIVE, interval='1d',
                        group_by='ticker', auto_adjust=False, actions=True, repair=False,
                        progress=False, threads=workers, timeout=18, ignore_tz=True)
    except Exception as exc:
        print('batch failure:', type(exc).__name__, flush=True)
        return None


def write_summary(out, record):
    temp = out / 'summary.tmp'
    temp.write_text(json.dumps(record, ensure_ascii=False, allow_nan=False, indent=1) + '\n',
                    encoding='utf-8')
    os.replace(temp, out / 'summary.json')


def run(out, snapshot, download, workers=12, batch=72, retries=2, limit=None, sleep=time.sleep):
    out = Path(out).resolve()
    if out == ROOT or ROOT in out.parents:
        raise ValueError('output must be outside the repository')
    out.mkdir(parents=True, exist_ok=True)
    if any(out.glob('*.csv.gz')) or (out / 'summary.json').exists():
        raise ValueError('choose a fresh output directory')
    names = universe(snapshot)
    symbols = list(names)
    if limit is not None:
        symbols = symbols[:limit + len(BENCHMARKS)]
    report = {'source': 'Yahoo Finance via yfinance', 'snapshot': snapshot['meta']['officialDataDate'],
              'start': START, 'firstSignal': FIRST, 'end': END, 'requested': len(symbols),
              'survivorshipBias': True, 'verifiedExchangeVolume': False, 'symbols': {}, 'failed': {}}
    good, failed = report['symbols'], report['failed']
    queue = symbols
    with ThreadPoolExecutor(max_workers=1) as pool:
        for attempt in range(retries + 1):
            if not queue:
                break
            if attempt:
                sleep(6 * attempt)
            width = max(4, batch // (2 ** attempt))
            groups = [queue[i:i+width] for i in range(0, len(queue), width)]
            future = pool.submit(batch_download, groups[0], download, workers)
            for i, group in enumerate(groups):
                response = future.result()
                if i + 1 < len(groups):
                    sleep(.5)
                    future = pool.submit(batch_download, groups[i+1], download, workers)
                for symbol in group:
                    try:
                        if response is None or response.empty:
                            raise ValueError('empty batch')
                        if isinstance(response.columns, pd.MultiIndex):
                            frame = response[symbol]
                        elif len(group) == 1:
                            frame = response
                        else:
                            raise ValueError('ambiguous batch')
                        data, status = prepare(symbol, frame)
                        if not status['fullEnd'] and attempt < retries:
                            raise ValueError('retry incomplete tail')
                    except (ValueError, KeyError, TypeError, IndexError, OverflowError) as exc:
                        failed[symbol] = str(exc)[:150]
                        continue
                    temp = out / (symbol + '.part')
                    data.to_csv(temp, compression={'method':'gzip','compresslevel':1,'mtime':0},
                                float_format='%.10g', lineterminator='\n')
                    os.replace(temp, out / (symbol + '.csv.gz'))
                    good[symbol] = dict(status, name=names[symbol])
                    failed.pop(symbol, None)
                print(f"round {attempt+1} batch {i+1}/{len(groups)} ok={len(good)} missing={len(failed)}",
                      flush=True)
                if i % 5 == 0:
                    write_summary(out, report)
            queue = list(failed)
    report.update(written=len(good), rows=sum(s['bars'] for s in good.values()),
                  completeEnd=sum(s['fullEnd'] for s in good.values()),
                  withWarmup=sum(s['warmup'] >= 240 for s in good.values()),
                  withJumps=sum(bool(s['jumps']) for s in good.values()))
    write_summary(out, report)
    print({k: v for k, v in report.items() if k not in ('symbols','failed')}, flush=True)
    if not good:
        raise RuntimeError('all data requests failed')
    return report


if __name__ == '__main__':
    import yfinance as yf
    cli = ArgumentParser()
    cli.add_argument('--out', type=Path, required=True)
    cli.add_argument('--workers', type=int, default=12)
    cli.add_argument('--batch', type=int, default=72)
    cli.add_argument('--retries', type=int, default=2)
    cli.add_argument('--limit', type=int, help='Optional stock count for smoke tests, plus benchmarks')
    args = cli.parse_args()
    if args.workers < 1 or args.batch < 1 or args.retries < 0 or (args.limit is not None and args.limit < 0):
        cli.error('invalid batch parameters')
    snapshot = json.loads((ROOT / 'data/latest.json').read_text(encoding='utf-8-sig'))
    run(snapshot=snapshot, download=yf.download, **vars(args))
