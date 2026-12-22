"""Build an isolated, read-only market snapshot for the short-side research page.

Run from the repository root after the Taiwan scanner. Only bear/quotes.json
is replaced, atomically, after validation. No broker or account data.
"""
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
import sys
import time

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import tw_official_data as tw  # noqa: E402

TAIPEI = timezone(timedelta(hours=8))
N_STOCK = 240
MIN_BARS = 110
N_PAIR = 32
PRICES = ("open", "high", "low", "close")
MI_SOURCE = "TWSE MI_INDEX ALLBUT0999"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def positive(value):
    result = float(str(value).strip().replace(",", ""))
    require(math.isfinite(result) and result > 0, "invalid number")
    return result


def candle(day, values):
    bar = {k: positive(values[k]) for k in (*PRICES, "volume")}
    require(bar["volume"].is_integer(), "fractional shares")
    bar["volume"] = int(bar["volume"])
    require(bar["low"] <= min(bar["open"], bar["close"]) and
            max(bar["open"], bar["close"]) <= bar["high"], "invalid OHLC")
    return {"date": day, **bar}


def candidates(snapshot, now):
    """Require the original scanner's complete, same-session official close."""
    today = now.astimezone(TAIPEI)
    day = today.date().isoformat()
    meta, rows = snapshot["meta"], snapshot["stocks"]
    require(today.weekday() < 5 and (today.hour, today.minute) >= (14, 30),
            "台北尚未到平日收盤核對時間")
    require(meta["officialDataDate"] == meta["strategyAsOfDate"] == day,
            "主站尚無台北當日收盤，保留舊檔")
    require(meta["strategySystem"] == "apo-five-lights-1.0" and
            meta["freshnessStatus"] == "COMPLETE" and meta["staleCount"] == 0 and
            meta["freshCount"] == meta["totalAnalyzed"] == len(rows) and
            95 <= float(meta["officialCoveragePct"]) <= 100 and
            len(rows) >= .9 * meta["totalMaster"], "主站行情不完整")
    selected, seen = {}, set()
    for row in rows:
        code = row["code"]
        require(re.fullmatch(r"[0-9]{4}", code) and code not in seen, "代號錯誤或重複")
        seen.add(code)
        require(row["date"] == row["strategyAsOfDate"] == row["officialDataDate"] == day
                and row["dataFresh"] is True and row["priceVerified"] is True,
                "混入未核實行情")
        if (row.get("turnover") or 0) >= 50_000_000 and (row.get("avgTurnover20") or 0) >= 30_000_000:
            ticker = code + {"上市": ".TW", "上櫃": ".TWO"}[row["market"]]
            selected[ticker] = row
    require(selected, "無可核對的個股")
    return day, selected


def request(*args, **kwargs):
    time.sleep(2.5)
    return tw.request_json(*args, **kwargs, timeout=15)


def sessions(day, requester):
    # Use actual exchange sessions. Weekend/typhoon/holiday gaps are not imputed.
    frame = tw.fetch_twse_index_history(day, requester=requester, months=14)
    days = [v.date().isoformat() for v in frame.index[-N_STOCK:]]
    require(len(days) == N_STOCK and days[-1] == day and days == sorted(set(days)),
            "交易日日曆不足")
    dates = list(map(date.fromisoformat, days))
    require(all(x.weekday() < 5 for x in dates) and
            all((b-a).days <= 15 for a, b in zip(dates, dates[1:])), "交易日日曆異常")
    return days


