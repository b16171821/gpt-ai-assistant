import {expect,test} from '@playwright/test';
test('百年優化獨立研究頁，台股與指數不混成勝率，舊選股不變',async({page,request})=>{
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.route('https://raw.githubusercontent.com/**',r=>r.abort());
  const tw=await (await request.get('/bear/optimization.json')).json();
  const index=await (await request.get('/bear/century.json')).json();
  await page.setViewportSize({width:320,height:840});
  await page.goto('/bear/');
  await expect(page.locator('#picks')).toBeVisible();
  await page.locator('[data-slim-tab="patterns"]').click();
  await expect(page.locator('#optimization')).toBeVisible();
  await page.locator('[data-opt-view="tw"]').click();
  await expect(page.locator('#optimization .opt-status')).toContainText(tw.qualified+' 組通過完整門檻');
  await expect(page.locator('#optimization')).toContainText('研究候選');
  await expect(page.locator('#optimization .opt-card').first().locator('.opt-metrics')).toContainText(tw.highHistorical[0].full.win.toFixed(2)+'%');
  await expect(page.locator('#picks')).toBeHidden();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
  await page.locator('#optimization .opt-card').first().locator('summary').click();
  await expect(page.locator('#optimization .opt-card').first()).toContainText('最近兩年');
  await page.locator('[data-opt-view="index"]').click();
  await expect(page.locator('#optimization')).toContainText(index.begin);
  await expect(page.locator('#optimization')).toContainText(index.end);
  await expect(page.locator('#optimization')).toContainText(index.tested+' 組模型');
  await expect(page.locator('#optimization')).toContainText('康波週期敏感度');
  await page.locator('#optPhase').selectOption('45');
  await expect(page.locator('#optPhase')).toHaveValue('45');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
  await page.locator('#researchNav [data-tab="patterns"]').click();
  await expect(page.locator('#patterns .shape-row').first()).toBeVisible();
  await page.locator('[data-slim-tab="picks"]').click();
  await expect(page.locator('#picks')).toBeVisible();
  await expect(page.locator('#optimization')).toBeHidden();
  await page.locator('[data-slim-tab="calc"]').click();
  await expect(page.locator('#calc')).toBeVisible();
  await page.locator('[data-slim-tab="watch"]').click();
  await expect(page.locator('#watch')).toBeVisible();
  expect(errors).toEqual([]);
});
test('百年研究資料故障時只顯示資料暫停，不影響台股研究與選股',async({page})=>{
  await page.route('https://raw.githubusercontent.com/**',r=>r.abort());
  await page.route('**/bear/century.json*',r=>r.abort());
  await page.goto('/bear/#optimization');
  await page.locator('[data-opt-view="tw"]').click();
  await expect(page.locator('#optimization .opt-card').first()).toBeVisible();
  await page.locator('[data-opt-view="index"]').click();
  await expect(page.locator('#optimization')).toContainText('百年指數資料讀取失敗');
  await page.locator('[data-slim-tab="picks"]').click();
  await expect(page.locator('#picks')).toBeVisible();
});

test('主跌段10%研究預設顯示，實際統計不覆蓋選股',async({page,request})=>{
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.route('https://raw.githubusercontent.com/**',r=>r.abort());
  const data=await (await request.get('/bear/deep-bear.json')).json();
  await page.goto('/bear/#optimization');
  await expect(page.locator('[data-opt-view="wave"]')).toHaveAttribute('aria-pressed','true');
  await expect(page.locator('.wave-verdict')).toContainText(data.qualified+' 組通過完整門檻');
  await expect(page.locator('.wave-count')).toContainText(data.total.toLocaleString('zh-TW'));
  await expect(page.locator('#optimization')).toContainText('最多只有 '+data.maxHitN+' 筆');
  await page.locator('#optimization details').filter({has:page.getByText('康波45／50／55年敏感度',{exact:true})}).locator('summary').click();
  await expect(page.locator('.wave-phase tbody tr')).toHaveCount(12);
  for(const width of [320,360,390,768,1440]){
    await page.setViewportSize({width,height:844});
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
  }
  await page.locator('[data-slim-tab="picks"]').click();
  await expect(page.locator('#picks')).toBeVisible();
  expect(errors).toEqual([]);
});
test('主跌段研究故障時保留台股研究和正式選股',async({page})=>{
  await page.route('https://raw.githubusercontent.com/**',r=>r.abort());
  await page.route('**/bear/deep-bear.json*',r=>r.abort());
  await page.goto('/bear/#optimization');
  await expect(page.locator('#optimization')).toContainText('主跌段回測讀取失敗');
  await page.locator('[data-opt-view="tw"]').click();
  await expect(page.locator('#optimization')).toContainText('研究候選');
  await page.locator('[data-slim-tab="picks"]').click();
  await expect(page.locator('#picks')).toBeVisible();
});
