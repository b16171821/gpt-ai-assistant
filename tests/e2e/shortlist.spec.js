import {expect,test} from '@playwright/test';
const route='**/bear/tw-wave.json*';
const cards=page=>page.locator('#picks .pick-card[data-code]');
const fits=async page=>expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
async function open(page,request){
 const d=await (await request.get('/bear/tw-wave.json')).json();
 await page.route('https://raw.githubusercontent.com/**',r=>r.abort());
 await page.setViewportSize({width:360,height:844});
 await page.goto('/bear/');
 await expect(page.locator('#pickSummary')).toContainText('型態候選');
 return d;
}
test('主跌段首頁顯示同策略歷史獲利候選，不把觀察候選當正式訊號',async({page,request})=>{
 const d=await open(page,request);
 const positive=d.rows.filter(r=>r.stats.n>=5&&r.stats.mean_ret>0);
 await expect(cards(page)).toHaveCount(positive.length);
 expect(positive.length).toBeGreaterThan(0);
 await expect(cards(page).first()).toContainText('觀察候選');
 await expect(cards(page).first()).toContainText('個股歷史平均淨報酬');
 await expect(cards(page).first()).toContainText('達標預估淨利');
 await fits(page);
 await page.locator('#pickStatus').selectOption('all');
 await expect(cards(page)).toHaveCount(d.rows.length);
 await page.locator('#pickStatus').selectOption('validated');
 await expect(cards(page)).toHaveCount(d.counts.validated);
 await page.locator('#pickStatus').selectOption('positive');
 await page.locator('#pickQuery').fill(positive[0].code);
 await expect(cards(page)).toHaveCount(1);
 await page.locator('#pickQuery').clear();
 await page.locator('#pickMin').selectOption('20');
 await expect(cards(page)).toHaveCount(positive.filter(r=>r.plan.grossTarget>=20).length);
 await page.locator('#pickMin').selectOption('15');
 await fits(page);
});
test('主跌段K線與放空試算使用同一報價、停損及目標',async({page,request})=>{
 const d=await open(page,request);const first=cards(page).first();const code=await first.getAttribute('data-code');const r=d.rows.find(x=>x.code===code);
 await first.locator('.pick-chart summary').click();await expect(first.locator('svg [data-bar]').first()).toBeVisible();await fits(page);
 await first.locator('[data-pick-calc]').click();await expect(page.locator('#calc')).toBeVisible();
 for(const k of ['entry','stop','target'])expect(Number(await page.locator('#'+k).inputValue())).toBe(r.plan[k]);
 expect(Number(await page.locator('#days').inputValue())).toBe(Math.ceil(r.plan.hold*7/5));
 await fits(page);
});
test('主跌段追蹤可跨重整保留',async({page,request})=>{
 await open(page,request);const code=await cards(page).first().getAttribute('data-code');
 await cards(page).first().locator('[data-pick-watch]').click();await page.reload();
 await page.locator('[data-slim-tab="watch"]').click();await expect(page.locator('#watch')).toContainText(code);await fits(page);
});
test('資料日期及來源故障不回退到舊版名單',async({page})=>{
 await page.route('https://raw.githubusercontent.com/**',r=>r.abort());await page.route(route,r=>r.abort());await page.goto('/bear/');
 await expect(page.locator('#pickList')).toContainText('資料暫停');await expect(cards(page)).toHaveCount(0);
});
