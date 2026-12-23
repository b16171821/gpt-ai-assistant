import unittest

import numpy as np
import pandas as pd

from short_history import backtest, individual, inputs, recent


def frame():
    # A 2:1 normalized price basis. Each stock still trades at its own nominal quote.
    dates = pd.bdate_range('2024-09-24',periods=80).strftime('%Y-%m-%d')
    f = pd.DataFrame(dict(date=dates,session=np.arange(len(dates)),open=20.,high=20.2,low=19.8,
                          close=20.,adjclose=10.,raw_volume=2_000_000,splits=0.,dividends=0.))
    for k in ('open','high','low','close'):
        f['raw_'+k] = 2*f[k]
    return f


def plan(s, close, unit):
    assert close == 40 and unit == 4
    return dict(i=s['i'],key=s['key'],stop=41.,target=36.,hold=4,min_rr=1.,lo=39.5,hi=40.5)


class PerStockTests(unittest.TestCase):
    def test_units_and_trailing_eligibility(self):
        f=frame()
        x, keep, unit=inputs(f)
        self.assertTrue(keep[59:].all())
        self.assertFalse(keep[:59].any())
        self.assertEqual(unit[60],4.)
        np.testing.assert_allclose(x[60],[10.,10.1,9.9,10.])
        for name,value in [('splits',2.),('adjclose',np.nan),('raw_low',42.),('session',8),
                           ('raw_volume',0)]:
            invalid=f.copy()
            invalid.loc[12,name]=value
            self.assertFalse(inputs(invalid)[1][59],name)
        f.loc[39:58,'raw_volume']=500_000
        self.assertFalse(inputs(f)[1][59])
        f=frame()
        f.loc[59,'raw_volume']=1_000_000
        self.assertFalse(inputs(f)[1][59])
        self.assertTrue(inputs(f)[1][60])
        f.loc[60,'session']+=1
        self.assertFalse(inputs(f)[1][60])

    def test_one_book_per_symbol_ties_overlap_costs_and_no_future_close(self):
        f=frame()
        f.loc[62,'raw_low']=35.
        f.loc[67,'raw_high']=42.
        def signals(bars):
            return [dict(i=i,key=k) for i,k in [(59,'D1'),(59,'D2'),(60,'D2'),(66,'D2'),(78,'D1')]]
        rows, a = backtest(f, '1234.TW', signals, plan)
        self.assertEqual([t['key'] for t in rows],['D1','D2'])
        self.assertEqual([t['lots'] for t in rows],[1,1])
        self.assertEqual([a['duplicate_date'],a['overlap'],a['unfinished']],[1,1,1])
        self.assertLess(rows[0]['ret'],10.)
        self.assertLess(rows[1]['ret'],-2.5)
        s=individual('1234.TW',rows)
        self.assertEqual((s['n'],s['days'],s['wins'],s['win_rate']),(2,2,1,50.))
        self.assertEqual(s['byRule']['D1']['win_rate'],100.)
        self.assertEqual(s['byRule']['D2']['win_rate'],0.)
        self.assertLess(s['stress'],s['mean_ret'])
        self.assertEqual(s['test']['n'],1)
        with self.assertRaises(ValueError):
            individual('4567.TWO',rows)

    def test_high_price_uses_one_lot_and_ignores_hypothetical_account_cap(self):
        f=frame()
        for k in ('open','high','low','close','adjclose','raw_open','raw_high','raw_low','raw_close'):
            f[k] *= 25
        f.loc[60,'raw_low']=899.
        f.loc[60,'low']=449.5
        def build(s, c, unit):
            self.assertEqual(c,1000.)
            return dict(**s,stop=1030.,target=900.,hold=4,min_rr=1.,lo=995.,hi=1005.)
        rows, _ = backtest(f,'4567.TWO',lambda x:[dict(i=59,key='D1')],build)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['lots'],1)
        self.assertEqual(rows[0]['entry'],1000.)
        self.assertGreater(rows[0]['risk'],2500.)

    def test_no_completed_trades_or_mixed_periods(self):
        stats=individual('4567.TWO',[])
        self.assertIsNone(stats['win_rate'])
        self.assertIsNone(stats['mean_ret'])
        self.assertEqual(stats['n'],0)
        self.assertEqual(stats['byRule'],{})
        self.assertEqual(recent([dict(signal_date='2024-12-20',exit_date='2024-12-25')]),[])
        f=frame()
        f.loc[60,'date']=f.date[59]
        with self.assertRaises(ValueError):
            backtest(f,'1234.TW',lambda _:[],plan)


if __name__ == '__main__':
    unittest.main()
