"""Stock short hypotheses. Five close-only conditions per setup.

A01 borrows the breakout candle and locked neckline from apo_five_lights.
These are research definitions, not performance claims. Price/volume
inputs must be ordered and share-adjusted as in rules.stock_signals.
The caller separately checks history, exchange dates, liquidity, risk,
availability and execution. All volume multiples exclude today's bar.
"""
import numpy as np
from rules import roll, lag

LABELS = {
    "A01": ["主升突破失守", "前 10 日內有雙倍量突破 20 日高點的主升型 K 棒",
            "最近一次突破後至昨天都收在頸線或以上", "今收跌回該頸線下方", "收黑", "量比至少 0.7"],
    "A02": ["急漲爆量長上影", "收盤高於月線至少 6%", "盤中觸及前 5 日最高價或更高",
            "上影線至少為收盤價的 1.5%", "量比至少 1.5", "收在當日振幅下半部"],
    "A03": ["跳高開盤失敗", "昨收高於昨月線", "開盤高於昨收至少 1.5%",
            "收盤低於昨收", "量比至少 1.2", "收在振幅下方 40% 內"],
    "A04": ["箱頂假突破", "前 20 日高低差在區間低點的 20% 內", "盤中突破前 20 日最高價",
            "收盤退回前高下方至少 0.5%", "量比至少 1.1", "收黑"],
    "A05": ["漲後空方吞噬", "截至昨收 5 日漲幅至少 3%", "昨日收紅", "今開不低於昨收",
            "今收不高於昨開", "成交量不低於昨日"],
    "A06": ["跌深反彈碰月線", "月線低於季線", "前 10 日曾收在當時月線下方至少 6%",
            "今日最高價達月線的 99% 或更高", "收黑且收在月線下", "量比不高於 1.3"],
    "A07": ["空頭旗形下破", "10 日前至 5 日前收盤跌幅至少 5%", "昨收高於 5 日前收盤",
            "前 4 日高低差在區間低點的 10% 內", "跌破前 4 日最低價收盤", "量高於前 4 日均量"],
    "A08": ["大盤撐住個股破底", "臺灣 50 未下跌", "個股收跌至少 1.5%",
            "收盤跌破前 10 日收盤低點", "月線低於 5 日前", "量比至少 1"],
    "A09": ["高檔放量長黑", "截至昨收 20 日漲幅至少 10%", "昨收距前 20 日最高價不超過 5%",
            "黑 K 實體至少為今收的 4%", "量比至少 1.2", "收盤跌破 5 日線"],
    "A10": ["反彈高點下移", "收盤在季線下", "截至昨收 3 日漲幅至少 2%",
            "近 4 日最高價低於之前 10 日最高價", "收盤跌破昨低", "量比至少 0.7"],
    "A11": ["低檔支撐破位", "5 日線低於月線", "前 10 日低點比前 20 日低點高不到 2%",
            "今收跌破前 20 日低點", "量比至少 1.3", "今日跌幅不超過 5%"],
    "A12": ["短線過熱降溫", "截至昨收 5 日漲幅至少 12%", "昨收高於昨月線至少 8%",
            "昨日量比至少 1.5", "今收低於昨收", "今日量縮"],
    "A13": ["創高相對強度背離", "臺灣 50 收盤創前 10 日新高", "個股未突破前 10 日收盤高點",
            "個股 5 日漲跌幅落後臺灣 50 至少 3 個百分點", "個股由 5 日線或以上跌破 5 日線收盤", "量比至少 0.8"],
}


def setups(f, m):
    """Return name -> five Boolean vectors, in exactly the input's order."""
    def vec(k):
        return f[k].to_numpy(dtype=float)

    def prior(x, n, how):
        return lag(roll(x, n, how))

    c, v = vec("adjclose"), vec("volume")
    with np.errstate(divide="ignore", invalid="ignore"):
        scale = c / vec("close")
        vr = v / prior(v, 20, "mean")
    o, h, l = (vec(k) * scale for k in ("open", "high", "low"))
    p, op, vol = lag(c), lag(o), lag(v)
    ma5, ma20, ma60 = (roll(c, n) for n in (5, 20, 60))
    h20, l20 = prior(h, 20, "max"), prior(l, 20, "min")
    upper = h - np.maximum(c, o)
    black = o - c >= .04*c
    # A01 reproduces just the long system's breakout candle, not a prior
    # long fill or all five long lights. A later breakout resets the level.
    breakout = (c >= h20) & (vr >= 2) & ~black & (upper <= .03*c)
    neck = np.full(c.shape, np.nan)
    held = np.zeros(c.shape, dtype=bool)
    for days in range(10, 0, -1):
        source = lag(breakout, days) == 1
        neck[source] = lag(h20, days)[source]
        held[source] = prior(c, days, "min")[source] >= neck[source]

    # Compute benchmark changes on its own calendar, then align by date.
    bm = m["x"]
    ix = bm.reindex(f.date).to_numpy(float)
    yesterday = bm.shift().reindex(f.date).to_numpy(float)
    ix5 = bm.shift(5).reindex(f.date).to_numpy(float)
    ix_high = bm.shift().rolling(10).max().reindex(f.date).to_numpy(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        relative_lag = c / lag(c, 5) <= ix / ix5 - .03
    return {
        "A01": (np.isfinite(neck), held, c < neck, c < o, vr >= .7),
        "A02": (c >= 1.06*ma20, h >= prior(h, 5, "max"), upper >= .015*c,
                vr >= 1.5, c-l <= .5*(h-l)),
        "A03": (p > lag(ma20), o >= 1.015*p, c < p, vr >= 1.2, c-l <= .4*(h-l)),
        "A04": (h20 <= 1.2*l20, h > h20, c <= .995*h20, vr >= 1.1, c < o),
        "A05": (p >= 1.03*lag(p, 5), p > op, o >= p, c <= op, v >= vol),
        "A06": (ma20 < ma60, prior(c - .94*ma20, 10, "min") <= 0,
                h >= .99*ma20, (c < o) & (c < ma20), vr <= 1.3),
        "A07": (lag(c, 5) <= .95*lag(c, 10), p > lag(c, 5),
                prior(h, 4, "max") <= 1.1*prior(l, 4, "min"),
                c < prior(l, 4, "min"), v > prior(v, 4, "mean")),
        "A08": (ix >= yesterday, c <= .985*p, c < prior(c, 10, "min"),
                ma20 < lag(ma20, 5), vr >= 1),
        "A09": (p >= 1.1*lag(p, 20), p >= .95*h20, black, vr >= 1.2, c < ma5),
        "A10": (c < ma60, p >= 1.02*lag(p, 3), roll(h, 4, "max") < lag(roll(h, 10, "max"), 4),
                c < lag(l), vr >= .7),
        "A11": (ma5 < ma20, prior(l, 10, "min") < 1.02*l20, c < l20,
                vr >= 1.3, c >= .95*p),
        "A12": (p >= 1.12*lag(p, 5), p >= 1.08*lag(ma20), lag(vr) >= 1.5, c < p, v < vol),
        "A13": (ix > ix_high, c <= prior(c, 10, "max"), relative_lag,
                (c < ma5) & (p >= lag(ma5)), vr >= .8),
    }
