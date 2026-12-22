"""Independent, network-free breadth and replay checks."""
import unittest
from unittest.mock import patch
from collections import defaultdict, Counter
import json
import numpy as np
import regime
from test_simulator import frame, STANDARD


class BreadthStudy(unittest.TestCase):
    def test_thresholds_and_causality(self):
        total = np.full(10,1000)
        low = np.array([500]*5+[600]*5)
        weak = np.array([550,550,550,500,501]*2)
        up = np.ones(10,dtype=bool)
        data = regime.market_flags(total, low, weak, up)
        self.assertTrue(all(data[k][5] for k in data))
        self.assertFalse(data['R3'][3])
        for k, early in regime.market_flags(total[:7],low[:7],weak[:7],up[:7]).items():
            np.testing.assert_array_equal(early,data[k][:7])
        total[5]=0
        broken = regime.market_flags(total,low,weak,up)
        self.assertFalse(any(x[5] for x in broken.values()))
        self.assertFalse(broken['R4'][9])

    def test_discontinuity(self):
        f = frame(*([STANDARD]*80))
        self.assertEqual(regime.contributions(f)[0][0],64)
        f.loc[50:,'session'] += 1
        self.assertFalse(regime.contributions(f)[0].size)

    def test_regime_filter_precedes_overlapping_position(self):
        f = frame(*([STANDARD]*80))
        both = np.zeros(len(f),bool)
        both[65:67] = True
        only_later = both.copy()
        only_later[65] = False
        with patch.object(regime, 'load', return_value=f), \
             patch.object(regime.dec, 'M', None, create=True), \
             patch.object(regime, 'flags', return_value=(both.copy(),{'A07':(both,)*5})), \
             patch.object(regime,'ENV',{'R1':both,'R2':only_later},create=True):
            out = regime.run_one('1234.TW')
        self.assertEqual(out['A07-1R1'][0][0]['entry_date'],f.date[66])
        self.assertEqual(out['A07-1R2'][0][0]['entry_date'],f.date[67])
        self.assertEqual(out['A07-1R1'][1]['overlap'],1)
        self.assertEqual(out['A07-1R2'][1]['overlap'],0)

    def test_schema(self):
        d = regime.summarize(defaultdict(list),defaultdict(Counter))
        self.assertEqual(len(d),24)
        self.assertEqual(d['B08-2R1']['base_key'],'B08-2')
        self.assertTrue(all(not s['qualified'] for s in d.values()))
        json.dumps(regime.dec.tidy(d),allow_nan=False)


if __name__=='__main__':
    unittest.main()
