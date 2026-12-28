const test=require('node:test'),assert=require('node:assert/strict');
const {price,quote,match,pool}=require('./leader.js');
const labels=['a','b','c','d','e'],policy=['兩日近目標',-1.5,1.5,3.5,1.8,2];
test('Yahoo links use the actual exchange or stay hidden',()=>{
  assert.equal(quote({code:'00632R'}),'https://tw.stock.yahoo.com/quote/00632R.TW');
  assert.equal(quote({market:'上市',code:'1101'}),'https://tw.stock.yahoo.com/quote/1101.TW');
  assert.equal(quote({market:'上櫃',code:'6488'}),'https://tw.stock.yahoo.com/quote/6488.TWO');
  assert.equal(quote({code:'1234'}),'');
  assert.equal(quote({code:'11/1',market:'上市'}),'');
});
test('brackets follow next open, direction and ticks',()=>{
  const s=price(policy,44.1,false,44.1);
  assert.deepEqual([s.stop,s.target,s.hold,s.enabled],[45.65,43.3,2,false]);
  const e=price(['反一',-1,1,2,1.15,2],11.27,true,11.23);
  assert.deepEqual([e.lo,e.hi,e.stop,e.target],[11.16,11.38,11,11.36]);
  assert.equal(price(policy,-3,false),null);
});
test('prefer the fullest pattern and break ties on historical win rate, never activate',()=>{
  const stock={history:true,close:44.1};
  const row=(key,n,win_rate)=>({key,labels,policy,full:{n,days:n,win_rate},side:'stock'});
  const list=pool({results:[row('A02-1',200,48),row('A03-1',9,90),row('A01-1',100,49)]},'stock');
  const choose=bits=>match(stock,bits,list,true);
  assert.equal(choose({A01:31,A02:31,A03:31}).rank.key,'A01-1');
  const pick=choose({A01:15,A02:31,A03:31});
  assert.equal(pick.ready,false);
  assert.equal(pick.rank.key,'A02-1');
  assert.equal(choose({A03:31}),null);
  assert.equal(choose({A01:32}),null);
  assert.equal(match({...stock,history:false},{A01:31},list,true),null);
});
test('兩端與中間價分別依跳動單位重算，費用按實際張數或明示的一張理論值',()=>{
  const {edges,outcome}=require('./leader.js'),ui=require('./action-ui.js');
  const asOf={date:'2026-12-23',now:Date.parse('2026-12-23T11:00Z'),current:true,verified:true};
  for(const [etf,code,close,key,policy,expected] of [
    [false,'1319',76.10,'A12-1',['兩日',-1.5,1.5,3.5,1.8,2],[[75,73.6,77.7,'1.02','-4.46'],[76.1,74.7,78.8,'0.99','-4.40'],[77.2,75.8,80,'0.97','-4.48']]],
    [true,'00632R',11.70,'B01-1',['兩日',-1,1,2,1.15,2],[[11.59,11.73,11.35,'0.72','-2.55'],[11.70,11.84,11.46,'0.71','-2.53'],[11.81,11.95,11.57,'0.70','-2.51']]]
  ]){
    const row=match({etf,code,close,history:true},{[key.split('-')[0]]:31},[{key,policy,labels,side:etf?'etf':'stock'}],false);
    const ref=ui.priceReference(row,asOf),rows=edges(ref,row);
    assert.deepEqual(rows.map(x=>[x.entry,x.target,x.stop,x.gain.toFixed(2),x.loss.toFixed(2)]),expected);
    for(const x of rows){assert.ok(x.grossGain>x.gain);assert.ok(x.grossLoss>x.loss);assert.equal(x.lots,etf?8:0);}
    const html=ui.edgeTable(ref,rows),text=ui.edgeSummary(ref,rows);
    assert.match(html,/最低價/);assert.match(html,/最高價/);
    assert.match(text,/最低價.*\+.*%.*-.+%/);assert.match(text,/最高價.*\+.*%.*-.+%/);
    if(!etf)assert.match(html,/僅按一張/);
    assert.equal(edges(null,row),null);
    assert.equal(edges(ref,{...row,history:false}),null);
    assert.equal(edges(ref,{...row,plan:{...row.plan,lo:100000}}),null);
  }
  assert.equal(outcome({entry:10,stop:9,target:8,etf:true}),null);
  assert.ok(outcome({entry:12,target:12.01,stop:11,etf:true}).gain<0);
});

test('ETF autoplay rejects loss-making or unvalidated historical strategies',()=>{
  const {inverseEligible}=require('./leader.js');
  const x={n:110,days:110,mean_ret:.4,stress:.2,pf:1.3,book_ret:1};
  const row={key:'B01-1',name:'ETF',side:'etf',labels,policy,qualified:true,
    full:x,train:x,validation:x,test:x,oot:x};
  const r={history:true,etf:true,close:11.7};
  assert.equal(inverseEligible(row),true);
  for(const bad of [{qualified:false},{test:{...x,mean_ret:-.1}},{full:{...x,stress:-.1}},{full:{...x,n:99}}]){
    assert.equal(match(r,{B01:31},[{...row,...bad}],true),null);
    assert.equal(match(r,{B01:31},[{...row,...bad}],false).ready,false);
  }
  assert.equal(match(r,{B01:31},[row],true).ready,false);
});
