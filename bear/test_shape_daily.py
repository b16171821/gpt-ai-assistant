"""Cross-check the nightly shape attachment, independent of readiness."""
import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from screen import build, publish
from test_screen import fixtures, DAY, DATES


SHORT = dict(key='M3', entry=40., lo=39.90, hi=40.10, stop=40.70,
             target=35., hold=10, rr=3., level=40.20)
LONG = dict(key='I1', entry=12., lo=11.99, hi=12.02, stop=11.90,
            target=12.65, hold=5, rr=3., level=11.98)


class ShapeDailyTests(unittest.TestCase):
    def test_actual_box_breaks_use_their_own_prices(self):
        q, report, risk = fixtures()
        for i, b in enumerate(q['bars']['9001'][-21:-1]):
            v = [40.45, 41.5, 42.5, 43.5, 44.5, 45.5, 44.5, 43, 42, 41][i % 10]
            b.update(open=v, close=v, high=v+.25, low=v-.25)
        for i, b in enumerate(q['etf'][-13:-1]):
            v = 11.85-.1*(i % 6)
            b.update(open=v, close=v, high=v+.05, low=v-.1)
        ext = build(q, report, risk)
        shapes = ext['shapes']
        self.assertEqual(set(ext['shapeCharts']), set(shapes))
        stock = next(p for p in shapes['9001'] if p['key'] == 'M3')
        inverse = next(p for p in shapes['00632R'] if p['key'] == 'I1')
        self.assertEqual((stock['level'], stock['target']), (40.2, 34.65))
        self.assertEqual((inverse['level'], inverse['target']), (11.9, 12.55))
        self.assertLess(stock['hi'], stock['level'])
        self.assertGreater(inverse['lo'], inverse['level'])
        self.assertGreaterEqual(min(stock['rr'], inverse['rr']), 2)

    @patch('screen.daily')
    def test_publish_only_research_levels(self, daily):
        q, report, risk = fixtures()

        def inspect(f, market, etf):
            self.assertEqual(f.date.iloc[-1], market.index[-1])
            self.assertEqual(f.date.iloc[-1], DAY)
            for k in ('open', 'high', 'low', 'close', 'volume'):
                self.assertTrue(f[k].equals(f['raw_' + k]))
            self.assertTrue(f.adjclose.equals(f.close))
            self.assertTrue(f.splits.eq(0).all())
            return [dict(LONG if etf else SHORT, ready=True, enabled=True, i=len(f)-1)]

        daily.side_effect = inspect
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'data').mkdir()
            (root/'bear').mkdir()
            qs, rp = root/'bear/quotes.json', root/'bear/report.json'
            (root/'data/disposition_risk.json').write_text(json.dumps(risk))
            qs.write_text(json.dumps(q))
            rp.write_text(json.dumps(report))
            publish(qs, rp)
            saved = json.loads(rp.read_text())
        ext = saved.pop('experiments')
        self.assertEqual(saved, report)
        self.assertEqual(ext['shapeVersion'], 1)
        self.assertEqual(ext['shapes'], {'9001':[SHORT], '00632R':[LONG]})
        self.assertEqual(ext['shapeCharts']['9001'][-1], [DAY, 40.1, 40.25, 39.75, 40.])
        self.assertEqual(ext['shapeCharts']['00632R'][-1], [DAY, 11.9, 12.1, 11.8, 12.])
        self.assertIn('A01', ext['patterns']['9001'])
        self.assertIn('B01', ext['patterns']['00632R'])

    @patch('screen.daily', return_value=[])
    def test_charts_cover_verified_pattern_names_without_a_new_signal(self, daily):
        q, report, risk = fixtures()
        q['bars']['9001'][-60].update(open=40.10567, high=40.23451, low=39.75119, close=40.12346)
        raw = deepcopy(q)
        ext = build(q, report, risk)
        self.assertEqual(q, raw)
        self.assertEqual(ext['shapes'], {})
        charts = ext['shapeCharts']
        self.assertEqual(set(charts), set(ext['patterns']))
        self.assertEqual([v[0] for v in charts['9001']], DATES[-60:])
        self.assertEqual(charts['9001'][0], [DATES[-60], 40.1057, 40.2345, 39.7512, 40.1235])
        self.assertEqual([v[0] for v in charts['00632R']], DATES[-len(q['etf']):])
        self.assertTrue(all(len(row) == 5 for series in charts.values() for row in series))
        self.assertEqual(set(build(q, report, None)['shapeCharts']), {'00632R'})
        q['etf'] = q['etf'][-26:]
        self.assertEqual(len(build(q, report, risk)['shapeCharts']['00632R']), 26)
        q['etf'] = q['etf'][-25:]
        self.assertNotIn('00632R', build(q, report, risk)['shapeCharts'])

    @patch('screen.daily', side_effect=lambda f, m, etf: [LONG if etf else SHORT])
    def test_no_future_or_mismatched_ohlc(self, daily):
        q, report, risk = fixtures()
        series = q['bars']['9001']
        series.append(dict(series[-1], date='2025-01-02'))
        q['etf'][-1]['close'] = 11.99
        ext = build(q, report, risk)
        self.assertFalse(ext['shapes'] or ext['shapeCharts'] or ext['patterns'])
        daily.assert_not_called()

    @patch('screen.daily', side_effect=lambda f, m, etf: [LONG if etf else SHORT])
    def test_reject_split_unverified_date_and_risk(self, daily):
        q, report, risk = fixtures()
        for where in (q['bars']['9001'], q['etf']):
            where[-8]['splits'] = 2
            where_code = '00632R' if where is q['etf'] else '9001'
            ext = build(q, report, risk)
            self.assertNotIn(where_code, ext['shapes'])
            self.assertNotIn(where_code, ext['shapeCharts'])
            del where[-8]['splits']
        self.assertEqual(build(q, report, None)['shapes'], {'00632R':[LONG]})
        bad = deepcopy(report)
        bad['etf']['history'] = False
        bad['rows'][0]['liquid'] = False
        self.assertEqual(build(q, bad, risk)['shapes'], {})
        q['etf'].pop(-3)
        self.assertNotIn('00632R', build(q, report, risk)['shapes'])
        q['tw50'].pop()
        self.assertNotIn('shapes', build(q, report, risk))

    @patch('screen.daily')
    def test_reject_wrong_direction_or_impossible_price(self, daily):
        daily.return_value = [dict(LONG, stop=13.), dict(SHORT, target=42.),
                              dict(LONG, target=12.655), dict(SHORT, entry=40.05),
                              dict(LONG, rr=float('nan')), dict(SHORT, key='I1'),
                              dict(SHORT, rr=1.99), dict(LONG, lo=11.97)]
        ext = build(*fixtures())
        self.assertEqual(ext['shapes'], {})
        json.dumps(ext, allow_nan=False)


if __name__ == '__main__':
    unittest.main()


class FrozenSignals(unittest.TestCase):
    def test_journal_freezes_first_image_and_does_not_store_watchlists(self):
        from screen import remember
        q, report, risk = fixtures()
        with patch('screen.daily',side_effect=lambda f,m,etf:[LONG if etf else SHORT]):
            report['experiments']=build(q,report,risk)
        report['account']='do not keep'
        with TemporaryDirectory() as folder:
            p=Path(folder)/'report.json'
            p.write_text(json.dumps(report))
            self.assertTrue(remember(p))
            item=p.parent/'shape-log'/(DAY+'.json')
            old=item.read_text()
            self.assertNotIn('account',old)
            self.assertEqual(len(json.loads(old)['signals']),2)
            report['experiments']['shapes']={}
            p.write_text(json.dumps(report))
            self.assertTrue(remember(p))
            self.assertEqual(old,item.read_text())
