"""One price-action rulebook for both historical signals and the daily list.

All array windows end on the signal date. A bearish break to the downside
does not imply a fill: only a next open inside the computed band can fill.
"""
import math
import numpy as np
from rules import lag, roll, tick
from simulator import _settle, LOT

NAMES = {'D1':'前高假突破','D2':'平台跌破','D3':'反彈遇壓','D4':'下降趨勢續跌'}
MIN_NET = 3.0


def detect(bars):
    if len(bars)<60:
        return []
    o,h,l,c = np.asarray(bars,dtype=float).T
    previous = lag(c)
    atr = lag(roll(np.maximum(h,previous)-np.minimum(l,previous),14))
    ma5,ma20 = roll(c,5),roll(c,20)
    prior_high = lag(roll(h,20,'max'),2)
    prior_low = lag(roll(l,20,'min'),2)
    h2 = roll(h,2,'max')
    falling = (c<previous) & (c<o) & (c <= l+.50*(h-l))
    valid = (np.arange(len(c))>=59) & (atr>0) & (h>l) & (c>0)
    setups = []

    def add(key, eligible, level, invalid, objective):
        mask = (valid & eligible & (level > c) & (objective > 0) & (objective<c)
                & (invalid>c) & np.isfinite(level+objective+invalid))
        for i in np.flatnonzero(mask):
            setups.append(dict(key=key, i=int(i), level=float(level[i]),
                          stop=float(invalid[i]), target=float(objective[i]), hold=7))

    # A test above the previous peak failed. Aim for the low of that range.
    add('D1', falling & (h2>prior_high) & (c<prior_high) & (c<ma5),
        prior_high,h2+.2*atr,prior_low)
    # A new closing break of the floor. Project the previous box height.
    floor = lag(roll(l,10,'min'))
    lid = lag(roll(h,10,'max'))
    add('D2', (c<floor) & (c<ma20) & (c<o) & (lid-floor<=6*atr),
        floor, floor+.50*atr, floor-(lid-floor))
    # A lower rebound high in a declining trend. Re-test the recent swing low.
    top = roll(h,3,'max')
    trough = lag(roll(l,12,'min'),3)
    peak = lag(roll(h,20,'max'),3)
    declining = (ma20<lag(ma20,3)) & (c<ma20)
    add('D3', declining & falling & (top<peak) & (top>trough+2*atr)
        & (top>=lag(ma5)),top,top+.15*atr,trough)
    # Progressively lower highs and lows. Measure the preceding down-leg
    # from the rebound high, with the last two sessions as invalidation.
    peak_before = lag(roll(h,10,'max'),10)
    bottom_before = lag(roll(l,10,'min'),10)
    recent_floor = lag(roll(l,8,'min'),2)
    add('D4', declining & (ma5<ma20) & (c<ma5) & (c<previous) &
        (lid<peak_before) & (recent_floor<bottom_before) & (c<=l+.55*(h-l)),
        h2,h2+.15*atr,h2-(peak_before-recent_floor))
    return setups


def net(entry,exit_price):
    return _settle(entry,exit_price,LOT,False,.0005,10)['net']*100/(entry*LOT)


def plan(s,raw_close,unit):
    c = float(raw_close)
    key = s['key']
    if key not in NAMES or not all(math.isfinite(v) and v>0 for v in
            (c,unit,s['level'],s['stop'],s['target'])):
        return None
    resistance = s['level']*unit
    # Cover at a price no lower than the measured objective (conservative).
    target = tick(s['target']*unit,False,True)
    stop = tick(s['stop']*unit,False,True)
    if not target < c < resistance <= stop:
        return None
    # No chasing a gap down. Stay under resistance and inside a 4% stop.
    lo = tick(max(c*.9925,stop/1.04),False,True)
    hi = tick(min(c*1.025,resistance-.0001,stop/1.0075),False,False)
    if hi<=lo:
        return None

    def valid(x):
        gain = net(x,target)
        risk = -net(x,stop)
        return gain >= MIN_NET and gain >= risk > 0
    if not valid(hi):
        return None
    while lo<hi and not valid(lo):
        lo=tick(lo+.0001,False,True)
    if lo>=hi:
        return None
    entry = max(lo,min(hi,tick(c,False,True)))
    return dict(key=key,i=int(s['i']),level=round(resistance,5),stop=stop,target=target,
        lo=lo,hi=hi,entry=entry,hold=s['hold'],min_rr=1.0,
        rr=net(entry,target)/-net(entry,stop),
        gain=net(lo,target),gainTop=net(hi,target),
        risk=net(lo,stop),riskTop=net(hi,stop))

