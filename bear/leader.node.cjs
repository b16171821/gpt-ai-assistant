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
