"""Taiwan 50 / 00632R daily-close research hypotheses, no fills or ranking.

x is the TAI50I price index, not the inverse of a multi-day fund return.
Use 00632R's own split-normalised OHLC and volume. Never compare index and
ETF price levels directly. All thresholds below are hypotheses to test.
"""

import numpy as np

LABELS = {
    'B01': ['指數收跌對照', '指數收跌', '指數跌幅小於 4%', '反一收盤不低於昨收',
            '反一量達前 20 日均量的三成', '反一距 5 日線不超過 5%'],
    'B02': ['急漲後拉回假說', '指數站上月線', '指數 3 日漲至少 1% 或 5 日漲至少 2%',
            '指數距 10 日收盤高點不超過 1%', '反一低於 5 日線', '反一當日跌幅小於 4%'],
    'B03': ['短高假突破', '指數前 3 日內曾收高於當時前 5 日最高收盤',
            '今日收回最近一次突破關卡下方或線上', '指數單日跌幅小於 3%',
            '反一收盤不低於開盤或昨收', '反一未超過月線 7%'],
    'B04': ['月線轉弱', '指數低於月線', '指數 5 日線下彎', '指數月線下彎或近 3 日跌破月線',
            '反一高於 5 日線', '指數距月線下方不超過 6%'],
    'B05': ['反一低檔量價背離', '反一低於月線', '反一收盤距近 10 日最低收盤不超過 2%',
            '反一 5 日價格下跌', '反一近 5 日收盤位置加權成交量合計為正', '指數單日漲幅小於 3%'],
    'B06': ['連跌延續', '指數今日收跌', '前兩日指數至少一天收跌', '指數低於 5 日線',
            '指數 3 日跌幅小於 5%', '反一收盤高於 3 日前'],
    'B07': ['短箱跌破', '指數收低於前 5 日最低收盤', '指數單日跌幅小於 4%',
            '反一收盤高於昨收', '反一量達前 20 日均量的一半', '反一收盤位置達當日振幅 20%（最低價為 0%）'],
    'B08': ['弱勢反彈', '指數低於月線或月線下彎', '指數今日收漲', '指數低於 10 日前',
            '反一今日跌幅小於 3%', '反一距月線下方不超過 3% 或仍在月線上'],
    'B09': ['反一測試前高', '反一最高價達前 5 日高點的 99.5%', '反一收盤不低於昨收',
            '反一量達前 20 日均量的七成', '反一收在當日振幅上半部', '反一單日漲幅小於 4%'],
    'B10': ['反一支撐回測', '反一 5 日線高於月線', '反一最低價觸及 5 日線上方 0.5% 內或更低',
            '反一收盤至少為月線的 99%', '反一量不超過前 20 日均量的 1.5 倍',
            '指數收盤不高於前 5 日最高收盤'],
    'B11': ['高檔動能衰退', '指數站上月線', '指數距 20 日最高收盤不超過 2%',
            '指數 3 日漲幅低於之前 3 日', '指數今日漲幅小於 0.5%',
            '反一收盤位置達當日振幅 30%（最低價為 0%）'],
    'B12': ['反一跳空回升', '反一開盤低於昨收', '反一收盤高於開盤',
            '反一收在當日振幅上半部', '反一量達前 20 日均量的一半', '指數單日跌幅小於 3%'],
}


def _roll(values, length, reducer=np.mean):
    """Fixed-window reduction, independent of the prefix length and warm-up."""
    result = np.full(len(values), np.nan)
    if len(values) >= length:
        windows = np.lib.stride_tricks.sliding_window_view(values, length)
        result[length-1:] = reducer(windows, axis=1)
    return result


def _lag(values, n=1):
    out = np.full(len(values), np.nan)
    out[n:] = values[:-n]
    return out


