"""Offline fixtures for the experimental report extension."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import pandas as pd

from screen import build, publish, _number


ROOT = Path(__file__).resolve().parent
DATES = pd.bdate_range('2024-01-01', periods=240).strftime('%Y-%m-%d').tolist()
DAY = DATES[-1]


def fixtures():
    stock = [dict(date=d, open=40.1, high=40.25, low=39.75, close=40., volume=4_000_000)
             for d in DATES]
    etf = [dict(date=d, open=11.9, high=12.1, low=11.8, close=12., volume=8_000_000)
           for d in DATES[-32:]]
    tw50 = [dict(date=d, close=30000-i*20.) for i, d in enumerate(DATES[-32:])]
    q = dict(date=DAY, bars={'9001':stock}, tw50=tw50, etf=etf)
    row = dict(code='9001', history=True, liquid=True, close=40., ready=False, score=1)
    report = dict(date=DAY, market=dict(ready=True, close=tw50[-1]['close']),
                  etf=dict(history=True, code='00632R', close=12.), rows=[row])
    risk = dict(meta=dict(strategyDataDate=DAY, evaluatedDate=DAY,
                          sourceHealth=dict(TWSE=True, TPEX=True)), normalCodes=['9001'])
    return q, report, risk


class ScreenTests(unittest.TestCase):
    def test_known_families_only_no_changes_to_original(self):
        q, report, risk = fixtures()
        old = deepcopy(report)
        result = build(q, report, risk)
        self.assertEqual(report, old)
        self.assertEqual(result['asOf'], DAY)
        self.assertEqual(set(result['stocks']['9001']), {'S1','S2','S3','S4','S5'})
        self.assertEqual(set(result['etf']), {'E1','E2','E3','E4','E5'})
        for v in [*result['stocks']['9001'].values(), *result['etf'].values()]:
            self.assertEqual(len(v['flags']), 5)
            self.assertTrue(all(isinstance(f,bool) for f in v['flags']))
            if v['plan']:
                self.assertGreaterEqual(v['plan']['rr'], 2)
                self.assertNotIn('enabled', v['plan'])
        self.assertIsNone(result['stocks']['9001']['S1']['adx'])
        self.assertIsNone(result['stocks']['9001']['S1']['watch'])
        self.assertIsNone(_number(np.nan))
        self.assertIsNone(_number(pd.NA))
        self.assertIsNone(_number(np.inf))
        json.dumps(result, allow_nan=False)

    def test_risk_gates_are_independent_of_market_and_inverse_etf(self):
        for label in ['absent', 'old', 'warning', 'incomplete', 'unverified', 'illiquid']:
            q, report, risk = fixtures()
            if label == 'absent':
                risk = None
            elif label == 'old':
                risk['meta']['evaluatedDate'] = DATES[-2]
            elif label == 'warning':
                risk['normalCodes'] = []
            elif label == 'incomplete':
                risk['meta']['sourceHealth']['TWSE'] = False
            elif label == 'unverified':
                report['rows'][0]['history'] = False
            else:
                report['rows'][0]['liquid'] = False
            x = build(q,report,risk)
            self.assertEqual(x['stocks'], {}, label)
            self.assertEqual(len(x['etf']), 5)

    def test_bad_or_missing_data_are_not_signals(self):
        for field, value in [('close', np.nan), ('volume', 0), ('volume', None), ('high', 39.),
                             ('date', DATES[-2]), ('splits', 1.5), ('low', 42.)]:
            q, report, risk = fixtures()
            q['bars']['9001'][-1][field] = value
            self.assertEqual(build(q, report, risk)['stocks'], {})
        q, report, risk = fixtures()
        q['bars']['9001'].pop(-4)
        self.assertEqual(build(q, report, risk)['stocks'], {})
        q, report, risk = fixtures()
        q['bars']['9001'][-1].update(open=40.,low=40.,high=40.)
        q['etf'][-1].update(open=12.,low=12.,high=12.)
        result = build(q,report,risk)
        self.assertFalse(result['stocks'] or result['etf'])

    def test_require_matching_market_and_etf_sessions(self):
        q, report, risk = fixtures()
        q['etf'].pop(-5)
        result = build(q,report,risk)
        self.assertTrue(result['stocks'])
        self.assertFalse(result['etf'])
        q['tw50'] = []
        result = build(q,report,risk)
        self.assertFalse(result['stocks'] or result['etf'])
        q['date'] = DATES[-2]
        with self.assertRaises(ValueError):
            build(q,report,risk)

    def test_cli_reads_actual_node_model_and_keeps_original_rows(self):
        q, _, risk = fixtures()
        row = dict(**q['bars']['9001'][-1], officialDataDate=DAY, strategyAsOfDate=DAY,
                   dataFresh=True, priceVerified=True, code='9001', name='測試', market='上市',
                   ma20=40., ma60=40., ma240=40., turnover=160_000_000, avgTurnover20=160_000_000)
        src = dict(meta=dict(officialDataDate=DAY, strategyAsOfDate=DAY, freshnessStatus='COMPLETE',
                             strategySystem='apo-five-lights-1.0',totalAnalyzed=1), stocks=[row])
        js = "const data=JSON.parse(require('fs').readFileSync(0));" \
             "console.log(JSON.stringify(require('./model.js').build(...data)));"
        node = subprocess.run(['node','-e',js], cwd=ROOT, text=True, capture_output=True, check=True,
                              input=json.dumps([src,q,risk]))
        original = json.loads(node.stdout)
        with TemporaryDirectory() as tmp:
            home = Path(tmp) / 'bear'
            data = Path(tmp) / 'data'
            home.mkdir()
            data.mkdir()
            (data/'disposition_risk.json').write_text(json.dumps(risk), encoding='utf-8')
            quotes, report = home/'quotes.json', home/'report.json'
            quotes.write_text(json.dumps(q), encoding='utf-8')
            report.write_text(node.stdout, encoding='utf-8')
            subprocess.run([sys.executable, '-B', ROOT/'screen.py', quotes, report], check=True, capture_output=True)
            out = json.loads(report.read_text(encoding='utf-8'))
            experiments = out.pop('experiments')
            self.assertEqual(out, original)
            self.assertEqual(len(experiments['stocks']['9001']), 5)
            self.assertEqual(len(experiments['etf']), 5)
            self.assertIn('A01', experiments['patterns']['9001'])
            self.assertIn('B01', experiments['patterns']['00632R'])
            self.assertTrue(all(0 <= mask <= 31 for series in experiments['patterns'].values() for mask in series.values()))
            before = report.read_bytes()
            quotes.write_text(json.dumps(dict(q, date=DATES[-2])), encoding='utf-8')
            with self.assertRaises(ValueError):
                publish(quotes, report)
            self.assertEqual(report.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
