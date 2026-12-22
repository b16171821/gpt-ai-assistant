"""Synthetic tests of date alignment and causality for 00632R hypotheses."""
import unittest

import numpy as np
import pandas as pd

from inverse_setups import LABELS, setups
from rules import bench


def fixture(n=530):
    rng = np.random.default_rng(881)
    dates = pd.bdate_range('2017-01-01', periods=n).strftime('%Y-%m-%d')
    change = rng.normal(.0004, .011, n)
    x = 10000*np.cumprod(1 + change)
    c = 20*np.cumprod(1 - change + rng.normal(0, .001, n))
    o = c * (1 + rng.normal(0, .007, n))
    v = rng.integers(10_000_000, 50_000_000, n)
    f = pd.DataFrame(dict(date=dates, open=o, close=c, volume=v,
                          high=np.maximum(o,c)*1.004, low=np.minimum(o,c)*.996))
    return f, pd.DataFrame(dict(date=dates, close=x))


class TestInverseSetups(unittest.TestCase):
    def test_five_lights(self):
        f, q = fixture()
        signals = setups(f, bench(q))
        self.assertEqual(list(signals), list(LABELS))
        for key, lights in signals.items():
            with self.subTest(key=key):
                self.assertEqual(len(LABELS[key]), 6)
                self.assertEqual(len(lights), 5)
                self.assertTrue(all(a.dtype == bool and a.shape == (len(f),) for a in lights))
                self.assertFalse(np.asarray(lights)[:, :25].any())
                self.assertTrue(np.logical_and.reduce(lights).any())

    def test_no_lookahead_and_daily_parity(self):
        f, q = fixture()
        complete = setups(f, bench(q))
        for end in (32, 119, 312, len(f)):
            before = setups(f.iloc[:end], bench(q.iloc[:end]))
            daily = setups(f.iloc[end-32:end], bench(q.iloc[end-32:end]))
            for key, flags in complete.items():
                np.testing.assert_array_equal(before[key], np.asarray(flags)[:, :end])
                np.testing.assert_array_equal(np.asarray(daily[key])[:, -1], np.asarray(flags)[:, end-1])

    def test_stale_and_missing_data(self):
        f, q = fixture(80)
        for data, idx in [(f.drop(index=60), q), (f, q.drop(index=60)),
                          (f, q.iloc[:-1]), (f.assign(volume=np.nan), q)]:
            signals = setups(data, bench(idx))
            self.assertFalse(any(t[-1] for lights in signals.values() for t in lights))
        with self.assertRaises(ValueError):
            setups(f[::-1], bench(q))

    def test_false_break_uses_old_range(self):
        f, q = fixture(36)
        q.loc[28:32, 'close'] = 100
        q.loc[33:35, 'close'] = [102, 101, 100]
        tests = setups(f, bench(q))['B03']
        self.assertTrue(tests[0][-2])
        self.assertFalse(tests[1][-2])  # still above the 100 breakout
        self.assertTrue(tests[1][-1])

    def test_no_new_high_from_own_bar(self):
        f, q = fixture(36)
        f.loc[35, 'high'] = 2*f.high.max()
        self.assertTrue(setups(f, bench(q))['B09'][0][-1])


if __name__ == '__main__':
    unittest.main()
