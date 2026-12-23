"""Synthetic paths for bearish price geometry. No network or live data."""
import unittest
import numpy as np
import pandas as pd
from shape_stock import setups, NAMES, RULES
from rules import prices


def sample(knots, n=110):
    """Interpolate prices where day 0 is the trigger, always at index 100."""
    x = np.arange(n)
    nodes = sorted(knots.items())
    c = np.interp(x-100, *zip(*nodes))
    return pd.DataFrame(dict(session=x, open=c, high=c+.25, low=c-.25,
                             close=c, adjclose=c, raw_close=c,
                             raw_volume=4_000_000, splits=0.))


def at(f, key, day=100):
    return next((v for v in setups(f, None)[key] if v['i'] == day), None)


class ShapeStockTest(unittest.TestCase):
    def test_m_top_and_head_shoulders_use_actual_troughs(self):
        for key, knots, target in [
            ('M1', {-36:24, -24:29, -16:25, -6:29.25, -1:25.25, 0:24.50}, 20.25),
            ('M2', {-42:24, -31:29, -25:25, -19:31, -13:25,
                    -7:29.25, -1:25.25, 0:24.50}, 18.25),
        ]:
            f = sample(knots)
            row = at(f, key)
            self.assertAlmostEqual(row['level'], 24.75)
            self.assertAlmostEqual(row['target'], target)
            self.assertGreater(row['stop'], row['level'])
            self.assertIsNotNone(prices(24.5, row['stop'], target, row['hold']))
            self.assertEqual(row, at(f.iloc[:101], key))
            self.assertIsNone(at(sample({**knots, 0:25}), key))

    def test_retest_keeps_original_floor(self):
        f = sample({-25:25, -16:28, -13:25, -7:28, -2:25, -1:25, 0:24.50, 1:24.40})
        f.loc[101, ['open', 'high']] = [24.65, 24.80]
        row = at(f, 'M3')
        back = at(f, 'M4', 101)
        self.assertAlmostEqual(row['target'], 21.25)
        self.assertEqual(back['level'], row['level'])
        self.assertEqual(back['target'], row['target'])
        self.assertGreater(back['stop'], 24.80)
        f.loc[101, 'high'] = 24.70
        self.assertIsNone(at(f, 'M4', 101))

    def test_flag_projection(self):
        f = sample({-13:30, -5:25, -4:25.25, -1:25.40, 0:24.90})
        row = at(f, 'M5')
        self.assertAlmostEqual(row['level'], 25)
        self.assertAlmostEqual(row['target'], 19.75)
        self.assertGreater(row['stop'], 25.65)
        self.assertEqual(row['hold'], 8)

    def test_adjustment_and_market_quality(self):
        f = sample({-25:25, -16:28, -13:25, -7:28, -2:25, -1:25, 0:24.50})
        base = at(f, 'M3')
        scaled = f.assign(adjclose=2*f.adjclose)
        self.assertEqual(base, at(scaled, 'M3'))
        nominal = at(scaled.assign(raw_close=f.raw_close*3), 'M3')
        for field in ('level', 'stop', 'target'):
            self.assertAlmostEqual(nominal[field], 3*base[field])
        for bad in [f.drop(75), f.assign(raw_volume=1), f.iloc[45:]]:
            self.assertFalse(any(setups(bad, None).values()))
        f.loc[90, 'splits'] = 2
        self.assertIsNone(at(f, 'M3'))
        self.assertEqual(NAMES.keys(), RULES.keys())

    def test_all_prefixes_match_rolling_daily_inputs(self):
        rng = np.random.default_rng(141)
        c = 30*np.cumprod(1+rng.normal(0, .018, 450))
        f = sample(dict(enumerate(c, -100)), n=len(c))
        f['open'] = f.close + .05
        for key, rows in setups(f, None).items():
            self.assertEqual([r['i'] for r in rows], sorted({r['i'] for r in rows}))
            for row in rows[:3]:
                i = row['i']
                w = min(i+1, 110)
                q = at(f.iloc[i+1-w:i+1], key, w-1)
                self.assertIsNotNone(q)
                for field in ('level', 'target', 'stop'):
                    self.assertAlmostEqual(q[field], row[field])


if __name__ == '__main__':
    unittest.main()
