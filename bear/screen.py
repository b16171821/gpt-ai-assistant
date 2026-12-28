"""Attach same-session research diagnostics to the already validated report.

Chart candles are limited to validated research names on the close's basis.
No other source fields, watch lists or account state enter experiments.
The original report controls, including the normal-risk list, remain separate.
"""
import argparse
from datetime import date
import json
import math
from pathlib import Path
import re

import numpy as np
import pandas as pd

from patterns import current
from rules import bench, etf_signals, stock_signals, tick
from shape_study import NAMES, daily
from inverse_v2 import daily as inverse_v2_daily


def _day(s):
    try:
        d = date.fromisoformat(s)
        return d if d.isoformat() == s and d.weekday() < 5 else None
    except (TypeError, ValueError):
        return None


def _number(x):
    if isinstance(x, (int, float, np.number)) and not isinstance(x, bool) and math.isfinite(x):
        return float(x)
    return None


def _valid(rows, day, minimum):
    if not isinstance(rows, list) or len(rows) < minimum:
        return False
    previous = None
    for row in rows:
        if not isinstance(row, dict):
            return False
        d = _day(row.get('date'))
        if not d or (previous and not 1 <= (d - previous).days <= 15):
            return False
        if (_number(row.get('close')) or 0) <= 0:
            return False
        previous = d
    return rows[-1]['date'] == day


def _frame(rows, reference, tw_dates, etf=False):
    """collect.py already converts OHLC to today's price basis and rejects splits."""
    if not _valid(rows, tw_dates[-1], 26 if etf else 110):
        return None
    dates = [r['date'] for r in rows]
    common = min(len(dates), len(tw_dates))
    if dates[-common:] != tw_dates[-common:]:
        return None
    if (_number(reference) or 0) <= 0 or abs(rows[-1]['close'] - reference) > .005001:
        return None
    fields = ['open', 'high', 'low', 'close', 'volume']
    for b in rows:
        if not all((_number(b.get(k)) or 0) > 0 for k in fields):
            return None
        if not (b['low'] <= min(b['open'], b['close']) <= max(b['open'], b['close']) <= b['high']):
            return None
        if b.get('splits', 0) != 0:
            return None
    if rows[-1]['high'] == rows[-1]['low']:
        return None
    f = pd.DataFrame(rows, columns=['date', *fields])
    if f.close.pct_change().abs().gt(.12 if etf else .11000001).any():
        return None
    if (f.close * f.volume).iloc[-21:-1].mean() < 30_000_000:
        return None
    # Historical candles are already on the latest close's price basis.
    # Aliases serve signal construction only, never historical fills or P&L.
    return f.assign(adjclose=f.close, raw_close=f.close, raw_volume=f.volume,
                    raw_open=f.open, raw_high=f.high, raw_low=f.low,
                    dividends=0., splits=0., session=np.arange(len(f)))


def _normal(risk, day):
    if not isinstance(risk, dict):
        return set()
    meta = risk.get('meta')
    codes = risk.get('normalCodes')
    if not isinstance(meta, dict) or not isinstance(codes, list):
        return set()
    health = meta.get('sourceHealth')
    if (meta.get('strategyDataDate') != day or meta.get('evaluatedDate') != day or
            not isinstance(health, dict) or health.get('TWSE') is not True or health.get('TPEX') is not True):
        return set()
    return {s for s in codes if isinstance(s, str) and re.fullmatch('[0-9]{4}', s)}


def _latest(f, market, etf=False):
    # The lower-ratio control S6/E6 and existing S0/E0 never enter this field.
    fn = etf_signals if etf else stock_signals
    with np.errstate(invalid='ignore', divide='ignore'):
        latest = fn(f, market, len(f)-1, screen=True)[2]
    result = {}
    for idx in range(1, 6):
        key = ('E' if etf else 'S') + str(idx)
        if key not in latest:
            continue
        item = latest[key]
        flags = item['flags']
        if len(flags) != 5 or not all(isinstance(x, (bool, np.bool_)) for x in [*flags, item['market']]):
            continue
        plan = item.get('plan')
        if plan is not None:
            plan = {k: _number(plan.get(k)) for k in ('lo', 'hi', 'stop', 'target', 'hold', 'min_rr', 'rr')}
            if (not all(v is not None and v > 0 for v in plan.values()) or
                    plan['lo'] > plan['hi'] or plan['min_rr'] < 2 or plan['rr'] < plan['min_rr'] or
                    not plan['hold'].is_integer()):
                continue
            plan['hold'] = int(plan['hold'])
        if bool(flags[-1]) != bool(plan):
            continue
        row = dict(flags=list(map(bool, flags)), market=bool(item['market']),
                   plan=plan, watch=_number(item.get('watch')))
        if not etf:
            row.update(vr=_number(item.get('vr')), adx=_number(item.get('adx')))
        result[key] = row
    return result


