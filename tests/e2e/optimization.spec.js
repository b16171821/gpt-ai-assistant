import {expect,test} from '@playwright/test';
test('精簡研究只顯示台股主跌段與明確門檻，五種螢幕不溢出',async({page,request})=>{
 const d=await (await request.get('/bear/tw-wave.json')).json();const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.route('https://raw.githubusercontent.com/**',r=>r.abort());
 await page.goto('/bear/#optimization');
 await expect(page.locator('#optimization')).toContainText('台股主跌段策略績效');
 await expect(page.locator('#optimization')).toContainText(d.qualified+' 組通過完整門檻');
 await expect(page.locator('#optimization')).not.toContainText('康波');
 for(const w of [320,360,390,768,1440]){
  await page.setViewportSize({width:w,height:844});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
 }
 await page.locator('#researchNav [data-tab="study"]').click();await expect(page.locator('#archiveLink')).toBeVisible();
 await page.locator('[data-slim-tab="picks"]').click();await expect(page.locator('#picks')).toBeVisible();expect(errors).toEqual([]);
});
test('研究資料故障不展示舊版複雜研究',async({page})=>{
 await page.route('https://raw.githubusercontent.com/**',r=>r.abort());await page.route('**/bear/tw-wave.json*',r=>r.abort());
 await page.goto('/bear/#optimization');await expect(page.locator('#optimization')).toContainText('主跌段回測資料暫停');
 await page.locator('[data-slim-tab="calc"]').click();await expect(page.locator('#calc')).toBeVisible();
});
