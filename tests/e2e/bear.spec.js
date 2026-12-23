import {expect,test} from '@playwright/test';

test('空方獨立頁面、試算、追蹤與降級均可操作',async({page})=>{
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('https://raw.githubusercontent.com/**',r=>r.abort());
  await page.route('**/bear/report.json*',r=>r.abort());
  await page.goto('/index.html');
  await page.locator('a[href="bear/"]').click();
  await expect(page.locator('#picks')).toBeVisible();
  await page.locator('a[href="?view=classic#stocks"]').click();
  await expect(page.locator('#list')).toContainText('只顯示前兩燈');
  await expect(page.locator('#overview')).toContainText('日 K 核實 0 檔');
  const row=page.locator('#list .card').first();
  const code=await row.locator('.ticker').innerText();
  await page.locator('#query').fill(code);
  await expect(page.locator('#list .card')).toHaveCount(1);
  await row.locator('summary').click();
  await expect(row.locator('.rule')).toHaveCount(5);
  await row.locator('[data-action="watch"]').click();
  await page.reload();
  await expect(page.locator('#list')).toContainText('只顯示前兩燈');
  await page.locator('[data-tab="watch"]').click();
  await expect(page.locator('#saved')).toContainText(code);
  await page.locator('#saved [data-action="watch"]').click();
  await expect(page.locator('#saved')).toContainText('還沒有');
  await page.locator('[data-tab="calc"]').click();
  await expect(page.locator('#result')).toContainText('1 張');
  await page.locator('#stop').fill('45');
  await expect(page.locator('#result')).toContainText('確認數字');
  await page.locator('#side').selectOption('etf');
  await expect(page.locator('#entry')).toHaveValue('12');
  await expect(page.locator('#days')).toBeHidden();
  await page.locator('#capital').fill('999');
  await expect(page.locator('#result')).toContainText('不足一張');
  await page.locator('[data-tab="inverse"]').click();
  await expect(page.locator('#inverse')).toContainText('反一資料暫停');
  await page.locator('#guide summary').click();
  await page.locator('[data-diagram="1"]').click();
  await expect(page.locator('#diagram')).toContainText('兩峰');
  await page.locator('[data-diagram="2"]').click();
  await expect(page.locator('#diagram')).toContainText('失效');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
  expect(errors).toEqual([]);
});

