'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { analyze, size } = require('./engine.js');

// 僅為邊界測試的合成價格，不讀取、寫入或發布行情。
function candle(i, open, high, low, close, volume = 1e6) {
  const date = new Date(Date.UTC(2024, 0, 1 + i + 2 * Math.floor(i / 5))).toISOString().slice(0, 10);
  return { date, open, high, low, close, volume };
}
function breakdown() {
  const bars = Array.from({length: 30}, (_, i) => candle(i, 106, 110, 100, 105));
  return bars.concat([
    candle(30, 101, 103, 96, 97, 2e6),
    candle(31, 97, 100, 96, 99),
    candle(32, 99, 99.5, 97.5, 98, 8e5)
  ]);
}
function row(bars) {
  return {
    ...bars.at(-1), ma20: 105, ma60: 115, ma240: 130, adx: 25,
    minusDI: 35, plusDI: 15, turnover: 5e7, avgTurnover20: 3e7
  };
}
function double() {
  // 頸線早於前 20 日，藉此確定觸發來源真為雙峰。
  const bars = Array.from({length: 59}, (_, i) => {
    if (i < 20) return candle(i, 92, 96, 90, 93);
    if (i === 20 || i === 50) return candle(i, 109, 112, 108, 111);
    if (i === 26) return candle(i, 104, 105, 100, 103);
    return candle(i, 106, 109, 104, 107);
  });
  return bars.concat([
    candle(59, 104, 105, 97, 98, 2e6),
    candle(60, 98, 100, 97, 99),
    candle(61, 99, 99.5, 97.5, 98, 8e5)
  ]);
}
const check = bars => analyze(row(bars), bars);

test('放量跌破後反抽失敗，均量不含當日，量剛好 2 倍算通過', () => {
  const b = breakdown(), v = check(b);
  assert.equal(v.score, 5);
  assert.equal(v.liquid, true);
  assert.equal(v.stage, '反抽失敗');
  assert.equal(v.level, 100);
  assert.equal(v.breakDate, b[30].date);
  assert.equal(v.stop, 100.5);
  assert.equal(v.target, 90);
  assert.equal(v.rr, size({entry: 98, stop: 100.5, target: 90}).rr);
  b[30].volume--;
  assert.equal(check(b).lights[2].pass, false);
});

test('初破、未反抽、過遠、站回後再跌、未轉弱都不能全亮', () => {
  const b = breakdown();
  const early = check(b.slice(0,31));
  assert.equal(early.stage, '初破不追');
  assert.equal(early.stop, null);
  assert.equal(early.lights[3].pass, false);
  for (const [stage, change] of [
    ['等待反抽', x => { x[31].high = 98.9; x[31].close = 98.8; x[32].high = x[32].open = 98.8; }],
    ['過遠不追', x => { x[32].low = x[32].close = 96.9; }],
    ['收復失效', x => { x[31].close = 100; }],
    ['等待轉弱', x => { x[32].open = 98; }]
  ]) {
    const x = structuredClone(b);
    change(x);
    const v = check(x);
    assert.equal(v.stage, stage);
    assert.equal(v.lights[3].pass, false);
    assert.equal(v.target, null);
  }
});

test('前十日回看，超過十日不沿用舊破位', () => {
  const b = breakdown().slice(0,32);
  while (b.length < 40) b.push(candle(b.length, 98, 99.5, 97.5, 99));
  b.push(candle(40, 99, 99.5, 97.5, 98, 8e5));
  assert.equal(check(b).score, 5);
  b.push(candle(41, 98, 99.5, 97, 97.5, 8e5));
  assert.equal(check(b).breakDate, null);
});

test('M 頭要有漲勢、近似雙峰、夠深谷底並收破頸線', () => {
  const b = double(), v = check(b);
  assert.equal(v.pattern, 'M 頭');
  assert.equal(v.level, 100);
  assert.equal(v.target, 88);
  assert.equal(v.score, 5);
  for (const mutation of [
    x => { x[50].high = 119; },
    x => { x[20].high = 120; },
    x => { x[59].close = 100; },
    x => { x[0].close = x[0].high = 111; },
    x => { for (const day of x.slice(20, 59)) day.low = 107, day.high = Math.max(109, day.high), day.open = day.close = 108; }
  ]) {
    const x = structuredClone(b);
    mutation(x);
    assert.notEqual(check(x).pattern, 'M 頭');
  }
  const before = b.slice(0, 59);
  assert.equal(check(before).breakDate, null);
});