def _shapes(f, market, etf=False):
    """Publish only valid, close-anchored research levels, never readiness."""
    plans = []
    with np.errstate(invalid='ignore', divide='ignore'):
        rows = daily(f, market, etf=etf)
    for item in rows:
        key = item.get('key')
        if not isinstance(key, str) or key not in NAMES or not key.startswith('I' if etf else 'M'):
            continue
        p = {k: _number(item.get(k)) for k in ('entry', 'lo', 'hi', 'target', 'stop', 'hold', 'rr', 'level')}
        if not all(v is not None and v > 0 for v in p.values()) or not p['hold'].is_integer() or p['rr'] < 2:
            continue
        if any(p[k] != tick(p[k], etf) for k in ('entry', 'lo', 'hi', 'target', 'stop')):
            continue
        lower, upper = (p['stop'], p['target']) if etf else (p['target'], p['stop'])
        if not lower < p['lo'] <= p['entry'] <= p['hi'] < upper:
            continue
        if (etf and p['lo'] <= p['level']) or (not etf and p['hi'] >= p['level']):
            continue
        if abs(p['entry'] - f.raw_close.iloc[-1]) > .005001:
            continue
        p['hold'] = int(p['hold'])
        plans.append(dict(key=key, **p))
    return plans


def _chart(f, etf=False):
    """One dated OHLC trace per verified name. Never export the full source."""
    view = f if etf else f.tail(60)
    return [[day, *(round(float(v), 4) for v in prices)]
            for day, *prices in view[['date', 'open', 'high', 'low', 'close']].itertuples(
                index=False, name=None)]


def build(quotes, report, risk=None):
    day = report['date']
    if not _day(day) or day != quotes.get('date'):
        raise ValueError('原報告與研究行情日期不符')
    result = {'asOf':day, 'stocks':{}, 'etf':{}}
    ix = quotes.get('tw50')
    state = report.get('market')
    if (not _valid(ix, day, 26) or not isinstance(state, dict) or state.get('ready') is not True
            or (_number(state.get('close')) or 0) <= 0 or abs(ix[-1]['close'] - state['close']) > .005001):
        return result
    index = pd.DataFrame(ix, columns=['date', 'close'])
    if index.close.pct_change().abs().gt(.12).any():
        return result
    market = bench(index)
    days = index.date.tolist()
    result['patterns'] = {}
    result.update(shapeVersion=1, shapes={}, shapeCharts={})
    normal = _normal(risk, day)
    bars = quotes.get('bars')
    if isinstance(bars, dict):
        for row in report.get('rows') or []:
            code = row.get('code')
            if (code not in normal or row.get('liquid') is not True or row.get('history') is not True
                    or row.get('reason') == '處置或風險狀態待核'):
                continue
            f = _frame(bars.get(code), row.get('close'), days)
            if f is not None:
                shapes = _shapes(f, market)
                if shapes:
                    result['shapes'][code] = shapes
                latest = _latest(f, market)
                if latest:
                    result['stocks'][code] = latest
                    result['patterns'][code] = current(f, market)
                if shapes or code in result['patterns']:
                    result['shapeCharts'][code] = _chart(f)
    ref = report.get('etf')
    if isinstance(ref, dict) and ref.get('code') == '00632R' and ref.get('history') is True:
        f = _frame(quotes.get('etf'), ref.get('close'), days, etf=True)
        if f is not None:
            shapes = _shapes(f, market, etf=True)
            if shapes:
                result['shapes']['00632R'] = shapes
            result['etf'] = _latest(f, market, etf=True)
            result['patterns']['00632R'] = current(f, market, True)
            result['inverseV2'] = {'version':2, 'asOf':day, 'plans':inverse_v2_daily(f, market)}
            result['shapeCharts']['00632R'] = _chart(f, etf=True)
    return result


def publish(quotes_path, report_path):
    def read(path):
        return json.loads(path.read_text(encoding='utf-8-sig'))
    quotes, report = read(quotes_path), read(report_path)
    risk_path = report_path.parent.parent / 'data' / 'disposition_risk.json'
    risk = read(risk_path) if risk_path.exists() else None
    experiments = build(quotes, report, risk)
    report['experiments'] = experiments
    content = json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    temp = report_path.with_suffix('.screen.tmp')
    temp.write_text(content + '\n', encoding='utf-8')
    temp.replace(report_path)
    return experiments


def remember(report_path):
    """Freeze signal-day candles by day, without storing portfolios or future bars."""
    body = json.loads(report_path.read_text(encoding='utf-8'))
    day = body['date']
    exp = body['experiments']
    if (_day(day) is None or exp.get('asOf') != day or exp.get('shapeVersion') != 1
            or not exp.get('shapeCharts')):
        return False
    folder = report_path.parent / 'shape-log'
    folder.mkdir(exist_ok=True)
    daily_file = folder / (day + '.json')
    signals = []
    for r in [*body['rows'], body.get('etf')]:
        if not r or r['code'] not in exp['shapes']:
            continue
        code = r['code']
        bars = exp['shapeCharts'][code]
        if bars[-1][0] != day or any(b[0] > day for b in bars):
            raise ValueError('unverified candle date')
        signals.append(dict(code=code,name=r.get('name',''),market=r.get('market',''),
                            close=r['close'],plans=exp['shapes'][code],bars=bars))
    def write(p,obj):
        p.write_text(json.dumps(obj,allow_nan=False,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    if not daily_file.exists():
        write(daily_file,dict(date=day,signals=signals))
    days = sorted([p.stem for p in folder.glob('*.json') if _day(p.stem)], reverse=True)
    write(folder/'index.json',days)
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('quotes', type=Path)
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    exp = publish(args.quotes, args.report)
    if args.report.name == 'report.json' and args.report.parent.name == 'bear':
        remember(args.report)
    print(exp['asOf'], '研究試算個股', len(exp['stocks']), '反一規則', len(exp['etf']),
          '形態標的', len(exp.get('shapes', {})))
