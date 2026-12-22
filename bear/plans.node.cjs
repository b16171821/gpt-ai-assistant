'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const plans=require('./plans.js');
const engine=require('./engine.js');
const ui=require('./action-ui.js');
const panel=require('./study-ui.js');
const etf={code:'00632R',etf:true,close:11.27,stop:10.98,target:12.12,score:1,
  lights:[false,false,false,false,true].map(pass=>({pass})),history:true};
test('00632R 區間按級距內縮，超過一檔就不符合風報比',()=>{
  const a=plans.original(etf);
  assert.deepEqual([a.plan.lo,a.plan.hi],[11.16,11.3]);
  assert.ok(engine.size({...etf,entry:11.31}).rr<2);
  assert.match(ui.render(a,true),/假設試算｜未啟動/);
  assert.doesNotMatch(ui.render(a,false),/11.16|12.12/);
  assert.equal(plans.tick(500.2),501);
  assert.equal(plans.tick(1000.1),1005);
  assert.equal(plans.tick(50.25),50.3);
});
test('未驗收研究版即使全亮也不得升級為候選',()=>{
  const r={code:'9001',close:49,history:true,ready:true};
  const plan=plans.interval({...r,stop:50.3,target:45});
  const x={market:true,flags:[true,true,true,true,true],plan};
  const s=plans.alternative(r,x,'S3',{picks:{stock:{key:'S3',qualified:false}}});
  assert.equal(s.ready,false);assert.equal(s.plan.preview,true);
  assert.match(ui.render(s,true),/假設試算/);
  assert.equal(plans.alternative(r,{...x,plan:{...plan,hi:888}},'S3',{}).plan.lo,undefined);
  assert.equal(plans.alternative(r,x,'E4',{}),null);
});
test('回測主規則、事後分析及缺檔狀態分開',()=>{
  const d=require('./decade.json');
  const html=panel.render(d);
  assert.equal((html.match(/class="bs-strategy"/g)||[]).length,14);
  assert.equal((html.match(/兩日近目標<\/th>/g)||[]).length,10);
  assert.match(panel.render({}),/待核對/);
  for(const k in d.results){
    const r=d.results[k];
    assert.equal(r.full.n,r.train.n+r.validation.n+r.test.n);
    assert.equal(r.full.n,r.audit.closed||0);
    assert.equal(r.stress_full.n,r.full.n);
    for(const t of r.examples){
      assert.ok(t.entry_date>t.signal_date&&t.entry_date<=t.exit_date);
      assert.ok(t.entry>=t.lo&&t.entry<=t.hi);
    }
  }
});