test('十年回測、反一區間、研究組、操作卡與跨日保護',async({page})=>{
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.clock.setFixedTime(new Date('2026-12-22T13:25:00Z'));
  await page.route('https://raw.githubusercontent.com/**',r=>r.abort());
  const lights=[false,false,false,false,true].map(pass=>({pass,detail:'條件'}));
  const testRow={code:'9001',name:'測試股票',close:49,stage:'待核',history:true,liquid:true,score:1,lights,ready:false};
  const etf={...testRow,code:'00632R',name:'反一',etf:true,close:11.27,stop:10.98,target:12.12,rr:2.306};
  const facts={flags:[true,true,true,false,true],market:true,plan:{lo:11.16,hi:11.30,stop:10.98,target:12.12,hold:5,rr:2.306}};
  const fake={version:2,date:'2026-12-22',market:{ready:true,weak:false,close:36060,ma5:35810,ma20:36579},rows:[testRow],etf,
    stats:{total:1,liquid:1,checked:1,normal:1},experiments:{asOf:'2026-12-22',stocks:{'9001':{S3:{...facts,flags:[true,true,true,false,false],plan:null}}},etf:{E1:facts}}};
  await page.route('**/bear/report.json*',r=>r.fulfill({json:fake}));
  await page.goto('/bear/#study');
  await expect(page.locator('#study .bs-strategy')).toHaveCount(14);
  await page.locator('.bs-explore summary').click();
  await expect(page.locator('.bs-explore tbody tr')).toHaveCount(20);
  await page.locator('.bs-strategy').first().locator('summary').first().click();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
  await page.locator('[data-tab="inverse"]').click();
  await expect(page.locator('#inverse .ba-preview')).toContainText('11.16～11.30');
  await expect(page.locator('#inverse .ba-preview')).toContainText('10.98');
  await expect(page.locator('#inverse .ba-preview')).toContainText('12.12');
  await page.locator('#inverse [data-action="calc"]').click();
  await expect(page.locator('#entry')).toHaveValue('11.27');
  await page.locator('#entry').fill('11.31');
  await expect(page.locator('#result')).toContainText('開盤超出區間');
  await page.locator('[data-tab="stocks"]').click();
  await expect(page.locator('#ruleS')).toHaveValue('S3');
  await page.locator('#ruleS').selectOption('S0');
  await expect(page.locator('#list')).toContainText('測試股票');
  await page.locator('#lesson summary').click();
  await page.locator('[data-demo="short"]').click();
  await expect(page.locator('#stop')).toHaveValue('50.3');
  await page.clock.setFixedTime(new Date('2026-12-23T02:00:00Z'));
  await page.goto('/bear/index.html#inverse');
  await expect(page.locator('#overview')).toContainText('歷史快照');
  await expect(page.locator('#inverse .ba-prices')).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('手機勝率榜、當日五燈、Yahoo 市場代碼與模擬價位',async({page})=>{
  await page.setViewportSize({width:390,height:844});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.clock.setFixedTime(new Date('2026-12-22T13:25:00Z'));
  await page.route('https://raw.githubusercontent.com/**',r=>r.abort());
  const lights=[false,false,false,false,true].map(pass=>({pass,detail:'條件'}));
  const s={code:'1101',market:'上市',name:'測試甲',close:44.1,stage:'待核',history:true,liquid:true,score:1,lights,ready:false};
  const etf={...s,code:'00632R',name:'反一',etf:true,close:11.27};
  const json={version:2,date:'2026-12-22',market:{ready:true,weak:false,close:36060,ma5:35810,ma20:36579},
    rows:[{...s,code:'6488',market:'上櫃',name:'測試乙'},s],etf,stats:{total:2,liquid:2,checked:2,normal:2},
    experiments:{asOf:'2026-12-22',stocks:{'1101':{},'6488':{}},etf:{},
      patterns:{'1101':{A01:0,A07:31},'6488':{A01:0,A02:31},'00632R':{B01:0,B08:31}}}};
  await page.route('**/bear/report.json*',r=>r.fulfill({json}));
  await page.goto('/bear/#rank');
  const first=page.locator('.br-strategy').first();
  await expect(first).toHaveAttribute('data-rank-id','A07-1R2');
  await expect(page.locator('#overview')).toBeHidden();
  await expect(page.locator('#studyHint')).toBeHidden();
  await expect(page.locator('#rankTools')).toBeHidden();
  await expect(first.locator('.br-rate')).toHaveText('72.73%');
  await expect(first.locator('.br-count')).toHaveText('154');
  await expect(first.locator('.br-net')).toBeVisible();
  await expect(first.locator('.br-net')).toContainText('-0.01%');
  await expect(first.locator('.br-outcome')).toBeHidden();
  await expect(first.locator('.br-stats').first()).toBeHidden();
  const rates=async()=>page.locator('.br-head .br-rate').evaluateAll(els=>els.map(el=>parseFloat(el.textContent)));
  const sorted=await rates();
  expect(sorted).toEqual([...sorted].sort((a,b)=>b-a));
  await page.locator('[data-rank-side="etf"]').click();
  await expect(first.locator('.br-rate')).toHaveText('53.03%');
  await expect(first.locator('.br-count')).toContainText('樣本少');
  await page.locator('[data-rank-side="stock"]').click();
  await page.locator('[data-rank-tools]').click();
  await page.locator('[data-rank-scope="main"]').click();
  await expect(first).toHaveAttribute('data-rank-id','A07-1');
  await expect(page.locator('#ruleS')).toHaveValue('mixS');
  await page.locator('[data-rank-scope="pivot"]').click();
  await expect(page.locator('#gap')).toContainText('加測 24 組');
  await expect(first).toHaveAttribute('data-rank-id',/^B1[3-8]-[1-4]P$/);
  await page.locator('[data-rank-side="stock"]').click();
  await page.locator('[data-rank-scope="regime"]').click();
  await expect(first).toHaveAttribute('data-rank-id','A07-1R2');
  await page.locator('[data-rank-scope="main"]').click();
  await page.locator('[data-rank-side="etf"]').click();
  await expect(first).toHaveAttribute('data-rank-id','B08-1');
  await page.locator('[data-rank-tools]').click();
  await expect(page.locator('#rankTools')).toBeHidden();
  await first.locator('summary').first().click();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
  await page.locator('[data-rank-rule="B08-1"]').click();
  await expect(page.locator('#ruleE')).toHaveValue('B08-1');
  await expect(page.locator('#inverse a.priceLink')).toHaveAttribute('href','https://tw.stock.yahoo.com/quote/00632R.TW');
  await expect(page.locator('#inverse .ba-preview')).toContainText('11.16～11.38');
  await page.locator('[data-tab="stocks"]').click();
  const a=page.locator('#list .card');
  await expect(a).toHaveCount(2);
  await expect(a.first().locator('.ticker')).toContainText('1101');
  await expect(a.first().locator('a.priceLink')).toHaveAttribute('href','https://tw.stock.yahoo.com/quote/1101.TW');
  await expect(a.last().locator('a.priceLink')).toHaveAttribute('href','https://tw.stock.yahoo.com/quote/6488.TWO');
  await a.first().locator('[data-action="calc"]').click();
  await expect(page.locator('#stop')).toHaveValue('45.65');
  await page.locator('#entry').fill('44');
  await expect(page.locator('#stop')).toHaveValue('45.55');
  await page.locator('#entry').fill('50');
  await expect(page.locator('#result')).toContainText('開盤超出區間');
  expect(errors).toEqual([]);
});

test('手機跨日保留有日期的放空與反一歷史試算，不能當成當日訊號',async({page})=>{
  await page.setViewportSize({width:360,height:800});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.clock.setFixedTime(new Date('2026-12-23T18:16:00+08:00'));
  await page.route('https://raw.githubusercontent.com/**',r=>r.abort());
  const lights=[false,false,false,false,true].map(pass=>({pass,detail:'條件'}));
  const stock={code:'1319',name:'東陽',market:'上市',close:77.6,stage:'待核',history:true,liquid:true,score:1,lights,ready:false};
  const date='2026-12-22';
  const json={version:2,date,market:{ready:true,weak:false,close:36060,ma5:35810,ma20:36579},rows:[stock],
    etf:{...stock,code:'00632R',market:'ETF',name:'反一',etf:true,close:11.27},
    stats:{total:1,liquid:1,checked:1,normal:1},experiments:{asOf:date,stocks:{'1319':{}},etf:{},
      patterns:{'1319':{A01:0,A02:31},'00632R':{B01:31}}}};
  await page.route('**/bear/report.json*',r=>r.fulfill({json}));
  const cases=[
    {tab:'stocks',selector:'#list',labels:['參考放空價','目標買回價','停損買回價'],prices:['77.60','76.50～78.70','76.20','80.40'],
      edges:[
        {key:'lo',label:'最低',entry:'76.50',target:'75.10',stop:'79.20',gain:'+0.98%',loss:'-4.39%'},
        {key:'hi',label:'最高',entry:'78.70',target:'77.20',stop:'81.50',gain:'+1.06%',loss:'-4.41%'}
      ]},
    {tab:'inverse',selector:'#inverse',labels:['參考買入價','目標賣出價','停損賣出價'],prices:['11.27','11.16～11.38','11.40','11.04'],
      edges:[
        {key:'lo',label:'最低',entry:'11.16',target:'11.29',stop:'10.93',gain:'+0.68%',loss:'-2.54%'},
        {key:'hi',label:'最高',entry:'11.38',target:'11.52',stop:'11.15',gain:'+0.74%',loss:'-2.50%'}
      ]}
  ];
  await page.goto('/bear/?view=classic#stocks');
  await expect(page.locator('#overview')).toContainText('歷史快照');
  for(const {tab,selector,labels,prices,edges} of cases){
    await page.locator('[data-tab="'+tab+'"]').click();
    const row=page.locator(selector+' .card');
    const history=row.locator('.price-reference');
    await expect(history).toBeVisible();
    for(const text of ['歷史試算',date,...labels,...prices])await expect(history).toContainText(text);
    for(const {key,label,entry,target,stop,gain,loss} of edges){
      const edge=history.locator('[data-edge="'+key+'"]');
      await expect(edge).toBeVisible();
      for(const text of [label,entry,target,stop,gain,loss])await expect(edge).toContainText(text);
    }
    await expect(row.locator('.ba-prices,.ba-plan')).toHaveCount(0);
    await expect(row).not.toContainText('模擬候選');
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
    await row.locator('[data-action="calc"]').click();
    await expect(page.locator('#origin')).toContainText('歷史試算');
    await expect(page.locator('#origin')).toContainText(date);
    await expect(page.locator('#result')).toContainText('只作試算');
    for(const [field,index] of [['entry',0],['target',2],['stop',3]]){
      expect(Number(await page.locator('#'+field).inputValue())).toBe(Number(prices[index]));
    }
    for(const {key,entry,target,stop,gain,loss} of edges){
      await page.locator('#calc [data-fill-edge="'+key+'"]').click();
      for(const [field,value] of Object.entries({entry,target,stop})){
        expect(Number(await page.locator('#'+field).inputValue())).toBe(Number(value));
      }
      for(const text of ['只作試算',gain,loss])await expect(page.locator('#result')).toContainText(text);
      expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
    }
  }
  await page.clock.setFixedTime(new Date('2026-12-22T18:16:00+08:00'));
  await page.goto('/bear/index.html?view=classic#stocks');
  for(const {tab,selector,prices} of cases){
    await page.locator('[data-tab="'+tab+'"]').click();
    const preview=page.locator(selector+' .card .ba-preview');
    await expect(preview).toBeVisible();
    for(const text of prices)await expect(preview).toContainText(text);
    await expect(preview).not.toContainText('歷史試算');
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
  }
  expect(errors).toEqual([]);
});
