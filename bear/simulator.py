"""Single-symbol OHLC research scenarios. No broker, order or portfolio state.

Signals refer to today's close. The first possible simulated entry is the
next exchange session's open. Each signal uses the same independent budget.
Availability of stock loans, recalls and price restrictions are not inferred.
"""
from datetime import date
import math

import numpy as np

CAPITAL = 1_000_000
POSITION_CAP = CAPITAL * 0.20
RISK_CAP = CAPITAL * 0.0025
LOT = 1000
FEE = 0.001425
MIN_FEE = 20.0
BORROW = 0.06


def _settle(entry, exit_price, shares, etf, slip, days, income=0.0):
    """Amounts in TWD. The exit price is per original share, net of splits."""
    a, b = entry * shares, exit_price * shares
    fees = max(MIN_FEE, a * FEE) + max(MIN_FEE, b * FEE)
    tax = b * 0.001 if etf else a * 0.003
    impact = (a + b) * slip
    financing = 0.0 if etf else a * BORROW * days / 365
    gross = (b - a) if etf else (a - b)
    net = gross + income - fees - tax - impact - financing
    return dict(gross=gross, fees=fees, tax=tax, slippage=impact,
                borrow_cost=financing, distributions=income, net=net)


def size(entry, stop, target, etf=False, days=10, slip=0.0005):
    """Maximum lots satisfying both caps, with minimum fees on each leg.

    If no lot fits, report a theoretical single-lot ratio but zero exposure.
    Invalid price geometry yields no ratio. Same assumptions as engine.js.
    """
    empty = dict(lots=0, rr=None, loss=0.0, gain=0.0, amount=0.0)
    entry, stop, target = float(entry), float(stop), float(target)
    if not all(math.isfinite(x) and x > 0 for x in (entry, stop, target)):
        return empty
    if not (stop < entry < target if etf else target < entry < stop):
        return empty
    if not math.isfinite(slip) or slip < 0 or not math.isfinite(days) or days < 1:
        return empty
    # Exact maximum under the proportional part of fees is an upper bound.
    # The two minimum commissions can only reduce the admissible lot count.
    unit_loss = abs(stop - entry) + (stop + entry) * (FEE + slip)
    unit_loss += stop * .001 if etf else entry * (.003 + BORROW * days / 365)
    lots = math.floor(min(POSITION_CAP / (entry * LOT), RISK_CAP / (unit_loss * LOT)) + 1e-12)
    while True:
        shares = max(1, lots) * LOT
        loss = -_settle(entry, stop, shares, etf, slip, days)['net']
        if not lots or (loss <= RISK_CAP and shares * entry <= POSITION_CAP):
            break
        lots -= 1
    gain = _settle(entry, target, shares, etf, slip, days)['net']
    return dict(lots=lots, rr=gain / loss, loss=loss if lots else 0.0,
                gain=gain if lots else 0.0, amount=entry * lots * LOT)


def _bar_ok(o, h, l, c, volume):
    return (0 < l <= min(o, c) <= max(o, c) <= h and math.isfinite(h) and
            math.isfinite(c) and math.isfinite(o) and volume > 0 and math.isfinite(volume))


def _exit(o, h, l, stop, target, etf, due):
    """Coordinates are in entry-share units, including cash distributions."""
    if (o <= stop if etf else o >= stop):
        return o, 'gap_stop'
    if (o >= target if etf else o <= target):
        return target, 'gap_target'
    if due:
        return o, due
    # A known opening print precedes unknown intraday price ordering.
    if (l <= stop if etf else h >= stop):
        return stop, 'stop'
    if (h >= target if etf else l <= target):
        return target, 'target'
    return None, None


