import {expect,test} from '@playwright/test';

const day='2026-12-23';
const sessions=[
  '0924 0929 0930 1001 1002 1005 1006 1007 1008 1012 1013 1014 1015 1016 1019',
  '1020 1021 1022 1027 1028 1029 1030 1102 1103 1104 1105 1106 1109 1110 1111',
  '1112 1113 1116 1117 1118 1119 1120 1123 1124 1125 1126 1127 1130 1201 1202',
  '1203 1204 1207 1208 1209 1210 1211 1214 1215 1216 1217 1218 1221 1222 1223'
].join(' ').split(' ').map(d=>'2026-'+d.slice(0,2)+'-'+d.slice(2));

// Same mocked D3 signals, candles and statistics as test_short_patterns.py.
// Price fields are from short_patterns.plan(signal,50,1), not live quotes.
const base={key:'D3',level:51,stop:51.5,lo:49.65,hi:50.9,entry:50,hold:7,min_rr:1,
  risk:-4.582638848652898,riskTop:-2.030434642193934};
const prices={
  43:{rr:3.4181645780964365,gain:12.570155713280636,gainTop:14.701122332265792},
  42:{rr:3.9379486461077806,gain:14.588131544096345,gainTop:16.669540799849287},
  44:{rr:2.8983805100850906,gain:10.552179882464927,gainTop:12.732703864682295},
  40:{rr:4.977516782130471,gain:18.624083205727764,gainTop:20.60637773501628},
  // Old-feed stress fixture: same function with MIN_NET relaxed only in the
  // fixture generator. Only the best entry reaches 3%, so it must be hidden.
  48.9:{lo:50.7,entry:50.7,rr:1.1141475740324056,gain:2.7077466158709576,
    gainTop:3.087453373523158,risk:-2.4303303072059657}
};
function fixture(){
  // Intentionally out of order. High-win, thin and negative-mean records
  // must never displace a qualified company or reappear via search.
  const facts=[
    ['1001',10,6,1,43],['1004',3,3,1,40],['1002',10,6,1,42],
    ['1005',10,9,-.2,40],['1003',10,7,.25,44],['1006',10,9,1,48.9]
  ];
  const rows=facts.map(([code,n,wins,mean_ret,target])=>({
    code,name:'測試'+code,market:code==='1002'?'上櫃':'上市',close:50,change:0,
    pattern:'反彈遇壓',plan:{...base,...prices[target],target},
    bars:sessions.map(date=>[date,51,52,49,50]),
    stats:{n,wins,win_rate:100*wins/n,mean_ret,stress:0,test:{n:0,wins:0,mean_ret:null,win_rate:null}},
    same:null
  }));
  return {version:1,date:day,from_date:'2016-12-23',to_date:'2026-12-22',min_net:3,
    universe:6,stocks:6,counts:{checked:6,pattern:6,enough_room:5,thin:1,not_profitable:1,shown:6},
    rows,allStocks:null,test:null};
}
async function open(page,route='/bear/',clock=day){
  await page.setViewportSize({width:360,height:800});
  await page.clock.setFixedTime(new Date(clock+'T18:16:00+08:00'));
  await page.route('https://raw.githubusercontent.com/**',r=>r.abort());
  await page.route('**/bear/report.json*',r=>r.abort());
  await page.route('**/bear/shortlist.json*',r=>r.fulfill({json:fixture(),
    headers:{'access-control-allow-origin':'*'}}));
  await page.goto(route);
  await expect(page.locator('#picks')).toBeVisible();
}
const fits=async page=>expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
const cards=page=>page.locator('#picks .pick-card[data-code]');
const codes=page=>cards(page).evaluateAll(els=>els.map(el=>el.dataset.code));

test('偏空首頁只列通過門檻的股票，勝率相同時按最低達標淨報酬排序',async({page})=>{
  await open(page);
  const query=page.locator('#picks #pickQuery');
  await expect(query).toHaveValue('');
  await expect(cards(page)).toHaveCount(3);
  expect(await codes(page)).toEqual(['1003','1002','1001']);
  const first=cards(page).first();
  for(const text of ['反彈遇壓','勝率','放空區間','目標買回','停損買回','49.65','50.90','44.00','51.50']){
    await expect(first).toContainText(text);
  }
  await expect(first).toContainText(/70(?:\.0+)?\s*%/);
  await expect(first).toContainText(/10\.55\s*%/);
  await expect(first.locator('a[href*="tw.stock.yahoo.com"]')).toHaveAttribute('href','https://tw.stock.yahoo.com/quote/1003.TW');
  await expect(cards(page).nth(1).locator('a[href*="tw.stock.yahoo.com"]')).toHaveAttribute('href','https://tw.stock.yahoo.com/quote/1002.TWO');
  await fits(page);
  for(const code of ['1004','1005','1006']){
    await query.fill(code);
    await expect(cards(page)).toHaveCount(0);
  }
  await query.fill('測試1002');
  await expect(cards(page)).toHaveCount(1);
  expect(await codes(page)).toEqual(['1002']);
  await query.clear();
  await page.locator('[data-sort-pick="gain"]').click();
  expect(await codes(page)).toEqual(['1002','1001','1003']);
  await page.locator('#pickMin').selectOption('15');
  expect(await codes(page)).toEqual([]);
  await page.locator('#pickMin').selectOption('3');
  await page.locator('[data-sort-pick="win"]').click();
  await expect(cards(page)).toHaveCount(3);
  expect(await codes(page)).toEqual(['1003','1002','1001']);
});

test('展開個股 K 線，帶入同一組型態目標、區間和停損',async({page})=>{
  await open(page,'/bear/#picks');
  const first=cards(page).first();
  const summary=first.locator('.pick-chart summary, summary.pick-chart');
  await summary.click();
  await expect(first.locator('svg[data-bar],svg [data-bar]').first()).toBeVisible();
  await expect(first.locator('svg [data-point]')).toHaveCount(0);
  await fits(page);
  await first.locator('[data-pick-calc]').click();
  await expect(page.locator('#calc')).toBeVisible();
  await expect(page.locator('#side')).toHaveValue('short');
  for(const [field,value] of [['entry',50],['stop',51.5],['target',44]]){
    expect(Number(await page.locator('#'+field).inputValue())).toBe(value);
  }
  await fits(page);
});

test('精簡名單加入追蹤可跨重整保留',async({page})=>{
  await open(page);
  await cards(page).first().locator('[data-pick-watch]').click();
  await page.reload();
  await page.locator('[data-slim-tab="watch"]').click();
  await expect(page.locator('#watch')).toBeVisible();
  await expect(page.locator('#watch')).toContainText('1003');
  await fits(page);
});

test('跨日保留歷史日期和試算身分',async({page})=>{
  await open(page,'/bear/#picks','2026-12-24');
  const block=page.locator('#picks');
  await expect(block).toContainText(/歷史|回顧/);
  await expect(block).toContainText(/2026[-/]12[-/]23/);
  await expect(cards(page)).toHaveCount(3);
  await fits(page);
});

test('未取得篩選結果時不回退到低收益或未核實的舊版',async({page})=>{
  await page.route('https://raw.githubusercontent.com/**',r=>r.abort());
  await page.route('**/bear/shortlist.json*',r=>r.abort());
  await page.goto('/bear/');
  await expect(page.locator('#pickList')).toContainText('資料暫停');
  await expect(cards(page)).toHaveCount(0);
  await expect(page.locator('#stocks')).toBeHidden();
  await expect(page.locator('#overview')).toBeHidden();
});
