'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const Bear = require('./engine.js');
const ui = require('./action-ui.js');
const {render, overview, examples} = ui;
const stock = (key = 'short') => {
  const ex = examples[key];
  return {
    code:ex.etf ? '00632R' : '1234', etf:ex.etf, close:ex.entry, ready:true,
    level:ex.etf ? 32123.45 : 50, stage:ex.etf ? '等次日驗價' : '反抽失敗',
    lights:Array.from({length:5}, () => ({pass:true})), score:5,
    plan:{...ex, enabled:true, hold:5, rr:Bear.size(ex).rr}
  };
};
const noRange = s => assert.doesNotMatch(s, /ba-prices|放空賣出區|反一買入區|模擬候選/);

test('mobile script works standalone, without DOM, network or an engine global', () => {
  const ctx = {};
  vm.runInNewContext(readFileSync(require.resolve('./action-ui.js'), 'utf8'), ctx);
  assert.equal(ctx.BearAction.render(stock(), true), render(stock(), true));
  assert.ok(ctx.BearAction.overview(null,false).includes('目前暫停判讀'));
});
test('stock covers by buying, inverse ETF exits by selling, index is in points', () => {
  const short = render(stock(),true);
  assert.match(short,/放空賣出區.*48.95～49.05/);
  assert.match(short,/停損買回.*50.30/);
  assert.match(short,/達標回補.*45.00/);
  assert.match(short,/券源/);
  assert.doesNotMatch(short,/達標賣出|反一買入區/);
  const etf = render(stock('etf'),true);
  assert.match(etf,/臺灣 50 支撐 32,123.45 點/);
  assert.match(etf,/反一買入區.*11.96～12.04/);
  assert.match(etf,/停損賣出.*11.70/);
  assert.match(etf,/達標賣出.*12.90/);
  assert.doesNotMatch(etf,/回補|放空賣出區|券源/);
  assert.match(etf,/5 個交易日.*開盤賣出/);
  assert.match(short,/5 個交易日.*開盤回補/);
});
test('levels carry their own units and invalid tick sizes are never rounded into a plan', () => {
  const r = stock(), e = stock('etf');
  noRange(render({...r,plan:{...r.plan,stop:50.25}},true));
  noRange(render({...e,plan:{...e.plan,stop:11.701}},true));
  assert.match(render({...r,plan:{...r.plan,rule:'S3',watch:51.3}},true),/前 20 日高點 51.30 元/);
  assert.match(render({...e,plan:{...e.plan,rule:'E3',watch:34800}},true),/臺灣 50 月線 34,800.00 點/);
});
test('examples have valid ticks and the default sizing model passes throughout', () => {
  const html = overview({},true);
  assert.match(html,/模擬教學，非今日標的/);
  for (const [key, ex] of Object.entries(examples)) {
    assert.ok(html.includes('data-demo="'+key+'"'));
    assert.ok(ex.lo <= ex.entry && ex.entry <= ex.hi);
    const tick = x => ex.etf ? (x<50?1:5) : (x<10?1:x<50?5:x<100?10:x<500?50:x<1000?100:500);
    for (const p of [ex.lo,ex.hi,ex.stop,ex.target,ex.entry]) {
      assert.equal(Math.round(p * 100) % tick(p), 0);
    }
    for (let c=Math.round(ex.lo*100); c<=Math.round(ex.hi*100); c+=tick(c/100)) {
      const entry = c/100;
      const plan = Bear.size({...ex,entry});
      assert.ok(plan && plan.rr >= 2 && plan.lots >= 1, key+' '+entry);
      if (!ex.etf) assert.ok(ex.stop/entry >= 1.01 && ex.stop/entry <= 1.04);
      else assert.ok(Math.abs(entry/ex.entry - 1) <= .01);
    }
  }
});
test('unverified, historical, failed or malformed signals never receive trading prices', () => {
  for (const key of ['short','etf']) {
    const r = stock(key);
    noRange(render(r,false));
    noRange(render(r,'true'));
    for (const overrides of [{plan:null},{score:4},{ready:false},{lights:[]},{close:0},
        {lights:[{},...r.lights.slice(1)]},{stage:'收復失效'}]) noRange(render({...r,...overrides},true));
    for (const overrides of [{enabled:false},{enabled:'true'},{rr:1.99},{lo:0},{lo:null},
        {lo:Infinity},{hi:NaN},{stop:-3},{target:'45'},{hi:r.plan.lo-.01},
        {stop:r.plan.target,target:r.plan.stop}]) {
      noRange(render({...r,plan:{...r.plan,...overrides}},true));
    }
  }
  assert.equal(render(null,false),'');
});
test('show a concrete waiting condition, never use an old close as the opening range', () => {
  const r = {...stock(), ready:false, plan:null, stop:51.30, target:43};
  const stale = render({...r,stage:'收復失效'},true);
  assert.match(stale,/已收復原支撐/);
  assert.doesNotMatch(stale,/51.30|49.00|43.00/);
  assert.match(render({...r,stage:'初破不追'},true),/不追空/);
  assert.match(render({...r,stage:'等待反抽'},true),/99%/);
  const watch = render({...r,level:null,plan:{enabled:false,watch:46.70,why:'缺成交量'}},true);
  assert.match(watch,/觀察關卡 46.70 元/);
  assert.match(watch,/缺成交量/);
});
test('data fields cannot introduce markup', () => {
  const injection = '<img src=x onerror="x()">&\'';
  const r = stock();
  r.plan = {...r.plan,enabled:false,why:injection,rule:injection};
  const out = render({...r,name:injection,reason:injection},true);
  assert.doesNotMatch(out,/<img|<script/);
  assert.match(out,/&lt;img src=x onerror=&quot;x\(\)&quot;&gt;&amp;&#39;/);
});
test('explicit preview is distinct from a current candidate, and is always gated', () => {
  for (const key of ['short','etf']) {
    const r = stock(key);
    const preview = {...r,ready:false,score:3,plan:{...r.plan,enabled:false,preview:true,
      why:'<b>少兩燈</b>'}};
    const out = render(preview,true);
    assert.match(out,/ba-preview/);
    assert.match(out,/假設試算｜未啟動/);
    assert.match(out,/&lt;b&gt;少兩燈&lt;\/b&gt;/);
    assert.match(out,/ba-prices/);
    assert.doesNotMatch(out,/ba-plan|模擬候選/);
    noRange(render(preview,false));
    noRange(render({...preview,stage:'收復失效'},true));
    noRange(render({...preview,plan:{...preview.plan,hi:null}},true));
    noRange(render({...preview,plan:{...preview.plan,preview:'true'}},true));
    assert.doesNotMatch(render({...r,plan:{...r.plan,preview:true}},true),/ba-preview/);
  }
});

test('東陽與反一的已核實快照在跨日後仍能解讀，價格與方向各自獨立',()=>{
  const leader=require('./leader.js');
  const now=Date.parse('2026-12-23T18:16:00+08:00');
  const source={now,date:'2026-12-22',verified:true,current:false};
  for(const [etf,code,close,key,policy,expected] of [
    [false,'1319',77.6,'A02-1',['兩日',-1.5,1.5,3.5,1.8,2],['參考放空價 77.60','放空區間 76.50～78.70','目標買回價 76.20','停損買回價 80.40']],
    [true,'00632R',11.27,'B01-1',['兩日',-1,1,2,1.15,2],['參考買入價 11.27','買入區間 11.16～11.38','目標賣出價 11.40','停損賣出價 11.04']]
  ]){
    const defs={key,policy,side:etf?'etf':'stock',labels:['a','b','c','d','e']};
    const r=leader.match({etf,code,close,history:true},{[key.split('-')[0]]:31},[defs],false);
    const ref=ui.priceReference(r,source);
    const html=ui.pricePanel(ref,r);
    assert.equal(ref.past,true);
    for(const field of expected)assert.ok(ref.summary.includes(field));
    assert.match(html,/歷史試算.*2026-12-22/);
    assert.doesNotMatch(html,/模擬候選|ba-prices|ba-plan/);
    if(!etf)assert.match(html,/3,465.*2,500/);
    assert.equal(r.ready,false);
    assert.equal(ui.priceReference(r,{...source,verified:false}),null);
    for(const date of ['2026-12-24','2026-12-23','2026-02-29','bad'])assert.equal(ui.priceReference(r,{...source,date}),null);
    for(const patch of [{history:false},{stage:'收復失效'},{plan:null},{plan:{...r.plan,target:r.plan.stop}},
      {plan:{...r.plan,entry:9999}},{plan:{...r.plan,stop:4.001}}]){
      assert.equal(ui.priceReference({...r,...patch},source),null);
    }
  }
});