def simulate(frame, signals, *, symbol, etf=False, slip=0.0005, audit=None, single_lot=False):
    """Return completed hypothetical trades only, in chronological order.

    'i' is a positional index. 'lo', 'hi', 'stop', 'target' are nominal
    prices on that signal day. 'hold' counts sessions including entry.
    On expiry, exit at the next tradable open. A single-price bar proxies
    a locked session: no entry, no fills; a triggered exit carries forward.
    Missing sessions cannot reveal the price path. Count them under
    'censored' in the optional audit mapping, never as breakeven trades.
    """
    if not len(signals):
        return []
    if not math.isfinite(slip) or slip < 0:
        raise ValueError('invalid slippage')
    counts = {} if audit is None else audit

    def count(reason):
        counts[reason] = counts.get(reason, 0) + 1

    d, session, op, hi, lo, cl, vol, norm, split, div = (
        frame[k].to_numpy(copy=False) for k in (
            'date', 'session', 'raw_open', 'raw_high', 'raw_low', 'raw_close',
            'raw_volume', 'close', 'splits', 'dividends'))
    n, busy, trades = len(d), -1, []
    for signal in sorted(signals, key=lambda s: s['i']):
        i = int(signal['i'])
        j = i + 1
        if i < 0 or j >= n:
            count('no_next_session')
            continue
        if i <= busy:
            count('overlap')
            continue
        if session[j] != session[i] + 1 or d[j] <= d[i]:
            count('missing_open')
            continue
        # A changed price basis invalidates the pending entry interval.
        if split[j] not in (0, 1) or div[j] != 0:
            count('corporate_action_open')
            continue
        entry = float(op[j])
        if (not _bar_ok(entry, hi[j], lo[j], cl[j], vol[j]) or hi[j] == lo[j] or
                not math.isfinite(norm[j]) or norm[j] <= 0):
            count('unavailable_open')
            continue
        if not signal['lo'] <= entry <= signal['hi']:
            count('outside_range')
            continue
        stop, target = float(signal['stop']), float(signal['target'])
        hold, minimum = int(signal['hold']), float(signal['min_rr'])
        plan = size(entry, stop, target, etf=etf, slip=slip)
        if single_lot and plan['rr'] is not None:
            # Per-symbol research normalises each trade to exactly one lot,
            # independent of the account-size illustration on the calculator.
            loss = -_settle(entry, stop, LOT, etf, slip, 10)['net']
            gain = _settle(entry, target, LOT, etf, slip, 10)['net']
            plan = dict(lots=1, rr=gain/loss, loss=loss, gain=gain)
        if not plan['lots']:
            count('size_or_geometry')
            continue
        if not math.isfinite(minimum) or plan['rr'] < minimum or hold < 1:
            count('risk_reward')
            continue

        shares = plan['lots'] * LOT
        # A YF cash amount is on the split-normalised share basis. Convert to
        # a cash amount per *original* share, independently of later splits.
        anchor = float(cl[j]) / float(norm[j])
        multiple, cash, due = 1.0, 0.0, None
        for k in range(j, n):
            busy = k
            if k > j and (session[k] != session[k-1] + 1 or d[k] <= d[k-1]):
                count('censored')
                break
            if (not _bar_ok(op[k], hi[k], lo[k], cl[k], vol[k]) or
                    not math.isfinite(norm[k]) or norm[k] <= 0 or
                    not math.isfinite(split[k]) or split[k] < 0 or
                    not math.isfinite(div[k]) or div[k] < 0):
                count('censored')
                break
            multiple *= float(split[k]) or 1.0
            current_basis = float(cl[k]) / float(norm[k])
            if (not math.isclose(current_basis * multiple, anchor, rel_tol=1e-4) or
                    not math.isclose(shares * multiple, round(shares * multiple), abs_tol=1e-6)):
                count('censored')
                break
            # A mechanical ex-dividend fall is not a free gain on a short.
            cash += float(div[k]) * anchor
            o = float(op[k]) * multiple + cash
            h = float(hi[k]) * multiple + cash
            l = float(lo[k]) * multiple + cash
            quote, reason = _exit(o, h, l, stop, target, etf, due)
            if h == l:
                if quote is not None:
                    due = 'locked_exit'
                count('locked_session')
            elif quote is not None:
                adjusted = quote - cash
                if adjusted <= 0:
                    count('censored')
                    break
                calendar_days = max(1, (date.fromisoformat(str(d[k])) -
                                        date.fromisoformat(str(d[j]))).days)
                income = cash * shares * (1 if etf else -1)
                outcome = _settle(entry, adjusted, shares, etf, slip, calendar_days, income)
                trades.append(dict(
                    symbol=str(symbol), signal_date=str(d[i]), entry_date=str(d[j]), exit_date=str(d[k]),
                    lo=signal['lo'], hi=signal['hi'], hold=hold,
                    entry=entry, exit=adjusted / multiple, lots=plan['lots'], stop=stop, target=target,
                    reason=reason, sessions=k-j+1, calendar_days=calendar_days,
                    risk=plan['loss'], rr=plan['rr'], split_factor=multiple,
                    ret=100 * outcome['net'] / (entry * shares), **outcome))
                count('closed')
                break
            if k - j + 1 >= hold and not due:
                due = 'time'
        else:
            count('unfinished')
    return trades


def summarize(trades):
    """Pooled closed observations, not compounded account returns.

    Profit factor uses TWD net profits / absolute net losses. Entries on
    the same day can be correlated, so also show the number of entry days.
    """
    n = len(trades)
    net = np.fromiter((t['net'] for t in trades), dtype=float, count=n)
    ret = np.fromiter((t['ret'] for t in trades), dtype=float, count=n)
    if not np.all(np.isfinite(net)) or not np.all(np.isfinite(ret)):
        raise ValueError('non-finite trade')
    positive = net[net > 0]
    negative = net[net < 0]
    return dict(n=n, wins=len(positive), losses=len(negative),
                days=len({t['entry_date'] for t in trades}),
                win_rate=100 * len(positive) / n if n else None,
                mean_ret=float(ret.mean()) if n else None,
                median_ret=float(np.median(ret)) if n else None,
                worst_ret=float(ret.min()) if n else None,
                pf=float(positive.sum() / -negative.sum()) if len(negative) else None,
                mean_net=float(net.mean()) if n else None, net=float(net.sum()))
