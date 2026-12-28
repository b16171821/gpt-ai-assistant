'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const {render}=require('./rank-ui.js');
function metric(n=100,days=60,win_rate=60,mean_ret=-0.32){
  return {n,days,win_rate,mean_ret,wins:Math.round(n*win_rate/100),mean_net:-120,pf:.92,
    worst_ret:-5,stress:-.51,years:4,total_years:10,months:35,book_n:45,book_ret:-2,dd:3};
}
function row(key,full=metric(),other={}){
  return {key,name:'訊號'+key,side:key.startsWith('A')?'stock':'etf',
    labels:['燈一','燈二','燈三','燈四','燈五'],exit_label:'次日開盤驗價',
    train:full,validation:full,full,oot:metric(60,36),test:metric(20,12),
    annual:{2017:metric(12,7)},examples:[],qualified:false,reasons:['全期虧損','滑價測試未過'],...other};
}
const data=(...rows)=>({version:4,results:Object.fromEntries(rows.map(r=>[r.key,r]))});
const keys=html=>Array.from(html.matchAll(/data-rank-id="([^"]+)"/g),x=>x[1]);
test('全十年勝率排序，平手看筆數，無交易排最後',()=>{
  const d=data(row('A01-1',metric(10,8,80)),row('B03-1'),
    row('A03-1',metric(78,60,30,.7)),row('A02-1',metric(20,18,80,.5)),
    row('A04-2',metric(0,0,null,null)),row('A04-1',metric(5,4,0,-1)));
  const before=JSON.stringify(d);
  const html=render(d);
  assert.deepEqual(keys(html),['A02-1','A01-1','A03-1','A04-1','A04-2']);
  assert.match(html,/data-rank-period="full" aria-pressed="true"/);
  assert.match(html,/data-rank-order="win" aria-pressed="true"/);
  assert.match(html,/無已平倉交易/);
  assert.match(html,/頻率不足/);
  assert.match(html,/全期虧損/);
  assert.match(html,/滑價測試未過/);
  assert.match(html,/三倍滑價後/);
  assert.match(html,/有交易月份<strong>35</);
  assert.match(html,/4 \/ 10/);
  assert.deepEqual(keys(render(d,'etf')),['B03-1']);
  assert.deepEqual(keys(render(d,'stock','full','ret')).slice(0,2),['A03-1','A02-1']);
  assert.deepEqual(keys(render(d,'stock','full','n')).slice(0,2),['A03-1','A02-1']);
  assert.equal(JSON.stringify(d),before);
});
test('各期的筆數與進場日門檻分別套用，達標邊界納入',()=>{
  const d=data(row('A01-1'),row('A02-2',metric(99,60),{test:metric(20,11),oot:metric(60,35)}),
    row('A03-1',metric(100,59),{test:metric(19,12),oot:metric(59,36)}));
  for(const p of ['full','test','oot']){
    const html=render(d,'stock',p,'win',true);
    assert.deepEqual(keys(html),['A01-1']);
    assert.match(html,/data-rank-frequent="0" aria-pressed="true"/);
    assert.doesNotMatch(html,/data-rank-rule="A01-1"/);
    assert.match(html,/歷史研究，非當日選股訊號/);
    const etf=render(data(row("B01-1")), "etf", p, "win", true);
    assert.match(etf,/data-rank-rule="B01-1"/);
  }
  assert.match(render(data(row('A01-1',null)),'stock','full','win',true),/沒有策略達到/);
  assert.match(render(data()),/尚無可核對/);
  assert.match(render(null),/尚未核實/);
});
test('切換期間會重排，分頁保留全部資料中的正確名次',()=>{
  const d=data(...Array.from({length:15},(_,i)=>
    row('B'+String(i+1).padStart(2,'0')+'-3',metric(100,60,65-i),{test:metric(20,12,5*i)})));
  const first=render(d,'etf','test'),last=render(d,'etf','test','win',false,999);
  assert.equal(keys(first).length,12);
  assert.equal(keys(first)[0],'B15-3');
  assert.match(first,/data-rank-page="2"/);
  assert.deepEqual(keys(last),['B03-3','B02-3','B01-3']);
  assert.match(last,/class="br-index">13</);
  assert.match(last,/data-rank-page="1"/);
});
test('試算案例只連到合法代號的 Yahoo 股市，所有文字欄位需跳脫',()=>{
  const ex=symbol=>({symbol,entry_date:'2025-05-14',exit_date:'2025-05-16',lo:20,hi:21,reason:'close'});
  const d=data(row('A01-2',metric(),{name:'<script>',exit_label:'"><img>',reasons:['<input>'],
    labels:['<svg>','','','',''],examples:[ex('1101.TW'),ex('6488.TWO'),ex('x"><img>')]}),
    row('B01-3',metric(),{examples:[ex('00632R.TW')]}));
  const html=render(d);
  assert.doesNotMatch(html,/<(script|img|input|svg)>/);
  assert.match(html,/https:\/\/tw\.stock\.yahoo\.com\/quote\/1101\.TW" target="_blank" rel="noopener noreferrer"/);
  assert.match(html,/當日收盤退出/);
  assert.match(html,/quote\/6488\.TWO/);
  assert.equal((html.match(/<a href=/g)||[]).length,2);
  assert.match(render(d,'etf'),/quote\/00632R\.TW/);
  const ctx={};
  vm.runInNewContext(fs.readFileSync(require.resolve('./rank-ui.js'),'utf8'),ctx);
  assert.equal(ctx.BearRank.render(d),html);
});

test('預設排名直接顯示名次、簡名、筆數、勝率，詳細規則留在展開後',()=>{
  const html=render(data(row('A07-1R2',metric(154,61,72.72727),
    {name:'空頭旗形下破・月線下占比五日增加至少 10 個百分點',regime:'R2',policy:['兩日近目標']}),
    row('A01-3',metric(22,20,52))));
  const head=html.split('class="br-strategy"')[1].split('</summary>')[0];
  assert.match(head,/br-index">1</);
  assert.match(head,/反彈後破底/);
  assert.match(head,/月線下占比上升/);
  assert.match(head,/154/);
  assert.match(head,/72.73%/);
  assert.doesNotMatch(head,/br-stats|獲利因子|筆數不足|三倍滑價|規則與回測/);
  assert.match(html,/id="rankTools" hidden/);
  assert.match(html,/樣本少/);
});
