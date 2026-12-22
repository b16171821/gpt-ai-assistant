"""Synthetic fixtures only. No network, site data, or broker is used."""
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

import pandas as pd

if __package__:
    from . import collect as c
else:
    import collect as c


NOW = datetime(2025, 8, 20, 16, tzinfo=c.TAIPEI)
DATES = pd.bdate_range(end=NOW.date(), periods=c.N_STOCK)
DAYS = list(DATES.strftime("%Y-%m-%d"))
DAY = DAYS[-1]


def snapshot():
    row = dict(code="9001", market="上市", close=100, open=99, low=98, high=101,
               volume=500000, turnover=50_000_000, avgTurnover20=30_000_000,
               ma20=100, ma60=100, dataFresh=True, priceVerified=True, date=DAY,
               strategyAsOfDate=DAY, officialDataDate=DAY)
    meta = dict(freshCount=3, totalAnalyzed=3, staleCount=0, totalMaster=3,
                freshnessStatus="COMPLETE", officialCoveragePct=100,
                strategySystem="apo-five-lights-1.0", officialDataDate=DAY, strategyAsOfDate=DAY)
    return {"meta": meta, "stocks": [row, dict(row, code="9002", market="上櫃"),
                                     dict(row, code="9003", avgTurnover20=29_999_999)]}


def frame():
    return pd.DataFrame({"Close": 100., "High": 101., "Low": 98., "Open": 99.,
                         "Volume": 490000, "Adj Close": 100., "Stock Splits": 0.}, index=DATES)


def fake_official(url, params):
    if url == c.tw.TWSE_INDEX_URL:
        return {"fields": ["日期", "開盤指數", "最高指數", "最低指數", "收盤指數"],
                "data": [[d, 900, 902, 898, 901] for d in DAYS
                         if d.replace("-", "")[:6] == params["date"][:6]]}
    assert url == c.tw.TWSE_DAILY_URL
    return {"stat": "OK", "date": params["date"], "tables": [
        {"title": "報酬指數", "fields": ["指數", "收盤指數"], "data": [["臺灣50指數", "3,000"]]},
        {"title": "價格指數", "fields": ["指數", "收盤指數"], "data": [["臺灣50指數", "1,234.50"]]},
        {"fields": ["證券代號", "成交股數", "開盤價", "最低價", "收盤價", "最高價"],
         "data": [["00632R", "2,000", "12.01", "11.99", "12.00", "12.02"]]}]}


class CollectionTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = snapshot()
        self.row = self.snapshot["stocks"][0]
        self.batch = pd.concat({"9001.TW": frame(), "9002.TWO": frame()}, axis=1)
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "quotes.json"

    def collect(self, requester=fake_official, now=NOW, download=None):
        with redirect_stdout(StringIO()):
            return c.collect(self.snapshot, self.path, now, download or Mock(return_value=self.batch),
                             requester=requester, sleep=lambda n: None)

    def test_snapshot_and_boundaries(self):
        out = self.collect()
        self.assertEqual(out, json.loads(self.path.read_text(encoding="utf-8")))
        self.assertEqual(set(out["bars"]), {"9001", "9002"})
        self.assertEqual([x["date"] for x in out["bars"]["9001"]], DAYS)
        self.assertEqual(out["bars"]["9001"][-1]["volume"], 500000)
        self.assertEqual([x["date"] for x in out["tw50"]], DAYS[-32:])
        self.assertEqual(out["tw50"][-1]["close"], 1234.5)
        self.assertEqual(out["etf"][-1]["high"], 12.02)
        self.assertEqual(out["etf"][-1]["volume"], 2000)

    def test_reuses_past_only_and_does_not_downgrade(self):
        self.collect()
        prior = self.path.read_bytes()
        cached = Mock(side_effect=fake_official)
        self.collect(cached)
        dates = [call.kwargs["params"]["date"] for call in cached.call_args_list
                 if call.args[0] == c.tw.TWSE_DAILY_URL]
        self.assertEqual(dates, [DAY.replace("-", "")])
        self.assertEqual(prior, self.path.read_bytes())
        with self.assertRaises(ValueError):
            self.collect(self.broken_etf)
        self.assertEqual(prior, self.path.read_bytes())

    @staticmethod
    def broken_etf(url, params):
        if url == c.tw.TWSE_DAILY_URL:
            raise OSError("unavailable")
        return fake_official(url, params)

    def test_pair_failure_separate_from_equities(self):
        result = self.collect(self.broken_etf)
        self.assertEqual((result["tw50"], result["etf"]), ([], []))
        self.assertEqual(len(result["bars"]), 2)

    def test_reject_bad_pair(self):
        pair = fake_official(c.tw.TWSE_DAILY_URL, {"date": DAY.replace("-", "")})
        for bad in [dict(pair, date="20000101"), dict(pair, stat="holiday"),
                    dict(pair, tables=pair["tables"][0:1] + pair["tables"][2:]),
                    dict(pair, tables=pair["tables"] * 2)]:
            with self.assertRaises(ValueError):
                c.parse_pair(bad, DAY)

    def test_stale_intraday_or_bad_source_leaves_prior_snapshot(self):
        self.path.write_text("{}", encoding="utf-8")
        for time in [NOW + timedelta(days=1), NOW - timedelta(days=1), NOW.replace(hour=14, minute=29)]:
            with self.assertRaises(ValueError):
                self.collect(now=time)
        self.row["priceVerified"] = False
        with self.assertRaises(ValueError):
            self.collect()
        self.assertEqual(self.path.read_bytes(), b"{}")

    def test_partial_batch_not_published(self):
        self.batch = self.batch.drop(columns="9001.TW", level=0)
        with self.assertRaisesRegex(ValueError, "75%"):
            self.collect()
        self.assertFalse(self.path.exists())

    def test_network_retry(self):
        loader = Mock(side_effect=[ConnectionError("unavailable"), self.batch])
        self.collect(download=loader)
        self.assertEqual(loader.call_count, 2)
        self.assertTrue(loader.call_args.kwargs["actions"])
        self.assertFalse(loader.call_args.kwargs["auto_adjust"])
        self.assertEqual(loader.call_args.kwargs["end"], "2025-08-21")

    def test_reject_gaps_and_splits(self):
        raw = frame()
        for invalid in [raw.iloc[-109:], raw.iloc[:-1], pd.concat([raw, raw.iloc[-1:]])]:
            with self.assertRaises(ValueError):
                c.history(self.row, invalid, DAYS)
        for field, value in [("Open", 97), ("Close", 99), ("Volume", 360000),
                             ("Stock Splits", 2), ("Adj Close", float("nan"))]:
            copy = raw.copy()
            copy.at[DATES[-1], field] = value
            with self.assertRaises(ValueError):
                c.history(self.row, copy, DAYS)
    def test_current_indicators_are_derived_from_verified_bars(self):
        bars = c.history(dict(self.row, ma20=105), frame(), DAYS)
        self.assertEqual(c.indicators(bars)["ma20"], 100)
        self.assertEqual(c.indicators(bars)["ma240"], 100)
        short = c.history(self.row, frame().iloc[1:], DAYS)
        self.assertIsNone(c.indicators(short)["ma240"])
        self.assertEqual(c.indicators(short)["ma60"], 100)
        self.assertEqual(self.collect()["indicators"]["9001"]["ma20"], 100)

    def test_adjusted_prices_anchor_and_no_lookahead(self):
        raw = frame()
        raw["Adj Close"] = 90.
        raw.at[DATES[0], "Adj Close"] = 85.5
        expected = c.history(self.row, raw, DAYS)
        self.assertEqual(expected[0]["close"], 95)
        self.assertEqual(expected[-1]["close"], 100)
        future = DATES[-1] + timedelta(days=1)
        raw.loc[future] = [200, 800, 1, 400, 70000, 5, 2]
        self.assertEqual(c.history(self.row, raw, DAYS), expected)


if __name__ == "__main__":
    unittest.main()