test('缺日線、僅有收盤、無效值、日期重複或錯價，均不推測後三燈', () => {
  const b = breakdown(), r = row(b);
  for (const x of [
    [], b.map(({date, close, volume}) => ({date, close, volume})), b.slice(0, -1),
    b.slice(0, 2).concat(b), b.map((k,i) => i === 10 ? {...k, high: NaN} : k),
    b.map((k,i) => i === 30 ? {...k, volume: 0} : k),
    b.map((k,i) => i === 32 ? {...k, high: 101} : k)
  ]) {
    const v = analyze(r, x);
    assert.deepEqual(v.lights.map(l => l.pass), [true,true,null,null,null]);
    assert.equal(v.score, 2);
  }
  assert.equal(analyze({...r, priceVerified:false},b).score, 0);
  assert.equal(analyze({...r, volume:0},b).score, 0);
  assert.equal(analyze({...r, ma240:0},b).lights[0].pass, null);
  assert.equal(analyze({...r, plusDI:null},b).lights[1].pass, null);
  assert.equal(analyze({...r, minusDI:15},b).lights[1].pass, false);
  assert.equal(analyze({...r, turnover:5e7-1},b).liquid, false);
  b[32].open = b[32].low = b[32].high = 98;
  assert.equal(check(b).liquid, false);
});

test('改動未來資料，不影響任何已知訊號', () => {
  const b = breakdown(), r = row(b);
  const expected = analyze(r,b);
  b.push(candle(33, 100, 500, 1, 300, 9999999));
  assert.deepEqual(analyze(r,b), expected);
});

test('空方賣出課稅、券費、雙邊成本與整張風險上限', () => {
  const p = {entry:100, stop:102, target:90, capital:2e6};
  const s = size(p);
  const roundTrip = out => (100+out)*1000*(0.001425+0.0005)+300+100000*0.06*10/365;
  assert.equal(s.lots, 1);
  assert.ok(Math.abs(s.loss - 2000 - roundTrip(102)) < 1e-8);
  assert.ok(Math.abs(s.gain - 10000 + roundTrip(90)) < 1e-8);
  assert.equal(s.rr, s.gain / s.loss);
  const small = size({...p,capital:1e5});
  assert.equal(small.lots, 0);
  assert.equal(small.loss, 0);
  assert.equal(small.gain, 0);
  assert.equal(small.amount, 0);
  assert.equal(small.oneLotLoss, s.loss);
  assert.equal(size({...p, riskPct:1, capPct:10}).lots, 2);
});

test('反一以買進方向試算，一筆最低 20 元、賣出時課稅、無券費', () => {
  const p = {entry:10, stop:9.75, target:10.75, etf:true, capital:1e5, riskPct:1, capPct:10};
  const s = size(p);
  assert.equal(s.lots, 1);
  assert.ok(Math.abs(s.loss - (250 + 40 + 9.75 + 19750*0.0005)) < 1e-8);
  assert.ok(Math.abs(s.gain - (750 - 40 - 10.75 - 20750*0.0005)) < 1e-8);
  assert.deepEqual(size({...p,borrowPct:50}),s);
  assert.equal(size({...p,capPct:100,riskPct:0.60}).lots, 2);
});

test('試算拒絕空白價格、錯方向、零風險、負費率和無效數值', () => {
  const p = {entry:100, stop:102, target:90};
  for (const bad of [{entry:''}, {target:0}, {entry:105}, {stop:90}, {etf:true}, {days:0},
                     {borrowPct:-1}, {riskPct:0}, {capPct:101}, {capital:Infinity}, {stop:NaN}]) {
    assert.equal(size({...p, ...bad}), null);
  }
  assert.equal(size({entry:'100', stop:'102', target:'90'}).rr, size(p).rr);
});
