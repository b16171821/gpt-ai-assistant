"""Synthetic path tests. Never accesses a broker, a network, or saved market data."""
import json
import unittest

import numpy as np
import pandas as pd

if __package__:
    from .simulator import simulate, size, summarize
else:
    from simulator import simulate, size, summarize


STANDARD = (40., 40.5, 39.5, 40.)
LOCK = (42., 42., 42., 42.)
DUAL = (40., 41.5, 35., 40.)
SHORT = dict(i=0, lo=39.5, hi=40.5, stop=41., target=36., hold=10, min_rr=2.)
INVERSE = dict(i=0, lo=39.5, hi=40.5, stop=39., target=43., hold=5, min_rr=2.)


def frame(*rows):
    # The first two dates are Thursday and Friday.
    candles = [STANDARD] + list(rows)
    result = pd.DataFrame(candles, columns=['open', 'high', 'low', 'close'])
    result['volume'] = 1_000_000
    result['date'] = pd.bdate_range('2024-06-06', periods=len(result)).strftime('%Y-%m-%d')
    result['session'] = np.arange(len(result))
    result['adjclose'] = result['close']
    result['dividends'] = result['splits'] = 0.
    for field in ('open', 'high', 'low', 'close', 'volume'):
        result['raw_' + field] = result[field]
    return result


def short(data, signal=SHORT, **kwargs):
    return simulate(data, [signal], symbol='TEST', **kwargs)


