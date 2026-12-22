"""Run the actual five-light stock grader on causally filtered history.

The outer simulator supplies aligned exchange dates, market, continuity and
L1/L2 gates. We recheck those two lights on the supplied indicators in JS.
Signals are theoretical observations. Position sizing is rechecked at the open.
"""
import atexit
import json
import os
from pathlib import Path
import subprocess
from threading import Lock

import numpy as np

_PROCESS = None
_OWNER = None
_LOCK = Lock()


def close():
    global _PROCESS
    if _PROCESS is not None and _OWNER == os.getpid():
        p, _PROCESS = _PROCESS, None
        p.stdin.close()
        p.stdout.close()
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


atexit.register(close)


def _grade(batch):
    global _PROCESS, _OWNER
    message = json.dumps(batch, separators=(',', ':'), allow_nan=False)
    with _LOCK:
        if _OWNER != os.getpid() or _PROCESS is None:
            _OWNER = os.getpid()
            _PROCESS = subprocess.Popen(
                ['node', str(Path(__file__).with_suffix('.cjs'))],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf-8')
        _PROCESS.stdin.write(message + '\n')
        _PROCESS.stdin.flush()
        answer = _PROCESS.stdout.readline()
        if not answer:
            raise RuntimeError('Node stock grader exited without an answer')
        return json.loads(answer)


def _previous_mean(x):
    """20 completed sessions, excluding the signal day."""
    total = np.r_[0., np.cumsum(np.where(np.isfinite(x), x, 0.), dtype=float)]
    result = np.full(len(x), np.nan)
    result[20:] = (total[20:-1] - total[:-21]) / 20
    return result


def _prefilter(volume, flags):
    # Both a box and an M top need a prior 2x break, then a lower-volume
    # rejection in the next 1–10 sessions. Do not require a new 20-day low
    # here: an M neckline can lie outside that shorter lookback.
    with np.errstate(divide='ignore', invalid='ignore'):
        ratio = volume / _previous_mean(volume)
    spikes = np.where(ratio >= 2, volume, 0.)
    previous = np.lib.stride_tricks.sliding_window_view(np.r_[np.zeros(10), spikes[:-1]], 10)
    return np.flatnonzero(flags & (ratio >= .4) & (ratio <= 1.2) & (volume < previous.max(axis=1)))


def stock(f, flags):
    """Return chronological position-indexed signals, with prices in as-traded units."""
    flags = np.asarray(flags, dtype=bool)
    if flags.shape != (len(f),):
        raise ValueError('flags must have one entry per row')
    if len(f) < 110 or not flags.any():
        return []

    def col(name):
        return f[name].to_numpy(dtype=float, copy=False)

    volume = col('raw_volume')
    indices = _prefilter(volume, flags)
    if not indices.size:
        return []
    o, h, l, c = [col('raw_' + field) for field in ['open', 'high', 'low', 'close']]
    adj, ses, split = [col(name) for name in ['adjclose', 'session', 'splits']]
    dates = f['date'].to_numpy(copy=False)
    ma = np.column_stack([col('adjma' + p) for p in ('20', '60', '240')])
    dmi = np.column_stack([col(k) for k in ('adx', 'plus', 'minus')])
    turnover = volume * c
    avg_turnover = _previous_mean(turnover)
    raw = np.column_stack([o, h, l, c])
    valid = (np.isfinite(raw).all(axis=1) & (l > 0) & (l <= np.minimum(o, c)) &
             (h >= np.maximum(o, c)) & np.isfinite(volume) & (volume > 0) &
             np.isfinite(adj) & (adj > 0) & (split == 0))
    batch, signals = [], []
    for i in indices:
        if i < 109 or c[i] >= o[i]:
            continue
        check = slice(i - 109, i + 1)
        if not valid[check].all() or not (np.diff(ses[check]) == 1).all():
            continue
        scale = c[i] / adj[i]
        moving = ma[i] * scale
        if not np.isfinite(moving).all() or not np.isfinite(dmi[i]).all():
            continue
        # Exactly the production grader's last 100 sessions. Back-adjust each
        # OHLC to the current share basis; do not inspect tomorrow's factor.
        window = slice(i - 99, i + 1)
        factor = adj[window] / c[window] * scale
        prices = np.round(raw[window] * factor[:, None], 5)
        prices[-1] = raw[i]
        if c[i] >= prices[-2, 3]:
            continue
        bars = [[str(d), *ohlc, v] for d, ohlc, v in zip(
            dates[window], prices.tolist(), volume[window].tolist())]
        batch.append([int(i), *moving.tolist(), *dmi[i].tolist(),
                      float(turnover[i]), float(avg_turnover[i]), bars])
        if len(batch) >= 32:
            signals.extend(_grade(batch))
            batch.clear()
    if batch:
        signals.extend(_grade(batch))
    return signals
