"""Offline checks of same-close conditions, opening prices and ranking wire format."""
import json
from pathlib import Path
import subprocess
import unittest

import numpy as np
import pandas as pd

import decade as dec
import pivot
from rules import bench


def fixture(n=180):
    rng = np.random.default_rng(100)
    dates = pd.bdate_range('2019-01-01', periods=n).strftime('%Y-%m-%d')
    ret = rng.normal(0., .014, n)
    index = pd.DataFrame(dict(date=dates, close=9000*np.cumprod(1+ret)))
    close = np.round(20*np.cumprod(1-ret+rng.normal(0,.004,n)), 2)
    op = np.round(close*(1+rng.normal(0,.012,n)),2)
    f = pd.DataFrame(dict(date=dates, session=np.arange(n), close=close, open=op,
                          high=np.maximum(op,close)+.2, low=np.minimum(op,close)-.2,
                          adjclose=close, volume=rng.integers(8_000_000,40_000_000,n),
                          splits=0., dividends=0.))
    for field in ('open','close','high','low','volume'):
        f['raw_'+field] = f[field]
    return f,index


class PivotTests(unittest.TestCase):
    def test_close_is_causal(self):
        f,q = fixture()
        full = pivot.environments(f,bench(q))
        for end in (35,107,161):
            part = pivot.environments(f.iloc[:end], bench(q.iloc[:end]))
            for key in full:
                np.testing.assert_array_equal(full[key][:end], part[key])

    def test_open_bounds_and_path(self):
        f,_ = fixture()
        f.loc[35, 'raw_close'] = 20
        for price, accepted in [(19.8,[1,4]),(19.6,[1,2,4]),(20.2,[3,4]),(20,[4])]:
            f.loc[36, 'raw_open'] = price
            orders = [pivot.entries(f,[35],p) for p in pivot.POLICIES]
            self.assertEqual([i+1 for i,a in enumerate(orders) if a], accepted)
            f.loc[36,['raw_high','raw_low','raw_close']] = [22,17,20.6]
            self.assertEqual(orders, [pivot.entries(f,[35],p) for p in pivot.POLICIES])
            for seq in orders:
                if seq:
                    self.assertLess(seq[0]['stop'], price)
                    self.assertGreater(seq[0]['target'], price)

    def test_eligibility_and_rank_ui(self):
        f,q = fixture()
        d = pivot.evaluate(f,bench(q))
        self.assertEqual(len(d['results']),24)
        self.assertTrue(d['experimental'])
        for key,row in d['results'].items():
            self.assertRegex(key,r'^B1[3-8]-[1-4]P$')
            self.assertEqual(len(row['labels']),5)
            self.assertTrue(row['regime'])
            self.assertEqual(row['full']['n'], row['audit'].get('closed',0))
            self.assertEqual(row['reasons'],pivot.replay.assess(row))
        js = """const d=JSON.parse(require('fs').readFileSync(0,'utf8'));
        const ui=require('./rank-ui.js');
        process.stdout.write([1,2].map(n=>ui.render(d,'etf','full','win',false,n)).join(''));"""
        html = subprocess.run(['node','-e',js], cwd=Path(__file__).parent, check=True,
            input=json.dumps(dec.tidy(d),allow_nan=False),text=True,capture_output=True).stdout
        self.assertEqual(html.count('data-rank-id='),24)
        self.assertNotIn('data-rank-rule=',html)
        self.assertIn('https://tw.stock.yahoo.com/quote/00632R.TW',html)

    def test_split_and_gap_do_not_trigger(self):
        f,q = fixture()
        f.loc[83,'splits'] = 1/7
        f = f.drop(index=110).reset_index(drop=True)
        report = pivot.evaluate(f,bench(q))
        expected = len(f) - 26 - 25 - 25
        self.assertEqual(report['regimes']['B13']['days'], expected)


if __name__=='__main__':
    unittest.main()