class SimulatorTests(unittest.TestCase):
    def test_fixed_budget_net_costs_and_zero_lots(self):
        p = size(40, 41, 36)
        self.assertEqual(p['lots'], 1)
        self.assertAlmostEqual(p['loss'], 1000 + 81000 * .001925 + 120 + 40000 * .06 * 10 / 365)
        self.assertAlmostEqual(p['gain'], 4000 - 76000 * .001925 - 120 - 40000 * .06 * 10 / 365)
        self.assertAlmostEqual(p['rr'], p['gain'] / p['loss'])
        unaffordable = size(210, 211, 185)
        self.assertEqual(unaffordable['lots'], 0)
        self.assertEqual(unaffordable['loss'], 0)
        self.assertGreater(unaffordable['rr'], 2)
        for bad in [(40, 40, 36), (40, 38, 45), (np.nan, 42, 38)]:
            self.assertIsNone(size(*bad)['rr'])
        p = size(1, .95, 1.20, etf=True)
        self.assertLessEqual(p['loss'], 2500)
        self.assertLessEqual(p['amount'], 200000)

    def test_minimum_commissions_and_etf_sells_on_exit(self):
        p = size(10, 8, 14, etf=True)
        self.assertEqual(p['lots'], 1)
        self.assertAlmostEqual(p['loss'], 2000 + 40 + 8 + 9)
        self.assertAlmostEqual(p['gain'], 4000 - 40 - 14 - 12)
        t, = simulate(frame((40., 43., 39.8, 42.)), [INVERSE], etf=True, symbol='00632R')
        self.assertEqual(t['exit'], 43)
        self.assertEqual(t['borrow_cost'], 0)
        self.assertAlmostEqual(t['tax'], 43 * t['lots'])
        self.assertAlmostEqual(t['ret'], t['net'] * 100 / (40000 * t['lots']))

    def test_open_only_then_stop_first(self):
        t, = short(frame(DUAL))
        self.assertEqual((t['signal_date'], t['entry_date'], t['exit_date']),
                         ('2024-06-06', '2024-06-07', '2024-06-07'))
        self.assertEqual((t['exit'], t['reason']), (41, 'stop'))
        self.assertAlmostEqual(t['tax'], 120)
        self.assertAlmostEqual(t['borrow_cost'], 40000 * .06 / 365)
        t, = simulate(frame((40., 44., 38., 42.)), [INVERSE], symbol='ETF', etf=True)
        self.assertEqual((t['exit'], t['reason']), (39, 'stop'))

    def test_gap_penalty_and_capped_profit_both_directions(self):
        for etf, signal, gap, price, why in [
            (False, SHORT, (44., 45., 35., 40.), 44, 'gap_stop'),
            (False, SHORT, (34., 44., 33., 40.), 36, 'gap_target'),
            (True, INVERSE, (36., 45., 34., 40.), 36, 'gap_stop'),
            (True, INVERSE, (45., 46., 36., 40.), 43, 'gap_target'),
        ]:
            with self.subTest(etf=etf, why=why):
                t, = simulate(frame(STANDARD, gap), [signal], symbol='TEST', etf=etf)
                self.assertEqual((t['exit'], t['reason']), (price, why))
                self.assertEqual(t['calendar_days'], 3)
                if not etf:
                    self.assertAlmostEqual(t['borrow_cost'], 40000 * .06 * 3 / 365)
                if why == 'gap_stop':
                    self.assertGreater(-t['net'], 2500)

    def test_out_of_range_weak_rr_and_one_price_cancel_without_waiting(self):
        for x, reason in [((40.75, 41., 35., 40.), 'outside_range'),
                           ((39.5, 41., 35., 40.), 'risk_reward'),
                           ((40., 40., 40., 40.), 'unavailable_open')]:
            audit = {}
            self.assertEqual(short(frame(x, DUAL), audit=audit), [])
            self.assertEqual(audit, {reason: 1})
        self.assertEqual(short(frame(DUAL), dict(SHORT, i=1)), [])

    def test_session_gaps_and_bad_prices_do_not_create_artificial_exits(self):
        for key, day, marker, reason in [
            ('session', 1, 5, 'missing_open'),
            ('session', 2, 5, 'censored'),
            ('raw_high', 2, np.nan, 'censored'),
            ('raw_volume', 2, 0, 'censored'),
            ('dividends', 1, .5, 'corporate_action_open'),
            ('splits', 1, 2., 'corporate_action_open'),
        ]:
            data = frame(STANDARD, DUAL)
            data.loc[day, key] = marker
            audit = {}
            self.assertEqual(short(data, audit=audit), [])
            self.assertEqual(audit, {reason: 1})

    def test_locked_session_delays_exit_and_gaps_can_exceed_risk(self):
        audit = {}
        t, = short(frame(STANDARD, LOCK, (44., 46., 39., 45.)), audit=audit)
        self.assertEqual(t['exit'], 44.)
        self.assertEqual(t['sessions'], 3)
        self.assertEqual(audit, {'locked_session':1, 'closed':1})

    def test_time_exit_at_following_open_and_no_sample_end_fill(self):
        data = frame(STANDARD, STANDARD, (40.2, 43., 35., 36.5))
        sig = dict(SHORT, hold=2)
        t, = short(data, sig)
        self.assertEqual((t['sessions'], t['exit'], t['reason']), (3, 40.2, 'time'))
        audit = {}
        self.assertEqual(short(data.iloc[:3], sig, audit=audit), [])
        self.assertEqual(audit, {'unfinished': 1})

    def test_nonoverlap_across_same_symbol(self):
        data = frame(STANDARD, DUAL, STANDARD, DUAL)
        orders = [dict(SHORT, i=i) for i in [3, 1, 2, 0, 0]]
        audit = {}
        a, b = simulate(data, orders, symbol='TEST', audit=audit)
        self.assertEqual((audit['overlap'], audit['closed']), (3, 2))
        self.assertLess(a['exit_date'], b['signal_date'])

    def test_short_dividend_is_compensation_and_does_not_fake_a_hit(self):
        data = frame(STANDARD, (36., 36.2, 35.8, 36.), (36., 36.5, 35.5, 36.))
        data.loc[2, 'dividends'] = 4.
        t, = short(data, dict(SHORT, hold=2))
        self.assertEqual((t['reason'], t['exit']), ('time',36.))
        self.assertEqual(t['gross'], 4000)
        self.assertEqual(t['distributions'], -4000)
        self.assertLess(t['net'], 0)

    def test_reverse_split_and_distribution_are_in_original_share_units(self):
        # A 1-for-4 reverse split. Before it, YF expresses 40 as 160.
        data = frame(STANDARD, (158., 159., 157., 158.), (158., 159., 157., 158.))
        data.loc[:1, 'close'] *= 4.
        data.loc[2, 'splits'] = .25
        data.loc[2, 'dividends'] = 2.
        t, = simulate(data, [dict(INVERSE, hold=2)], symbol='ETF', etf=True)
        self.assertEqual(t['reason'], 'time')
        self.assertEqual(t['exit'], 158)
        self.assertEqual(t['split_factor'], .25)
        self.assertEqual(t['gross'] + t['distributions'], 0)
        self.assertAlmostEqual(t['tax'], 39.5*t['lots'])
        data.loc[2, 'splits'] = 0.
        self.assertEqual(simulate(data, [dict(INVERSE, hold=2)], symbol='ETF', etf=True), [])

    def test_summary_units_distinct_days_and_no_infinite_pf(self):
        totals = summarize([dict(entry_date='a', net=1000, ret=3.5),
                            dict(entry_date='a', net=-500, ret=-1.),
                            dict(entry_date='b', net=0, ret=0.)])
        self.assertEqual((totals['n'], totals['wins'], totals['days']), (3, 1, 2))
        self.assertAlmostEqual(totals['mean_ret'], 2.5 / 3)
        self.assertAlmostEqual(totals['mean_net'], 500 / 3)
        self.assertAlmostEqual(totals['win_rate'], 100 / 3)
        self.assertEqual(totals['pf'], 2.)
        self.assertIsNone(summarize([dict(entry_date='a', net=200, ret=1)])['pf'])
        self.assertIsNone(summarize([])['win_rate'])
        json.dumps([totals, summarize([])], allow_nan=False)


if __name__ == '__main__':
    unittest.main()
