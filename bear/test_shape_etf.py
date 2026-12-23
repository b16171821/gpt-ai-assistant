"""Synthetic prices only. Verify geometry, units and close-only information."""
import unittest

import numpy as np
import pandas as pd

from rules import bench
from shape_etf import NAMES, RULES, setups


def box():
    dates = pd.bdate_range('2025-01-01', periods=32).strftime('%Y-%m-%d')
    f = pd.DataFrame(dict(date=dates, session=np.arange(32), open=20., high=20.4,
                          low=19.4, close=20., raw_close=20., raw_volume=5e6, splits=0.))
    f.loc[31, ['high','close','raw_close']] = [21.9, 20.8, 20.8]
    index = pd.DataFrame(dict(date=dates, close=100.))
    index.loc[31, 'close'] = 99.
    return f, index


class TestShapeEtf(unittest.TestCase):
    def test_prior_ceiling_and_index_direction(self):
        f, q = box()
        s, = setups(f, bench(q))['I1']
        self.assertEqual(s['i'], 31)
        self.assertAlmostEqual(s['level'], 20.4)
        self.assertAlmostEqual(s['target'], 21.4)
        self.assertAlmostEqual(s['stop'], 20.15)
        q.loc[31, 'close'] = 97.
        self.assertEqual(setups(f, bench(q))['I1'], [s])  # not a multiple of the index fall
        q.loc[31, 'close'] = 101.
        self.assertFalse(any(setups(f, bench(q)).values()))

    def test_retest_keeps_original_ceiling(self):
        f, q = box()
        f.loc[30, ['high','close','raw_close']] = [21., 20.6, 20.6]
        f.loc[31, ['open','low']] = [20.5, 20.3]
        s, = setups(f, bench(q))['I2']
        self.assertEqual(s['level'], 20.4)
        self.assertLess(s['stop'], 20.3)
        self.assertAlmostEqual(s['target'], 21.4)
        f.loc[31, ['open','low']] = [20.8, 20.78]
        self.assertFalse(setups(f, bench(q))['I2'])

    def test_pre_consolidation_prices_and_bad_inputs(self):
        f, q = box()
        orig, = setups(f, bench(q))['I1']
        reduced = f.assign(raw_close=f.close/7, raw_volume=f.raw_volume*7)
        prev, = setups(reduced, bench(q))['I1']
        for item in ['target','level','stop']:
            self.assertAlmostEqual(prev[item]*7, orig[item])
        for col, value in [('splits', 1/7), ('session', 25), ('raw_close', 3.),
                           ('high', np.nan), ('raw_volume', 0.)]:
            bad = f.copy()
            bad.loc[19, col] = value
            self.assertFalse(any(setups(bad, bench(q)).values()))
        self.assertFalse(any(setups(f, bench(q.drop(22))).values()))
        self.assertFalse(any(setups(f.drop(20), bench(q)).values()))
        self.assertFalse(any(setups(f.assign(raw_volume=500), bench(q)).values()))
        with self.assertRaises(ValueError):
            setups(f[::-1], bench(q))

    def test_causal_and_daily_equivalence(self):
        rng = np.random.default_rng(881)
        n = 1000
        dates = pd.bdate_range('2017-01-01', periods=n).strftime('%Y-%m-%d')
        change = rng.normal(.0004, .011, n)
        idx = pd.DataFrame(dict(date=dates, close=10000*np.cumprod(1+change)))
        c = 20*np.cumprod(1-change+rng.normal(0,.001,n))
        o = c*(1+rng.normal(0,.007,n))
        f = pd.DataFrame(dict(date=dates, session=np.arange(n), splits=0., open=o, close=c,
                              raw_close=c, raw_volume=12e6, high=np.maximum(o,c)*1.004,
                              low=np.minimum(o,c)*.996))
        all_rows = setups(f, bench(idx))
        self.assertEqual(set(all_rows), set(NAMES))
        self.assertEqual(set(NAMES), set(RULES))
        for key, rows in all_rows.items():
            with self.subTest(key=key):
                self.assertTrue(rows)
                self.assertEqual([r['i'] for r in rows], sorted(set(r['i'] for r in rows)))
                for r in rows:
                    self.assertTrue(0 < r['stop'] < r['level'] < c[r['i']] < r['target'])
                end = rows[-1]['i']+1
                window = slice(end-32, end)
                self.assertEqual(setups(f.iloc[window], bench(idx.iloc[window]))[key][-1],
                                 dict(rows[-1], i=31))
        sub = setups(f.iloc[:470], bench(idx.iloc[:470]))
        self.assertEqual(sub, {k:[r for r in v if r['i'] < 470] for k,v in all_rows.items()})


if __name__ == '__main__':
    unittest.main()
