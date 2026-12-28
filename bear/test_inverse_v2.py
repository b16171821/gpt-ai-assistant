"""Causal and fail-closed research tests; no synthetic performance claims."""
import unittest
import numpy as np
import pandas as pd
from rules import bench
from inverse_v2 import candidates,daily

def sample():
    n=70
    dates=pd.bdate_range("2025-01-01",periods=n).strftime("%Y-%m-%d")
    x=np.linspace(110,100,n)
    c=np.linspace(10,11,n)
    f=pd.DataFrame(dict(date=dates,session=np.arange(n),splits=0.,
        open=c-.02,high=c+.04,low=c-.06,close=c,raw_close=c,
        raw_volume=20e6))
    # tick-aligned close at the last index, strong enough to confirm
    return f,pd.DataFrame(dict(date=dates,close=x))

class TestInverseV2(unittest.TestCase):
    def test_causal_and_daily_parity(self):
        f,q=sample()
        all_rows=candidates(f,bench(q))
        self.assertTrue(all_rows["V2A-5"])
        sub=candidates(f.iloc[:55],bench(q.iloc[:55]))
        self.assertEqual(sub,{k:[p for p in rows if p["i"]<55] for k,rows in all_rows.items()})
        last=daily(f,bench(q))
        self.assertEqual(last,daily(f.iloc[-32:],bench(q.iloc[-32:])))
        for p in last:
            self.assertLess(p["stop"],p["lo"])
            self.assertLess(p["hi"],p["target"])
            self.assertLessEqual(1-p["stop"]/p["hi"],.04+1e-9)
            self.assertGreaterEqual(p["rr"],2)
    def test_reject_stale_and_chasing(self):
        f,q=sample()
        self.assertFalse(daily(f,bench(q.iloc[:-1])))
        self.assertFalse(daily(f.drop(index=65),bench(q)))
        self.assertFalse(daily(f,bench(q.drop(index=65))))
        for field,value in [("raw_volume",0.),("splits",1/7),("high",np.nan)]:
            bad=f.copy();bad.loc[65,field]=value
            self.assertFalse(daily(bad,bench(q)))
        bad=f.copy()
        bad.loc[69,["open","high","low","close","raw_close"]]=[11.5,11.6,11.4,11.55,11.55]
        self.assertFalse(daily(bad,bench(q)))
        q.loc[69,"close"]=101.
        self.assertFalse(daily(f,bench(q)))

if __name__=="__main__": unittest.main()
