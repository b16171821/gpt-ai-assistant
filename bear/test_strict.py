"""Synthetic OHLCV fixtures exercise the actual live JS grader, without HTTP."""
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

if __package__:
    from . import strict
else:
    import strict


def fixture(double_top=False):
    base = [[106, 110, 100, 105, 1e6]] * 250
    if double_top:
        prefix = []
        for i in range(59):
            if i < 20:
                bar = [92, 96, 90, 93, 1e6]
            elif i in (20, 50):
                bar = [109, 112, 108, 111, 1e6]
            elif i == 26:
                bar = [104, 105, 100, 103, 1e6]
            else:
                bar = [106, 109, 104, 107, 1e6]
            prefix.append(bar)
        base[-59:] = prefix
    base.extend([[101, 103, 96, 97, 2e6], [97, 100, 96, 99, 1e6], [99., 99.5, 97.5, 98., 8e5]])
    frame = pd.DataFrame(base, columns=['raw_open', 'raw_high', 'raw_low', 'raw_close', 'raw_volume'],
                         dtype=float)
    n = len(frame)
    return frame.assign(date=pd.bdate_range('2019-03-01', periods=n).strftime('%Y-%m-%d'),
                        adjclose=frame.raw_close / 2, adjma20=52.5, adjma60=57.5, adjma240=65.,
                        adx=25., plus=15., minus=35., session=np.arange(n), splits=0.)


def grade(f):
    return strict.stock(f, np.ones(len(f), dtype=bool))


class TestStrict(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        strict.close()

    def test_production_box_and_m_top_with_one_persistent_node(self):
        self.assertEqual(grade(fixture()),
                         [dict(i=252, lo=97.02, hi=98.98, stop=100.5, target=90, hold=10, min_rr=2)])
        worker = strict._PROCESS
        self.assertEqual(grade(fixture(True))[0]['target'], 88)
        self.assertIs(worker, strict._PROCESS)

    def test_adjustment_anchor_uses_current_raw_share(self):
        f = fixture()
        for key in ('raw_open', 'raw_high', 'raw_low', 'raw_close'):
            f.loc[:249, key] *= 1.05
        self.assertEqual(grade(f), grade(fixture()))

    def test_preceding_window_excludes_now_and_keeps_boundary(self):
        f = fixture()
        self.assertEqual(len(grade(f)), 1)
        f.loc[250, 'raw_volume'] -= 1
        self.assertEqual(grade(f), [])
        f = fixture()
        f.loc[252, 'raw_volume'] = 1.2 * 1050000
        self.assertEqual(len(grade(f)), 1)
        f.loc[252, 'raw_volume'] += 1
        self.assertEqual(grade(f), [])

    def test_no_future_data(self):
        f = fixture(True)
        extended = pd.concat([f, f.iloc[[-1]]], ignore_index=True)
        extended.loc[253, ['session', 'date', 'raw_high', 'raw_volume', 'adjclose', 'splits']] = [
            253, '2020-03-15', 10000, 999999999, 1., 4.]
        self.assertEqual(grade(f), grade(extended))

    def test_all_gates_and_integrity(self):
        for i, col, value in [(252, 'adx', 24.99), (252, 'minus', 15.), (252, 'adjma60', 70.),
                              (252, 'adjma240', np.nan), (251, 'adjclose', 50.),
                              (237, 'session', 236), (235, 'raw_low', np.nan), (205, 'splits', .5)]:
            with self.subTest(gate=col):
                f = fixture()
                f.loc[i, col] = value
                self.assertEqual(grade(f), [])

    def test_no_work_without_market_or_spike(self):
        f = fixture()
        with patch.object(strict, '_grade', side_effect=AssertionError('unnecessary JS call')):
            self.assertEqual(strict.stock(f, np.zeros(len(f), dtype=bool)), [])
            f.loc[250, 'raw_volume'] = 1e6
            self.assertEqual(grade(f), [])
        with self.assertRaises(ValueError):
            strict.stock(f, np.ones(len(f) - 1))


if __name__ == '__main__':
    unittest.main()
