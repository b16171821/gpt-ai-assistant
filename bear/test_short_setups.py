"""Offline checks for the 13 stock pattern definitions."""
import unittest
import numpy as np
import pandas as pd
from short_setups import LABELS, setups
from rules import bench


def fixture(n=1600):
    rng = np.random.default_rng(473)
    dates = pd.bdate_range("2015-11-02", periods=n).strftime("%Y-%m-%d")
    c = 30*np.cumprod(1+rng.normal(0, .023, n))
    o = c*(1+rng.normal(0, .02, n))
    f = pd.DataFrame(dict(date=dates, open=o, high=1.01*np.maximum(o, c),
                          low=.99*np.minimum(o, c), close=c, adjclose=c,
                          volume=rng.integers(1_000_000, 10_000_000, n)))
    m = bench(pd.DataFrame(dict(date=dates, close=23_000*np.cumprod(1+rng.normal(0, .01, n)))))
    return f, m


class TestStockSetups(unittest.TestCase):
    def test_shape_and_prefix_causality(self):
        f, m = fixture()
        full = setups(f, m)
        self.assertEqual(full.keys(), LABELS.keys())
        self.assertEqual(len(full), 13)
        left = setups(f.iloc[:790], m.iloc[:790])
        for key, flags in full.items():
            self.assertEqual(len(LABELS[key]), 6)
            self.assertEqual(len(flags), 5)
            self.assertTrue(all(a.dtype == np.bool_ and a.shape == (len(f),) for a in flags))
            np.testing.assert_array_equal(np.array(flags)[:, :790], left[key])
        self.assertGreater(sum(np.logical_and.reduce(v).sum() for v in full.values()), 100)

    def test_same_as_live_short_history(self):
        f, m = fixture()
        full = setups(f, m)
        for cut in [140, 221, 347, 615, 790, 1131, 1323]:
            live = setups(f.iloc[cut-110:cut], m.iloc[cut-32:cut])
            for key in full:
                np.testing.assert_array_equal(np.array(full[key])[:,cut-1], np.array(live[key])[:,-1])

    def test_locked_neckline_and_repeated_failures(self):
        f, m = fixture(85)
        f.loc[:, ["open", "high", "low", "close", "adjclose", "volume"]] = [39.,40.,38.,39.,39.,1_000_000]
        f.loc[80, ["open", "high", "low", "close", "adjclose", "volume"]] = [40.,42.,40.,41.,41.,2_000_000]
        f.loc[81, "open"] = 40.
        f.loc[82, ["open", "high", "close", "adjclose"]] = [39.,41.,40.5,40.5]
        f.loc[83, "open"] = 40.
        self.assertEqual(np.flatnonzero(np.logical_and.reduce(setups(f,m)["A01"])).tolist(), [81])
        f.loc[80,"volume"] -= 1
        self.assertFalse(np.logical_and.reduce(setups(f,m)["A01"]).any())

    def test_missing_index_cannot_pass_relative_comparison(self):
        f, m = fixture(120)
        signals = setups(f, m.iloc[:-1])
        for key in ["A08","A13"]:
            self.assertFalse(signals[key][0][-1])

    def test_adjusted_prices_are_scale_invariant(self):
        f, m = fixture(400)
        base = setups(f,m)
        f["adjclose"] *= 2
        scaled = setups(f,m)
        for key in base:
            np.testing.assert_array_equal(scaled[key], base[key])


if __name__ == "__main__":
    unittest.main()