def history(row, frame, days):
    """Express historical OHLC in the last session's raw-price units."""
    require(row["date"] == days[-1] and len(days) == N_STOCK, "date mismatch")
    official = candle(days[-1], row)
    frame = frame.copy()
    index = pd.DatetimeIndex(frame.index)
    if index.tz is not None:
        index = index.tz_convert(TAIPEI)
    frame.index = index.strftime("%Y-%m-%d")
    frame = frame.loc[(frame.index >= days[0]) & (frame.index <= days[-1])]
    require(frame.index.is_unique, "duplicate bars")
    require(not (frame.loc[~frame.index.isin(days), "Volume"] > 0).any(), "calendar mismatch")
    frame = frame.reindex(days)
    # New listings or an older suspension can leave MA240 unverified.
    # Never stitch over gaps in the history used for any indicator.
    if frame.iloc[:-MIN_BARS][["Close", "Adj Close", "Volume", "Stock Splits"]].isna().any().any() or (
        frame.iloc[:-MIN_BARS]["Volume"] <= 0).any() or (frame.iloc[:-MIN_BARS]["Stock Splits"] != 0).any():
        frame = frame.iloc[-MIN_BARS:]
        days = days[-MIN_BARS:]
    require((frame["Stock Splits"] == 0).all(), "split or missing session")
    factors = frame["Adj Close"] / frame["Close"]
    anchor = positive(factors.iloc[-1])
    bars = []
    for d, raw in zip(days, frame.to_dict("records")):
        item = candle(d, {k: raw[k.title()] for k in (*PRICES, "volume")})
        factor = positive(factors.at[d]) / anchor
        if d == days[-1]:
            # Minor volume differences can reflect after-hours or odd-lot scope.
            require(all(math.isclose(item[k], official[k], rel_tol=1e-6, abs_tol=.0002)
                        for k in PRICES), "official price mismatch")
            require(abs(item["volume"] - official["volume"]) <= .15 * official["volume"],
                    "official volume mismatch")
            item = official
        else:
            for key in PRICES:
                item[key] = round(item[key] * factor, 5)
        if bars:
            require(.89 <= item["close"] / bars[-1]["close"] <= 1.11,
                    "abnormal adjusted return")
        bars.append(item)
    return bars


def indicators(bars):
    # Compute every bear indicator from this single adjusted price series.
    # Reuse the long module's Wilder algorithm, never its rating.
    from apo_five_lights import wilder_dmi
    frame = pd.DataFrame(bars).rename(columns=str.title)
    last = wilder_dmi(frame).iloc[-1]
    def optional(n):
        return float(n) if math.isfinite(n) else None
    return {**{f"ma{n}": optional(frame["Close"].rolling(n).mean().iloc[-1])
               for n in (20, 60, 240)},
            "adx": optional(last["ADX"]), "plusDI": optional(last["PLUS_DI"]),
            "minusDI": optional(last["MINUS_DI"]),
            "avgTurnover20": float((frame["Close"] * frame["Volume"]).iloc[-21:-1].mean())}


def stock_series(selected, days, download, sleep):
    result, rejected = {}, Counter()
    start = date.fromisoformat(days[-1]) - timedelta(days=450)
    end = date.fromisoformat(days[-1]) + timedelta(days=1)  # yfinance end is exclusive
    symbols = sorted(selected)
    for offset in range(0, len(symbols), 60):
        batch = symbols[offset:offset+60]
        sleep(1)
        for attempt in range(2):
            try:
                data = download(" ".join(batch), start=start.isoformat(), end=end.isoformat(),
                                interval="1d", group_by="ticker", actions=True, auto_adjust=False,
                                progress=False, threads=6, timeout=15)
                if data is not None and not data.empty:
                    break
            except Exception as exc:
                print("yfinance batch:", type(exc).__name__, flush=True)
            if not attempt:
                sleep(8)
        else:
            rejected["batch unavailable"] += len(batch)
            continue
        for ticker in batch:
            row = selected[ticker]
            try:
                if isinstance(data.columns, pd.MultiIndex):
                    part = data[ticker]
                else:
                    require(len(batch) == 1, "ambiguous ticker")
                    part = data
                result[row["code"]] = history(row, part, days)
            except (KeyError, IndexError, ValueError, TypeError, ZeroDivisionError) as exc:
                rejected[str(exc) if isinstance(exc, ValueError) else "missing fields"] += 1
    require(len(result) >= .75 * len(selected),
            f"個股驗證未達 75%，保留舊檔 {len(result)}/{len(selected)} {rejected}")
    return result, dict(rejected)


