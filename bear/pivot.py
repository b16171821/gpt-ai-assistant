"""Exploratory 00632R study using known-at-close conditions × next-open gaps.

This is an independent grid on previously reviewed sessions. A close qualifies
the next opening print, never the day's later high/low or close. Neither the
screen nor the reference universe is changed by this research.
"""
from collections import Counter, defaultdict
import json
import sys

import numpy as np

import decade as dec
import replay
from patterns import flags
from rules import lag, roll
from simulator import simulate

SYMBOL = '00632R.TW'
# Percent, in the price of the actual ETF. The outer +/-11% admits both
# exchange limit directions without requiring a gap in the control.
POLICIES = (
    ('開低至少 1% 當日反彈', -11, -1, 3, 1.5, 0),
    ('開低至少 2% 短線反彈', -11, -2, 4, 2, 2),
    ('開高至少 1% 延續', 1, 11, 3, 2, 1),
    ('不限開盤方向當日退出', -11, 11, 3, 1.5, 0),
)
PRESETS = {
    'B13': ('反一開盤對照', '不限制指數方向', '不限制反一方向或波動'),
    'B14': ('臺灣 50 高波動', '指數近 10 日日報酬標準差達 1%', '不限制當日漲跌'),
    'B15': ('反向關係偏離', '近 5 日至少一次指數與反一同漲或同跌', '平盤不算同向'),
    'B16': ('指數短線急漲', '指數高於 5 日線', '指數近 5 日漲幅達 1.5%'),
    'B17': ('指數弱勢延續', '指數低於月線', '指數 5 日線下彎'),
    'B18': ('反一放量擴幅', '反一成交量達前 20 日均量的 1.2 倍', '反一高低價差達昨收的 1%'),
}
COMMON = ['連續 26 個交易日且近期無異常跳價或分割', '反一當日最高價高於最低價',
          '反一前 20 日每日收盤價乘成交量，平均達 3,000 萬元']


def environments(f, m):
    """All vectors are aligned to the ETF's sessions. Use adjusted prices here."""
    x = m.x.reindex(f.date).to_numpy(float)
    c, h, l, v = (f[k].to_numpy(float) for k in ('close', 'high', 'low', 'volume'))
    valid = np.logical_and.reduce([np.isfinite(z) & (z > 0) for z in (x, c, h, l, v)])
    clean = roll(valid.astype(float), 26, 'min') == 1
    with np.errstate(invalid='ignore', divide='ignore'):
        ret = x/lag(x)-1
    same = ((x-lag(x)) * (c-lag(c))) > 0
    ma5 = roll(x, 5)
    return {
        'B13': clean,
        'B14': clean & (roll(ret, 10, 'std') >= .01),
        'B15': clean & (roll(same.astype(float), 5, 'max') > 0),
        'B16': clean & (x > ma5) & (x >= lag(x, 5)*1.015),
        'B17': clean & (x < roll(x, 20)) & (ma5 < lag(ma5)),
        'B18': clean & (v >= 1.2*lag(roll(v, 20))) & (h-l >= .01*lag(c)),
    }


def entries(f, indices, policy):
    c, o = f.raw_close.to_numpy(float), f.raw_open.to_numpy(float)
    seq = []
    for i in indices:
        plan = replay.terms(policy, c[i], o[i+1], True)
        if plan:
            seq.append(dict(i=int(i), **plan))
    return seq


def evaluate(f, m, save=False):
    if len(f) < 26 or not f.date.is_monotonic_increasing or not f.date.is_unique:
        raise ValueError('00632R session history')
    eligible, _ = flags(f, m, True)
    eligible &= (f.date.to_numpy() >= dec.CUTS[0]) & (f.date.to_numpy() < dec.CUTS[-1])
    eligible[-1] = False
    groups, regimes, results = {}, {}, {}
    for code, env in environments(f, m).items():
        ix = np.flatnonzero(eligible & env)
        name, first, second = PRESETS[code]
        regimes[code] = dict(label=name, days=len(ix))
        for num, policy in enumerate(POLICIES, 1):
            key = f'{code}-{num}P'
            seq = entries(f, ix, policy)
            audit = Counter(signals=len(ix), outside_range=len(ix)-len(seq))
            title, lo, hi, stop, target, hold = policy
            rows = (simulate(f, seq, symbol=SYMBOL, etf=True, audit=audit) if hold
                    else replay.intraday(f, seq, SYMBOL, True, audit))
            if audit['closed'] != len(rows):
                raise ValueError(key)
            groups[key] = rows
            ann = defaultdict(list)
            for t in rows:
                ann[replay.year(t['entry_date'])].append(t)
            exit_rule = f'持滿 {hold} 日後次日開盤退' if hold else '未觸價當天收盤退'
            detail = (f'{title}｜反一開盤較前收 {lo:+g}% 至 {hi:+g}%，'
                      f'依開盤價設停損 {stop:g}%，目標 {target:g}%，{exit_rule}')
            item = dict(key=key, base_key=f'{code}-{num}', regime=code, side='etf',
                        name=name, labels=COMMON+[first, second], policy=policy, exit_label=detail,
                        examples=[dict(t, market='ETF') for t in rows[-3:]], audit=dict(audit),
                        annual={y:replay.metric(ann[y], 1) for y in replay.YEARS},
                        selected=False, **replay.periods(rows))
            reasons = replay.assess(item)
            item.update(qualified=not reasons, reasons=reasons)
            results[key] = item
    if save:
        replay.archive(groups, 'pivot-trades.csv.gz')
    walk = {side:replay.folds(groups, side) for side in ('stock', 'etf')}
    for step in walk['etf']['steps']:
        if step['key']:
            results[step['key']]['selected'] = True
    return dict(version=4, experimental=True, from_date=dec.CUTS[0], to_date=f.date.iat[-1],
                regimes=regimes, results=results, walk=walk)


def main(folder):
    dec.start(folder)
    meta = json.loads((dec.DATA/'history/summary.json').read_text())
    universe = set(meta['symbols'])-{'00632R.TW', '^TWII', '0050.TW'}
    sessions = [d for d in dec.M.index if dec.CUTS[0] <= d <= dec.END]
    if meta['snapshot'] != '2026-12-21' or len(universe) != 1883 or len(sessions)<2400 or sessions[-1] != dec.END:
        raise ValueError('history coverage')
    f = dec.inverse(dec.DATA/'inverse_history/inverse.csv')
    missing = sorted(set(sessions)-set(f.date))
    if missing != ['2024-12-04','2024-12-05','2024-12-06','2024-12-09','2024-12-10'] or not f.date.isin(dec.M.index).all():
        raise ValueError('unexpected ETF gaps')
    f['session'] = f.date.map(dec.CALENDAR)
    report = evaluate(f, dec.M, save=True)
    report.update(universe=meta['snapshot'], stocks=len(universe), sessions=len(sessions),
                  etf_sessions=len(sessions)-len(missing), min_coverage=1, max_coverage=1)
    body = json.dumps(dec.tidy(report), ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    (replay.ROOT/'pivot.json').write_text(body+'\n', encoding='utf-8')
    for key, row in report['results'].items():
        print(key, 'n', row['full']['n'], 'win', row['full']['win_rate'],
              'ret', row['full']['mean_ret'], 'pass', row['qualified'])


if __name__ == '__main__':
    main(sys.argv[1])
