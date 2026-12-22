/* 阿波空方研究。輸入 MA、Wilder DMI 與已換算至當日價格基準的成交日 K。
 * 大盤、交易日連續性、還原因子、處置與券源由上層另外核驗。 */
(function (root) {
  'use strict';
  const positive = value => Number.isFinite(value) && value > 0;
  const num = value => typeof value === 'string' && value.trim() ? Number(value) : value;
  const fmt = value => value.toFixed(2);
  const fee = value => Math.max(20, value * 0.001425);
  const lot = 1000;

  // 反向 ETF 使用本身的買進價與賣出價。個股空方於進場賣出，回補時買入。
  function size(input = {}) {
    if (!input || typeof input !== 'object') return null;
    const { etf = false } = input;
    const { entry, stop, target, capital, riskPct, capPct, borrowPct, days } =
      Object.fromEntries(Object.entries({
        capital: 1e6, riskPct: 0.25, capPct: 20, borrowPct: 6, days: 10, ...input
      }).map(([k, v]) => [k, num(v)]));
    if (typeof etf !== 'boolean' ||
        ![entry, stop, target, capital, riskPct, capPct].every(positive) ||
        riskPct > 100 || capPct > 100 ||
        (!etf && (!Number.isFinite(borrowPct) || borrowPct < 0 || !Number.isSafeInteger(days) || days < 1)) ||
        !(etf ? stop < entry && entry < target : target < entry && entry < stop)) return null;

    function net(exit, lots) {
      const a = entry * lot * lots, b = exit * lot * lots;
      const tax = etf ? b * 0.001 : a * 0.003;
      const carry = etf ? 0 : a * (borrowPct / 100) * days / 365;
      return (etf ? b - a : a - b) - fee(a) - fee(b) - (a + b) * 0.0005 - tax - carry;
    }
    // 最低手續費逐筆計算，有些低價股不能用每張費用直接乘張數。
    let lo = 0, hi = Math.floor(capital * (capPct / 100) / (entry * lot));
    if (!Number.isSafeInteger(hi)) return null;
    const budget = capital * (riskPct / 100);
    while (lo < hi) {
      const mid = lo + Math.ceil((hi - lo) / 2);
      if (-net(stop, mid) <= budget) lo = mid;
      else hi = mid - 1;
    }
    const oneLotLoss = -net(stop, 1), oneLotGain = net(target, 1);
    const loss = lo ? -net(stop, lo) : 0, gain = lo ? net(target, lo) : 0;
    const rr = lo ? gain / loss : oneLotGain / oneLotLoss;
    const amount = entry * lot * lo;
    if (![oneLotLoss, oneLotGain, loss, gain, rr, amount].every(Number.isFinite)) return null;
    return { lots: lo, loss, gain, rr, amount, oneLotLoss, oneLotGain };
  }

  const validDay = d => typeof d === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(d) &&
    Number.isFinite(Date.parse(d)) && new Date(d).toISOString().slice(0, 10) === d;
  const low = rows => Math.min(...rows.map(b => b.low));
  const high = rows => Math.max(...rows.map(b => b.high));
  const ratio = (bars, i) => bars[i].volume /
    (bars.slice(i - 20, i).reduce((sum, b) => sum + b.volume, 0) / 20);

  function candles(raw, d) {
    if (!Array.isArray(raw)) return [];
    const rows = raw.filter(b => b && typeof b.date === 'string' && b.date <= d)
      .slice(-100).map(b => ({
        date: b.date, open: num(b.open), high: num(b.high), low: num(b.low),
        close: num(b.close), volume: num(b.volume)
      }));
    if (rows.at(-1)?.date !== d) return [];
    for (let i = 0; i < rows.length; i++) {
      const b = rows[i];
      if (!validDay(b.date) || (i > 0 && rows[i - 1].date >= b.date) ||
          ![b.low, b.open, b.high, b.close, b.volume].every(positive) ||
          b.low > Math.min(b.open, b.close) || b.high < Math.max(b.open, b.close)) return [];
    }
    return rows;
  }

  // 只用跌破日之前已確認的兩個波峰，避免用未來價回填轉折點。
  function doubleTop(bars, j) {
    const peak = i => bars[i].high > Math.max(bars[i-2].high, bars[i-1].high) &&
      bars[i].high >= Math.max(bars[i+1].high, bars[i+2].high);
    for (let q = j - 3; q >= Math.max(30, j - 20); q--) {
      if (!peak(q)) continue;
      for (let p = q - 10; p >= Math.max(20, q - 45); p--) {
        if (!peak(p)) continue;
        const h1 = bars[p].high, h2 = bars[q].high;
        if (Math.abs(h2 / h1 - 1) > 0.03 + 1e-10 ||
            h1 < low(bars.slice(p - 20, p)) * 1.10 ||
            bars[p].close <= bars[p - 20].close) continue;
        const valley = bars.slice(p + 1, q);
        const level = low(valley), top = Math.max(h1, h2);
        if (level > 0.95 * Math.min(h1, h2) || bars[j].close >= level ||
            high(bars.slice(p + 1, j)) > top ||
            bars.slice(q, j).some(b => b.close < level)) continue;
        return { pattern: 'M 頭', level, top };
      }
    }
    return null;
  }

  function breakdown(bars, j) {
    const prev = bars.slice(j - 20, j);
    const level = low(prev);
    const shape = doubleTop(bars, j) ||
      (bars[j].close < level ? { pattern: '跌破箱底', level, top: high(prev) } : null);
    return shape && { ...shape, j, vr: ratio(bars, j) };
  }

  function analyze(row, raw = []) {
    const lights = [];
    const result = {
      lights, score: 0, pattern: '未確認', stage: '日線不足', level: null,
      stop: null, target: null, rr: null, breakDate: null, liquid: false
    };
    function add(pass, detail) {
      lights.push({pass, detail});
      if (pass === true) result.score++;
    }
    function unknown(reason) {
      while (lights.length < 5) add(null, reason);
      return result;
    }
    if (!row || !validDay(row.date) || row.dataFresh === false || row.priceVerified === false ||
        [row.officialDataDate, row.strategyAsOfDate].some(d => d && d !== row.date) ||
        !positive(num(row.close)) || !positive(num(row.volume))) return unknown('收盤日、價格或成交量未核實');
    const close = num(row.close);
    const [m, s, y] = [row.ma20, row.ma60, row.ma240].map(num);
    const [adx, minus, plus] = [row.adx, row.minusDI, row.plusDI].map(num);
    const [value, avg] = [row.turnover, row.avgTurnover20].map(num);
    result.liquid = positive(value) && positive(avg) && value >= 5e7 && avg >= 3e7;
    if ([m, s, y].every(positive)) {
      const extended = close < 0.85 * m || close < 0.7 * s;
      add(close < m && m < s && s < y && !extended,
        '收盤 ' + fmt(close) + '，月／季／年線 ' + [m, s, y].map(fmt).join('／') +
        (extended ? '，乖離過大' : ''));
    } else add(null, '月、季或年線不足');
    if ([adx, minus, plus].every(v => Number.isFinite(v) && v >= 0 && v <= 100)) {
      add(adx >= 25 && minus > plus, 'ADX ' + fmt(adx) + '，−DI ' + fmt(minus) + '，+DI ' + fmt(plus));
    } else add(null, '缺 ADX 或方向指標');

    const b = candles(raw, row.date), i = b.length - 1, today = b[i];
    if (i < 20) return unknown('需含當日的完整開高低收量，收盤價序列不足以判型');
    if (['open','high','low','close','volume'].some(k => row[k] != null &&
        (!positive(num(row[k])) || Math.abs(num(row[k]) - today[k]) > (k === 'volume' ? 0 : 0.005001)))) {
      return unknown('快照與當日 K 棒不一致');
    }
    if (today.high === today.low) {
      result.liquid = false;
      result.stage = '單一價';
      return unknown('單一價日，無法確認可成交性');
    }

    // 不在初破當日追空。優先追蹤最近一次量達前 20 日均量兩倍的破位。
    let event = breakdown(b, i), lightVolume = null;
    for (let j = i - 1; !event && j >= Math.max(20, i - 10); j--) {
      const prior = breakdown(b, j);
      if (prior?.vr >= 2) event = prior;
      else if (prior && !lightVolume) lightVolume = prior;
    }
    event ||= lightVolume;
    if (!event) {
      if (i < 30) return unknown('未找到破位，完整檢查 10 日需 31 根日 K');
      result.stage = '未破位';
      add(false, '近 10 日無放量破位');
      add(false, '未確認箱底或雙峰頸線跌破');
      add(null, '無有效結構可估算');
      return result;
    }

    const { j, vr, level, top, pattern } = event;
    Object.assign(result, { pattern, level, breakDate: b[j].date });
    const nowVR = ratio(b, i);
    const volumeOK = i > j && vr >= 2 && nowVR >= 0.4 && nowVR <= 1.2 && today.volume < b[j].volume;
    add(volumeOK, '破位量 ' + fmt(vr) + ' 倍，今日 ' + fmt(nowVR) + ' 倍（各以前 20 日為準）');
    const after = b.slice(j + 1);
    const reclaimed = after.some(day => day.close >= level);
    const reboundHigh = high(after);
    if (j === i) result.stage = '初破不追';
    else if (reclaimed) result.stage = '收復失效';
    else if (close < level * 0.97) result.stage = '過遠不追';
    else if (reboundHigh < level * 0.99) result.stage = '等待反抽';
    else if (close >= b[i-1].close || close >= today.open) result.stage = '等待轉弱';
    else result.stage = '反抽失敗';
    const structure = result.stage === '反抽失敗';
    add(structure, pattern + '，壓力 ' + fmt(level) + '，' + result.stage);
    if (!structure) {
      add(null, '反抽失敗前不估交易價位');
      return result;
    }

    // 百分位為理論試算精度，未套用個別證券的報價級距。
    const ceilCent = price => Math.ceil(price * 100 - 1e-8) / 100;
    const stop = ceilCent(Math.max(level, reboundHigh) * 1.005);
    const target = ceilCent(Math.max(close * 0.85, 2 * level - top));
    const plan = size({entry: close, stop, target});
    if (!plan) {
      add(false, '型態投射已無足夠下跌空間');
      return result;
    }
    const distance = (stop / close - 1) * 100;
    Object.assign(result, { stop, target, rr: plan.rr });
    add(distance >= 1 - 1e-9 && distance <= 4 + 1e-9 && plan.rr >= 2,
      '停損距離 ' + fmt(distance) + '%，淨風報比 ' + fmt(plan.rr) +
      (plan.lots ? '' : '（一張理論值，預設額度不足一張）'));
    return result;
  }

  const api = Object.freeze({analyze, size});
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.Bear = api;
})(globalThis);