def parse_pair(payload, day):
    require(payload.get("stat") == "OK" and payload.get("date") == day.replace("-", ""),
            "MI_INDEX date mismatch")
    indices, etfs = [], []
    fields = {"open": "開盤價", "high": "最高價", "low": "最低價",
              "close": "收盤價", "volume": "成交股數"}
    for table in payload["tables"]:
        names = [str(v).strip() for v in (table.get("fields") or [])]
        if "指數" in names and "收盤指數" in names and "報酬" not in (table.get("title") or ""):
            for values in table.get("data") or []:
                if values[names.index("指數")].strip() in ("臺灣50指數", "台灣50指數"):
                    indices.append(positive(values[names.index("收盤指數")]))
        if "證券代號" in names and set(fields.values()).issubset(names):
            for values in table.get("data") or []:
                if values[names.index("證券代號")].strip() == "00632R":
                    etfs.append(candle(day, {k: values[names.index(v)] for k, v in fields.items()}))
    require(len(indices) == len(etfs) == 1, "missing or duplicate TW50/00632R")
    return {"date": day, "close": indices[0]}, etfs[0]


def pair_series(days, prior, requester):
    cache = {}
    if prior.get("stats", {}).get("pairSource") == MI_SOURCE:
        for ix, etf in zip(prior["tw50"], prior["etf"]):
            if ix["date"] == etf["date"] and ix["date"] < days[-1]:
                d = ix["date"]
                cache[d] = ({"date": d, "close": positive(ix["close"])}, candle(d, etf))
    pairs = {}
    for day in reversed(days[-N_PAIR:]):
        if day in cache:
            pairs[day] = cache[day]
        else:
            payload = requester(tw.TWSE_DAILY_URL, params={
                "date": day.replace("-", ""), "type": "ALLBUT0999", "response": "json"})
            pairs[day] = parse_pair(payload, day)
    index, etfs = zip(*(pairs[d] for d in days[-N_PAIR:]))
    for series in (index, etfs):
        require(all(.88 <= b["close"] / a["close"] <= 1.12 for a, b in zip(series, series[1:])),
                "possible corporate action or anomalous price")
    return list(index), list(etfs)


def collect(snapshot, path, now, download, requester=request, sleep=time.sleep):
    day, selected = candidates(snapshot, now)
    prior = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    require(prior.get("date", "") <= day, "禁止回寫較早日期")
    days = sessions(day, requester)
    bars, rejected = stock_series(selected, days, download, sleep)
    try:
        index, etfs = pair_series(days, prior, requester)
    except Exception as exc:
        print("::warning::TW50 / 00632R 未能交叉核對，暫停反一", type(exc).__name__, str(exc)[:180], flush=True)
        index, etfs = [], []
    if prior.get("date") == day:
        require(len(bars) >= len(prior["bars"]) and len(index) >= len(prior["tw50"]),
                "同日重試品質下降，保留舊檔")
    stats = {"eligible": len(selected), "verified": len(bars), "rejected": rejected,
             "sessions": len(days), "pairDays": len(index), "pairSource": MI_SOURCE,
             "source": "TWSE / TPEx official close + yfinance adjusted OHLC"}
    metrics = {code: indicators(series) for code, series in bars.items()}
    payload = {"date": day, "indicators": metrics, "bars": bars, "tw50": index, "etf": etfs, "stats": stats}
    encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    if prior != payload:
        temp = path.with_suffix(".tmp")
        temp.write_text(encoded + "\n", encoding="utf-8")
        temp.replace(path)
    print(day, stats, flush=True)
    return payload


if __name__ == "__main__":
    import yfinance as yf

    source = ROOT / "data" / "latest.json"
    collect(json.loads(source.read_text(encoding="utf-8-sig")), ROOT / "bear" / "quotes.json",
            datetime.now(TAIPEI), yf.download)
