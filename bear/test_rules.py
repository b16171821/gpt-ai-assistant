"""Causality, sizing, eligibility and comparison gates."""
import unittest
import numpy as np
import pandas as pd
from rules import tick,prices,stock_signals,bench,etf_signals
from simulator import size
from decade import choose,assess,stressed,early

def feed():
    rng=np.random.default_rng(79)
    n=780
    d=pd.bdate_range('2019-01-01',periods=n).strftime('%Y-%m-%d')
    px=np.round(40*np.cumprod(1+rng.normal(.0001,.013,n)),2)
    o=px*(1+rng.normal(0,.012,n))
    hi=np.maximum(px,o)*1.004
    lo=np.minimum(px,o)*.994
    f=pd.DataFrame(dict(date=d,open=o,high=hi,low=lo,close=px,volume=rng.integers(2000000,12000000,n),
        adjclose=px,session=np.arange(n),splits=0.,dividends=0.))
    for k in ['open','high','low','close','volume']:f['raw_'+k]=f[k]
    q=pd.DataFrame(dict(date=d,close=17000*np.cumprod(1+rng.normal(0,.009,n))))
    return f,q

class Tests(unittest.TestCase):
    def test_ticks(self):
        self.assertEqual(tick(49.999,False,False),49.95)
        self.assertEqual(tick(49.999,True,False),49.99)
        self.assertEqual(tick(50.25),50.3)
        self.assertEqual(tick(501.01),502)
        self.assertEqual(tick(1001),1005)

    def test_prices_are_actionable(self):
        q=prices(11.27,11.27*.975,11.27*1.075,5,True)
        self.assertEqual([q[k] for k in ["lo","hi","stop","target"]],[11.16,11.3,10.98,12.12])
        for x in [q['lo'],q['hi']]:
            self.assertGreaterEqual(size(x,q['stop'],q['target'],True)['rr'],2)
        self.assertIsNone(prices(42.2,44.32,36,10))
        self.assertIsNone(prices(1200,1220,1050,10))

    def test_prefix_identical(self):
        f,q=feed()
        for func in [stock_signals,etf_signals]:
            left=func(f.iloc[:650],bench(q.iloc[:650]),120)[0]
            right=func(f,bench(q),120)[0]
            self.assertGreater(sum(map(len,left.values())),0)
            for k in left:
                self.assertEqual(left[k],[s for s in right[k] if s["i"]<650])
    def test_no_hindsight_selection(self):
        good=dict(n=100,days=60,wins=65,mean_ret=.3,mean_net=25,day_weighted=.1)
        bad=dict(good,wins=40)
        a={"S1":dict(train=good,validation=good,test=bad),
           "S2":dict(train=bad,validation=bad,test=good)}
        self.assertEqual(choose(a,a,False)["key"],'S1')
        a["S1"]["test"],a["S2"]["test"]=good,bad
        self.assertEqual(choose(a,a,False)["key"],'S1')
        a['S1']['validation']=dict(good,n=0,days=0)
        self.assertEqual(choose(a,a,False)["key"],'S2')
    def test_exit_sensitivity_is_separate(self):
        original=dict(i=1,lo=49.5,hi=50.5,stop=51.,target=45.,hold=10,min_rr=2.)
        fast=next(early([original],[45.,50.],False,False))
        self.assertEqual(fast,dict(original,hold=2))
        near=next(early([original],[45.,50.],False,True))
        self.assertEqual(near["target"],48.75)
        self.assertEqual(next(early([original],[12.,11.27],True,True))["target"],11.44)
        self.assertEqual([original["hold"],original["target"],original["min_rr"]],[10,45.,2.])

    def test_slippage_costs(self):
        t=dict(entry=20,lots=1,net=200,slippage=20,ret=1.)
        self.assertEqual(stressed([t])[0]["net"],160)
        self.assertEqual(t["net"],200)
if __name__=='__main__':unittest.main()
