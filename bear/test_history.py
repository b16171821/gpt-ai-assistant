"""Offline tests for the bounded historical market-data export."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

import numpy as np
import pandas as pd

if __package__:
    from . import history as h
else:
    import history as h


def history_frame(rows):
    """Fields: date, normalized OHLC price, volume, split, cash dividend."""
    values = [[p, p * 1.01, p * .99, p, v, p, split, cash] for _, p, v, split, cash in rows]
    return pd.DataFrame(values, columns=h.FIELDS, index=pd.to_datetime([x[0] for x in rows]))


def snapshot():
    return {'meta': {'officialDataDate': '2026-12-21'},
            'stocks': [{'code': '9001', 'market': '上市', 'name': '甲'},
                       {'code': '9002', 'market': '上櫃', 'name': '乙'},
                       {'code': '00000', 'market': '上櫃', 'name': 'skip'}]}


class TestHistory(unittest.TestCase):
    def test_universe_and_duplicates(self):
        src = snapshot()
        self.assertEqual(h.universe(src), {'0050.TW': '0050', '00632R.TW': '00632R',
                                          '^TWII': '^TWII', '9001.TW': '甲', '9002.TWO': '乙'})
        src['stocks'].append(src['stocks'][0])
        with self.assertRaises(ValueError):
            h.universe(src)

    def test_clipped_and_exclusive_end(self):
        raw = history_frame([('2015-09-30', 90., 200, 0., 0.),
                             ('2015-10-01', 91., 200, 0., 0.),
                             ('2016-12-23', 92., 200, 0., 1.5),
                             ('2026-12-22', 93., 200, 0., 0.),
                             ('2026-12-23', 94., 200, 4., 0.)])
        frame, status = h.prepare('9001.TW', raw)
        self.assertEqual(frame.index.to_list(), [h.START, h.FIRST, h.END])
        self.assertEqual(frame['raw_close'].to_list(), [91., 92., 93.])
        self.assertEqual(frame.dividends.sum(), 1.5)
        self.assertEqual(status['warmup'], 1)
        self.assertTrue(status['fullEnd'])
        self.assertFalse(status['splits'])
        self.assertEqual(status['gapsOver14d'], [h.FIRST, h.END])

    def test_multiple_splits_and_split_date_exclusion(self):
        raw = history_frame([('2018-03-01', 10., 3000, 0., 0.),
                             ('2018-03-02', 11., 3000, 4., 0.),
                             ('2018-03-05', 11., 3000, .5, 0.)])
        frame, _ = h.prepare('9001.TW', raw)
        self.assertEqual(frame.raw_close.to_list(), [20., 5.5, 11.])
        self.assertEqual(frame.raw_volume.to_list(), [1500, 6000, 3000])
        self.assertEqual(frame.splits.to_list(), [0., 4., .5])
        np.testing.assert_allclose(frame.raw_close * frame.raw_volume, frame.volume * frame.close)

    def test_reverse_split_on_suspension_and_reopen(self):
        raw = history_frame([('2024-12-03', 22.4, 555, 0., 0.),
                             ('2024-12-04', 22.4, 100, .14285714, 0.),
                             ('2024-12-11', 23., 850, 0., 0.)])
        frame, status = h.prepare('00632R.TW', raw)
        self.assertEqual(status['invalid'], 1)
        self.assertEqual(status['splitSource'], 'Yuanta')
        self.assertEqual(frame.raw_close.to_list(), [3.2, 23.])
        self.assertEqual(frame.raw_volume.to_list(), [3885, 850])
        self.assertEqual(frame.close.to_list(), [22.4, 23.])

    def test_forward_split_without_vendor_action(self):
        raw = history_frame([('2025-06-10', 47.1625, 4000, 0., 0.),
                             ('2025-06-18', 47., 4500, 0., 0.)])
        frame, status = h.prepare('0050.TW', raw)
        self.assertEqual(status['splitSource'], 'Yuanta')
        self.assertEqual(frame.raw_close.to_list(), [188.65, 47.])
        self.assertEqual(frame.raw_volume.to_list(), [1000, 4500])
        raw.iloc[0, :4] *= 4
        with self.assertRaisesRegex(ValueError, 'normalization'):
            h.prepare('0050.TW', raw)

    def test_drops_invalid_bars_and_reports_jump(self):
        raw = history_frame([('2026-12-16', 21., 1000, 0., 0.),
                             ('2026-12-17', 23., 1000, 0., 0.),
                             ('2026-12-18', 23., 1000, 0., 0.),
                             ('2026-12-21', 23., 0, 0., 0.),
                             ('2026-12-22', 30., 1000, 0., 0.)])
        raw.loc['2026-12-17', 'High'] = 10.
        raw.loc['2026-12-18', 'Adj Close'] = np.nan
        frame, status = h.prepare('9002.TWO', raw)
        self.assertEqual(status['invalid'], 3)
        self.assertEqual(status['jumps'], [h.END])
        self.assertEqual(status['priceJumps'], [h.END])
        self.assertEqual(frame.index.to_list(), ['2026-12-16', h.END])
        ix, _ = h.prepare('^TWII', raw)
        self.assertIn('2026-12-21', ix.index)
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            h.prepare('9001.TW', pd.concat([raw, raw]))

    def test_partial_retry_and_export(self):
        f = history_frame([('2026-12-21', 100., 123000, 0., 0.),
                           ('2026-12-22', 101., 140000, 0., 0.)])
        full = pd.concat({symbol: f for symbol in h.universe(snapshot())}, axis=1)
        partial = full.drop(columns='9002.TWO', level=0)
        partial.loc[partial.index[-1], ('9001.TW', 'Close')] = np.nan
        download = Mock(side_effect=[partial, full])
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            path = Path(tmp)
            report = h.run(path, snapshot(), download, retries=1, sleep=lambda _: None)
            self.assertEqual(download.call_count, 2)
            self.assertEqual(download.call_args.args[0], '9001.TW 9002.TWO')
            self.assertTrue(download.call_args.kwargs['actions'])
            self.assertFalse(download.call_args.kwargs['auto_adjust'])
            self.assertEqual(download.call_args.kwargs['end'], h.EXCLUSIVE)
            self.assertEqual(len(list(path.glob('*.csv.gz'))), 5)
            self.assertEqual(report['completeEnd'], 5)
            self.assertEqual(report['rows'], 10)
            self.assertEqual(report['failed'], {})
            self.assertEqual(report, json.loads((path / 'summary.json').read_text(encoding='utf8')))
            data = pd.read_csv(path / '^TWII.csv.gz')
            self.assertEqual(data.columns.to_list(), ['date'] + h.COLS +
                             ['raw_open', 'raw_high', 'raw_low', 'raw_close', 'raw_volume'])
            with self.assertRaisesRegex(ValueError, 'fresh'):
                h.run(path, snapshot(), download)

    def test_repo_output_forbidden(self):
        with self.assertRaisesRegex(ValueError, 'outside'):
            h.run(h.ROOT / 'bear', snapshot(), Mock())

    def test_total_failure_is_not_success(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            download = Mock(side_effect=[TimeoutError(), pd.DataFrame()])
            with self.assertRaisesRegex(RuntimeError, 'all data requests failed'):
                h.run(tmp, snapshot(), download, retries=1, sleep=lambda _: None)
            report = json.loads((Path(tmp) / 'summary.json').read_text(encoding='utf8'))
            self.assertEqual(report['written'], 0)
            self.assertEqual(len(report['failed']), 5)


if __name__ == '__main__':
    unittest.main()