def setups(f, m):
    """Return a tuple of five boolean vectors per preset, aligned to f.date."""
    if not f.date.is_monotonic_increasing or not f.date.is_unique:
        raise ValueError('00632R dates must be unique and sorted')
    if not m.index.is_monotonic_increasing or not m.index.is_unique:
        raise ValueError('index dates must be unique and sorted')
    ix = m.index.get_indexer(f.date)
    x = m.x.reindex(f.date).to_numpy(float)
    o, h, l, c, v = (f[k].to_numpy(float) for k in ('open', 'high', 'low', 'close', 'volume'))
    valid = np.logical_and.reduce([np.isfinite(z) & (z > 0) for z in (x, o, h, l, c, v)])
    valid &= (ix >= 0) & (h >= np.maximum(o, c)) & (l <= np.minimum(o, c))
    clean = (_roll(valid.astype(float), 26, np.min) == 1) & (ix - _lag(ix, 25) == 25)
    clean &= h > l

    x5, x20 = _roll(x, 5), _roll(x, 20)
    c5, c20 = _roll(c, 5), _roll(c, 20)
    prev_x, prev_c = _lag(x), _lag(c)
    # Each break locks its preceding range. A later break supersedes the older one.
    lid = _lag(_roll(x, 5, np.max))
    broken = np.where(x > lid, lid, np.nan)
    level = np.full(len(x), np.nan)
    for distance in (3, 2, 1):
        old = _lag(broken, distance)
        level = np.where(np.isfinite(old), old, level)
    # No ETF intraday high or low is imputed for the Taiwan 50 price index.
    close_pos = np.divide(c-l, h-l, out=np.full(len(x), .5), where=h > l)
    signed_volume = _roll((2*close_pos-1)*v, 5, np.sum)
    prev_volume = _lag(_roll(v, 20))
    cross = (x < x20) & (prev_x >= _lag(x20))
    recent_cross = _roll(cross.astype(float), 3, np.max) == 1
    masks = {
        'B01': (x < prev_x, x > .96*prev_x, c >= prev_c, v >= .3*prev_volume,
                np.abs(c-c5) <= .05*c5),
        'B02': (x > x20, (x >= 1.01*_lag(x, 3)) | (x >= 1.02*_lag(x, 5)),
                x >= .99*_roll(x, 10, np.max), c < c5, c > .96*prev_c),
        'B03': (np.isfinite(level), x <= level, x > .97*prev_x,
                (c >= o) | (c >= prev_c), c <= 1.07*c20),
        'B04': (x < x20, x5 < _lag(x5), (x20 < _lag(x20)) | recent_cross,
                c > c5, x >= .94*x20),
        'B05': (c < c20, c <= 1.02*_roll(c, 10, np.min), c < _lag(c, 5),
                signed_volume > 0, x < 1.03*prev_x),
        'B06': (x < prev_x, (prev_x < _lag(x, 2)) | (_lag(x, 2) < _lag(x, 3)),
                x < x5, x > .95*_lag(x, 3), c > _lag(c, 3)),
        'B07': (x < _lag(_roll(x, 5, np.min)), x > .96*prev_x,
                c > prev_c, v >= .5*prev_volume, close_pos >= .2),
        'B08': ((x < x20) | (x20 < _lag(x20)), x > prev_x, x < _lag(x, 10),
                c > .97*prev_c, c >= .97*c20),
        'B09': (h >= .995*_lag(_roll(h, 5, np.max)), c >= prev_c, v >= .7*prev_volume,
                close_pos >= .5, c < 1.04*prev_c),
        'B10': (c5 > c20, l <= 1.005*c5, c >= .99*c20, v <= 1.5*prev_volume, x <= lid),
        'B11': (x > x20, x >= .98*_roll(x, 20, np.max),
                x*_lag(x, 6) < _lag(x, 3)**2, x < 1.005*prev_x, close_pos >= .3),
        'B12': (o < prev_c, c > o, close_pos >= .5, v >= .5*prev_volume, x > .97*prev_x),
    }
    return {key: tuple(clean & flag for flag in flags) for key, flags in masks.items()}
