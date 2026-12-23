import unittest
from unittest.mock import patch
import pandas as pd
from simulator import size
from shape_study import make_plan, daily, summarize


class TestMeasured(unittest.TestCase):
    def test_entry_never_reclaims_line_and_net_risk_is_checked(self):
        for etf,c,stop,target,level in [
                (False,40,40.85,34,40.15),(True,12,11.8,13.5,11.94)]:
            s = dict(i=1, level=level, stop=stop, target=target, hold=5)
            p = make_plan(s,c,etf,2)
            self.assertIsNotNone(p)
            self.assertTrue(p['lo'] <= c <= p['hi'])
            self.assertTrue(p['lo'] > level if etf else p['hi'] < level)
            for entry in (p['lo'], c, p['hi']):
                result = size(entry, p['stop'], p['target'], etf)
                self.assertGreater(result['lots'], 0)
                self.assertGreaterEqual(result['rr'],2)
            for v in (dict(level=c), dict(stop=c),dict(target=c),dict(stop=float('nan'))):
                self.assertIsNone(make_plan({**s,**v},c,etf,2))

    def test_latest_only_and_never_use_relaxed_price_filter(self):
        s = dict(i=1, level=40.15, stop=40.85, target=34, hold=5)
        weak = dict(s, target=39)
        f = pd.DataFrame({'raw_close':[40,40]})
        with patch('shape_study.shape_stock.setups',
                   return_value={'M1':[dict(s,i=0)],'M2':[weak],'M3':[s]}):
            scan = daily(f,None)
        self.assertEqual([p['key'] for p in scan],['M3'])
        self.assertEqual(scan[0]['entry'], 40)
        self.assertGreaterEqual(scan[0]['rr'],2)
        self.assertNotIn('i',scan[0])
        self.assertIsNotNone(make_plan(weak,40,False,0))
        self.assertIsNone(make_plan(weak,40,False,2))

    def test_no_trades(self):
        summary = summarize('I1', 2, [], {})
        self.assertIsNone(summary['full']['win_rate'])
        self.assertFalse(summary['qualified'])
        self.assertIsNone(summary['example'])

