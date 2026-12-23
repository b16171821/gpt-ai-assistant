'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {render} = require('./shape-chart.js');
const bars=[
  ['2026-12-17',12,12.5,11.9,12.3],['2026-12-18',12.3,12.4,12,12],
  ['2026-12-21',12,12.1,11.8,12.05],['2026-12-22',12.2,12.55,12.1,12.5]
];
const signal={signal_date:'2026-12-18',entry:12,stop:11.7,target:12.5,level:11.9,lo:11.95,hi:12.05};
const trade={...signal,entry_date:'2026-12-21',exit_date:'2026-12-22',exit:12.50,ret:3.64,reason:'target'};

test('反一歷史圖包含完整日期、價位、買賣箭頭、淨報酬和逐根 OHLC',()=>{
  const html=render(bars,trade,true);
  const svg=html.match(/<svg[^]*?<\/svg>/)[0];
  for(const value of ['買入 12.00','賣出 12.50','淨報酬 +3.64%','歷史模擬','支撐','停損','目標',
      '2026-12-21','2026-12-22','data-point="entry"','data-point="exit"','紅漲','綠跌'])
    assert.ok(svg.includes(value),value);
  assert.equal(svg.match(/data-bar=/g).length,bars.length);
  assert.doesNotMatch(svg,/NaN|Infinity|undefined|<script|onload/);
  assert.match(render(bars,{...trade,actions:true},true),/除權息或分割/);
});

test('個股放空、同日停損買回分成兩段標示，不重疊',()=>{
  const t={...trade,exit_date:trade.entry_date,level:12.04,target:11.4,stop:12.1,exit:12.1,
           ret:-1.55,reason:'stop'};
  const s=render(bars.slice(0,3),t,false);
  assert.match(s,/放空賣出 12.00/);
  assert.match(s,/買回 12.10/);
  assert.match(s,/淨報酬 -1.55%/);
  assert.match(s,/頸線／壓力/);
  const y=Array.from(s.matchAll(/<g data-point="(?:entry|exit)">.*?<rect x="[^"]+" y="([\d.]+)"/g),m=>Number(m[1]));
  assert.equal(y.length,2);
  assert.ok(Math.abs(y[0]-y[1])>100);
});

test('未成交與一般 K 線不虛構交易、頸線或未來棒',()=>{
  const pre=bars.slice(0,2);
  const s=render(pre,{...signal,level:null},true);
  assert.match(s,/未成交/);
  assert.match(s,/參考買入/);
  assert.match(s,/11.95～12.05 元/);
  assert.doesNotMatch(s,/淨報酬|data-point|支撐|12-21/);
  const bare=render(pre,{signal_date:signal.signal_date,entry:12},false);
  assert.match(bare,/收盤日 K/);
  assert.doesNotMatch(bare,/目標|停損|data-point|頸線|放空/);
  assert.equal(render(bars,signal,true),'');
  assert.equal(render(bars.slice(0,3),trade,true),'');
});

test('拒絕日期錯位、異常行情、虛假成交及文字注入',()=>{
  for(const patch of [{reason:'<img onerror=1>'},{reason:'__proto__'},{signal_date:'2026-02-31'},
      {entry_date:'2026-12-22'},{exit_date:undefined},{entry:12.04},{exit:441},{ret:NaN},{exit:'12'},
      {level:Infinity},{lo:12.01},{hi:11},{stop:12.4},{target:11},{signal_date:'<svg>'}])
    assert.equal(render(bars,{...trade,...patch},true),'');
  for(const data of [null,[],bars.slice().reverse(),[bars[1],...bars],[[bars[0][0],12,11,10,10],...bars.slice(1)]])
    assert.equal(render(data,trade,true),'');
});

test('跳空越過目標時標明採用保守的目標價',()=>{
  const g=[...bars.slice(0,3),['2026-12-22',12.9,13,12.8,12.85]];
  assert.equal(render(g,trade,true),'');
  assert.match(render(g,{...trade,reason:'gap_target'},true),/跳空達標，按目標價計/);
});
