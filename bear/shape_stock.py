"""Close-confirmed bearish structures. Emit nominal levels, never assumed fills.

Use adjusted OHLC for geometry and the signal day's own raw/adjusted ratio
for all quoted levels. The calling runner applies ticks, budgets, net reward
and next-session execution. No centred extrema, final-day data or benchmark
regime is required. A flat neckline is used for both reversal patterns.
"""
import numpy as np
from rules import lag, roll

NAMES = {
    'M1': 'M 頭跌破頸線',
    'M2': '頭肩頂跌破頸線',
    'M3': '箱底失守',
    'M4': '跌破箱底後回抽失敗',
    'M5': '空頭旗形續跌',
}
RULES = {
    'M1': '前 30 日兩峰近高、隔至少 6 天，首次收破峰間低點。目標由頸線下量較低峰至谷底的高度，停損在頸線上半個平均真實波幅。',
    'M2': '前 36 日中峰高、雙肩近高，兩谷近低。首次收破較低谷，目標由該頸線下量頭部高度，停損在頸線上半個平均真實波幅。',
    'M3': '前 20 日箱體前後半段高低點相近，收盤跌破箱底。目標由箱底下量一個箱高，停損在箱底上半個平均真實波幅。',
    'M4': '箱底跌破後 1 至 5 日內首次回測，盤中碰回箱底後收黑，收盤仍在箱底下。目標沿用原箱高，停損在回抽高點上方。',
    'M5': '急跌後反彈整理 4 日，回檔不到旗桿三分之二，收盤跌穿旗底。由旗底下量旗桿跌幅，停損在旗面高點上方。',
}


def setups(f, m):
    """Return {rule: [{i, stop, target, level, hold}]} in bar order."""
    out = {key: [] for key in NAMES}
    if len(f) < 65:
        return out

    def col(key):
        return f[key].to_numpy(float)

    c, raw, session = (col(k) for k in ('adjclose', 'raw_close', 'session'))
    with np.errstate(invalid='ignore', divide='ignore'):
        scale, unit = c / col('close'), raw / c
        jumps = np.abs(c / lag(c) - 1) > .11
    o, h, l = (col(k) * scale for k in ('open', 'high', 'low'))
    p = lag(c)
    value = raw * col('raw_volume')
    valid = np.isfinite(c + raw + o + h + l + value + session) & (l > 0) & (value > 0)
    valid &= (l <= np.minimum(o, c) + 1e-9) & (h >= np.maximum(o, c) - 1e-9)
    ok = (roll(valid.astype(float), 65, 'min') == 1) & (h > l)
    broken = (session - lag(session) != 1) | jumps | (col('splits') != 0)
    ok &= roll(broken.astype(float), 64, 'max') == 0
    ok &= (lag(roll(value, 20)) >= 30e6) & (value >= 50e6)
    atr = lag(roll(np.maximum(h, p) - np.minimum(l, p), 14))
    ok &= atr > 0

    def emit(key, idx, levels, stops, targets, hold=10):
        good = (np.isfinite(levels + stops + targets) & (targets > 0) &
                (targets < c[idx]) & (c[idx] < levels) & (stops > c[idx]))
        for i, neck, stop, target in zip(idx[good], levels[good], stops[good], targets[good]):
            out[key].append(dict(i=int(i), level=float(neck * unit[i]),
                                 stop=float(stop * unit[i]), target=float(target * unit[i]),
                                 hold=hold))

    # Candidate bars must close below yesterday's low. Find distinct extrema
    # in chronological blocks and measure actual troughs *between* the peaks.
    ix = np.flatnonzero(ok & (c < lag(l)))
    if ix.size:
        t = np.arange(-36, 0)
        w = ix[:, None] + t
        highs, lows, closes = h[w], l[w], c[w]
        a = atr[ix]
        j = np.arange(len(ix))

        def peak(start, end):
            k = start + np.argmax(highs[:, 36+start:36+end], axis=1)
            return k, highs[j, k]

        def trough(start, end):
            inside = (t > start[:, None]) & (t < end[:, None])
            val = np.min(np.where(inside, lows, np.inf), axis=1)
            return np.where(np.isfinite(val), val, np.nan)

        def first_break(right, neck):
            after = np.where(t >= right[:, None], closes, np.inf)
            return (np.min(after, axis=1) >= neck) & (c[ix] < neck)

        d1, left = peak(-30, -15)
        d2, right = peak(-15, -1)
        line = trough(d1, d2)
        height = np.minimum(left, right) - line
        mask = ((d2 - d1 >= 6) & (np.abs(left - right) <= 1.5*a) &
                (height >= 2*a) & (left > c[ix-36] + a) & first_break(d2, line))
        emit('M1', ix[mask], line[mask], (line + .5*a)[mask], (line - height)[mask])

        dl, left = peak(-36, -24)
        dh, head = peak(-24, -12)
        dr, right = peak(-12, -1)
        g1, g2 = trough(dl, dh), trough(dh, dr)
        line = np.minimum(g1, g2)
        mask = ((dh-dl >= 4) & (dr-dh >= 4) & (head > np.maximum(left, right) + a) &
                (np.abs(left-right) <= 1.5*a) & (np.abs(g1-g2) <= a) &
                (np.minimum(left, right) > np.maximum(g1, g2) + a) &
                (left > c[ix-42] + a) & first_break(dr, line))
        emit('M2', ix[mask], line[mask], (line + .5*a)[mask], (2*line - head)[mask])

    # The floor and ceiling exclude the breakout bar. Retests keep the same
    # box even after new lows would have changed a rolling support estimate.
    floor2, top2 = lag(roll(l, 10, 'min')), lag(roll(h, 10, 'max'))
    floor1, top1 = lag(floor2, 10), lag(top2, 10)
    floor, top = np.minimum(floor1, floor2), np.maximum(top1, top2)
    broke = ((np.abs(floor1-floor2) <= atr) & (np.abs(top1-top2) <= 1.5*atr) &
             (top-floor >= 2*atr) & (c < floor) & (h > l))
    ix = np.flatnonzero(ok & broke)
    emit('M3', ix, floor[ix], (floor + .5*atr)[ix], (2*floor - top)[ix])
    seen = np.zeros(len(c), bool)
    for d in range(1, 6):
        neck = lag(floor, d)
        hit = (lag(broke, d) == 1) & (h >= neck) & (c < neck) & (c < o)
        if d > 1:
            hit &= lag(roll(h, d-1, 'max')) < neck
        ix = np.flatnonzero(ok & hit & ~seen)
        emit('M4', ix, neck[ix], (h + .25*atr)[ix], (2*neck - lag(top, d))[ix])
        seen |= hit
    out['M4'].sort(key=lambda s: s['i'])

    # The pole is the drop from a prior high to the close five bars ago.
    # The four-bar rebound must not erase most of that drop.
    base = lag(c, 5)
    pole = lag(roll(h, 8, 'max'), 6) - base
    low, high = lag(roll(l, 4, 'min')), lag(roll(h, 4, 'max'))
    flag = ((pole >= 3*atr) & (p > base) & (high-base <= 2*pole/3) &
            (high-low < pole) & (c < low))
    ix = np.flatnonzero(ok & flag)
    emit('M5', ix, low[ix], (high + .1*atr)[ix], (low - pole)[ix], hold=8)
    return out
