"""Causal Taiwan short setups shared by the nightly scan and the history runner."""
import numpy as np
import short_setups, inverse_setups
from rules import lag, roll

LABELS={**short_setups.LABELS,**inverse_setups.LABELS}

def flags(f,m,etf=False):
    n=26 if etf else 65
    t=f.session.to_numpy(float)
    c=f.adjclose.to_numpy(float)
    value=f.raw_close.to_numpy(float)*f.raw_volume.to_numpy(float)
    ok=(t-lag(t,n-1)==n-1)&(f.high.to_numpy()>f.low.to_numpy())
    with np.errstate(invalid='ignore',divide='ignore'):
        jump=np.abs(c/lag(c)-1)>.11
    ok &= roll((jump|(f.splits.to_numpy()>0)).astype(float),n-1,'max')==0
    ok &= lag(roll(value,20))>=30e6
    if not etf:ok &= value>=50e6
    setup=(inverse_setups if etf else short_setups).setups(f,m)
    return ok,setup

def current(f,m,etf=False):
    valid,masks=flags(f,m,etf)
    if not valid[-1]:return {}
    return {key:sum(1<<i for i,x in enumerate(group) if x[-1]) for key,group in masks.items()}
