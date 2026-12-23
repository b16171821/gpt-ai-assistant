"""End-of-session 00632R chart structures, measured in the fund's own prices.

The Taiwan 50 close only confirms direction. Projected exits are hypotheses.
A signal on session i is available only after that close, never an entry.
All lookbacks fit the 32-session daily input. Opening filters, quote rounding,
position sizing and execution are left to the common caller.
"""
import numpy as np


NAMES = {
    'I1': '箱頂突破',
    'I2': '突破回踩',
    'I3': 'W 底過頸線',
    'I4': '上升旗形',
    'I5': '假跌破收復',
    'I6': 'N 字回升',
}
RULES = {
    'I1': '指數跌至前五日均價下方，反一收過前 12 日箱頂。箱頂加一個箱高為目標，跌回箱內停損。',
    'I2': '指數轉弱，反一突破十日箱頂後五日內回測守住。目標為箱頂加箱高，停損設在回測低點下方。',
    'I3': '指數轉弱，反一兩個相近低點之間有明顯反彈，首次收過頸線。目標為頸線加底深，跌回頸線下停損。',
    'I4': '指數轉弱，反一急升後整理二至五日再突破。旗底加旗桿高度為目標，跌破旗底停損。',
    'I5': '指數轉弱，反一盤中跌破前十日低點後收復。目標為原區間高點，停損設在當日低點下方。',
    'I6': '指數轉弱，反一先漲後回檔，低點墊高再收過昨日高點。回檔底加前波漲幅為目標，跌破回檔底停損。',
}


def setups(f, m):
    """Return dated geometry in unadjusted units, no next-open information."""
    out = {key: [] for key in NAMES}
    if not f.date.is_monotonic_increasing or not f.date.is_unique:
        raise ValueError('00632R dates must be sorted and unique')
    if not m.index.is_monotonic_increasing or not m.index.is_unique:
        raise ValueError('Taiwan 50 dates must be sorted and unique')
    if len(f) < 26:
        return out
    loc = m.index.get_indexer(f.date)
    x = m.x.reindex(f.date).to_numpy(float)
    o, h, l, c, raw, v, split, s = (f[k].to_numpy(float) for k in (
        'open', 'high', 'low', 'close', 'raw_close', 'raw_volume', 'splits', 'session'))
    valid = np.logical_and.reduce([np.isfinite(a) & (a > 0) for a in (o, h, l, c, raw, v, x)])
    valid &= (h >= np.maximum(o, c)) & (l <= np.minimum(o, c)) & (loc >= 0)
    ratio = np.divide(raw, c, out=np.zeros_like(c), where=c > 0)
    amount = raw*v
    for i in range(25, len(f)):
        window = slice(i-25, i+1)
        if (not valid[window].all() or h[i] <= l[i] or
                np.any(np.diff(s[window]) != 1) or np.any(np.diff(loc[window]) != 1) or
                np.any(split[window] != 0) or
                not np.allclose(ratio[window], ratio[i], rtol=1e-6, atol=0) or
                np.any(abs(np.diff(c[window])) > .11*c[i-25:i]) or
                np.any(abs(np.diff(x[window])) > .12*x[i-25:i]) or
                np.mean(amount[i-20:i]) < 30e6):
            continue
        if x[i] >= x[i-1] or c[i] <= c[i-1]:
            continue
        # Volatility pad is a quarter of the previous 14 sessions' mean true
        # range. Today's extremes never widen the pad on a breakout.
        atr = np.mean(np.maximum(h[i-14:i], c[i-15:i-1]) - np.minimum(l[i-14:i], c[i-15:i-1]))
        if atr <= 0:
            continue
        pad = atr/4

        def emit(key, level, floor, target, hold=5):
            stop = floor-pad
            if 0 < stop < c[i] < target and level > 0:
                out[key].append(dict(i=i, stop=float(stop*ratio[i]), target=float(target*ratio[i]),
                                     level=float(level*ratio[i]), hold=hold))

        # A resistance level must be locked before the breakout candle.
        top, bottom = max(h[i-12:i]), min(l[i-12:i])
        if x[i] < np.mean(x[i-5:i]) and c[i] > top:
            emit('I1', top, top, top + (top-bottom))

        # Most recent prior breakout only. A failed close cannot be revived.
        for j in range(i-1, i-6, -1):
            lid = max(h[j-10:j])
            if c[j] <= lid:
                continue
            if min(c[j:i+1]) >= lid and l[i] <= lid+pad and c[i] > lid:
                emit('I2', lid, min(l[i], lid), lid + (lid-min(l[j-10:j])))
            break

        # The two lows must be local troughs already confirmed before i.
        # A second dip is at least four sessions after the first, and a
        # prior close above the intervening peak consumes that neckline.
        a = i-20 + int(np.argmin(l[i-20:i-9]))
        b = i-9 + int(np.argmin(l[i-9:i-1]))
        if (b-a >= 4 and l[a] <= min(l[a-1], l[a+1]) and l[b] <= min(l[b-1], l[b+1])
                and abs(l[a]-l[b]) <= atr):
            neck = max(h[a+1:b])
            if neck-max(l[a], l[b]) >= atr and max(c[b:i]) <= neck < c[i]:
                emit('I3', neck, neck, neck+(neck-min(l[a], l[b])))

        # The flagpole ends before the consolidation begins. The flag
        # retraces no more than half of that measured move.
        for width in range(2, 6):
            j = i-width-1
            pole = h[j] - min(l[j-6:j])
            flag_top, flag_low = max(h[j+1:i]), min(l[j+1:i])
            if (pole >= 2*atr and h[j] >= max(h[j-6:i]) and flag_low >= h[j]-pole/2
                    and h[i-1] <= h[j+1] and c[i] > flag_top):
                emit('I4', flag_top, flag_low, flag_low+pole)
                break

        support = min(l[i-10:i])
        if l[i] < support < c[i] and c[i] > o[i]:
            emit('I5', support, l[i], max(h[i-10:i]), hold=3)

        # N-shaped continuation: previous up-leg, identifiable higher low,
        # and first recovery above yesterday's high, still below the swing high.
        peak = i-8 + int(np.argmax(h[i-8:i-2]))
        base = min(l[i-15:peak])
        trough = min(l[peak+1:i])
        if (h[peak] >= max(h[i-15:i]) and h[peak]-base >= 2*atr
                and base < trough <= h[peak]-pad and l[i] >= trough
                and c[i-1] <= h[i-2] and h[i-1] < c[i] < h[peak]):
            emit('I6', trough, trough, trough + (h[peak]-base))
    return out
