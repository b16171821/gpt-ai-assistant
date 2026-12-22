const test=require('node:test');
const assert=require('node:assert/strict');
const {market,inverse,tradeWindow,build}=require('./model.js');
const day=i=>new Date(Date.UTC(2026,0,5+i+2*Math.floor(i/5))).toISOString().slice(0,10);
function feed(){
  const tw50=Array.from({length:26},(_,i)=>({date:day(i),close:i<23?122-i:[98,99,98][i-23]}));
  const etf=tw50.map(({date},i)=>({date,open:10,close:i===25?11:10,high:11,low:9,volume:5e6}));
  return {tw50,etf,date:day(25)};
}
test('只有台北當日收盤後可評估，隔日、週末、盤中皆關閉',()=>{
  for(const [t,expected] of [['2026-12-22T05:00Z',false],['2026-12-22T06:30Z',true],['2026-12-22T16:00Z',false]]) {
    assert.equal(tradeWindow('2026-12-22',new Date(t)),expected);
  }
  assert.equal(tradeWindow('2026-12-20',new Date('2026-12-20T09:00Z')),false);
});
test('指數確認、反一用自身 K 棒評估，翌日價尚未確認',()=>{
  const {tw50,etf,date}=feed();
  assert.ok(market(tw50,date).weak);
  const r=inverse(tw50,etf,date);
  assert.equal(r.score,5);
  assert.equal(r.stage,'等次日驗價');
  assert.ok(r.stop<r.close && r.close<r.target);
  etf.at(-1).high=etf.at(-1).low=etf.at(-1).open=11;
  assert.equal(inverse(tw50,etf,date).ready,false);
  tw50.at(-1).close=150;
  assert.equal(market(tw50,date).weak,false);
});
test('失去日期對齊、價格異常和過度下跌都不通過',()=>{
  const {tw50,etf,date}=feed();
  assert.equal(inverse(tw50.slice(1),etf,date),null);
  tw50.at(-1).close=93;
  assert.equal(inverse(tw50,etf,date).ready,false);
  etf[10].date=day(9);
  assert.equal(inverse(tw50,etf,date),null);
  etf[10].date=day(10); etf[10].volume=0;
  assert.equal(inverse(tw50,etf,date),null);
});
test('多方 STOP 不能解鎖，日期不一致的日線和風險名單不得混合',()=>{
  const q=feed(), date=q.date;
  const meta={strategySystem:'apo-five-lights-1.0',strategyAsOfDate:date,officialDataDate:date,
    totalAnalyzed:1,freshnessStatus:'COMPLETE',marketRegime:'STOP'};
  const stocks=[{date,...meta,code:'9999',close:10,volume:2e6,dataFresh:true,priceVerified:true}];
  const r=build({meta,stocks},{...q,date:day(24)});
  assert.equal(r.market.ready,false);assert.equal(r.rows[0].ready,false);assert.equal(r.etf,null);
  assert.equal(r.rows[0].lights[3].pass,null);
  stocks[0].date=day(23);
  assert.throws(()=>build({meta,stocks},q));
  assert.throws(()=>build({meta,stocks:[]},q));
});
