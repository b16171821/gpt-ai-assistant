import {expect,test} from '@playwright/test';
test('策略復盤分離歷史與前瞻、淨勝率排除未進場與未結束',async({page})=>{
  const row={code:'2015',name:'豐興',side:'short',date:'2026-12-24',rule:'F',cohort:'research',lo:59,hi:61,stop:63,target:51,hold:20,signalClose:60,days:1,entry:60,entryDate:'2026-12-28',exit:51,exitDate:'2026-12-28',bars:[{date:'2026-12-28',open:60,high:61,low:50,close:51}]};
  await page.route('**/data/forward_review.json*',r=>r.fulfill({json:{version:2,asOf:'2026-12-28',sourceDates:{long:'2026-12-28',short:'2026-12-28',inverse:'2026-12-28'},archiveCoverage:{short:{eligibleDates:['2026-12-24'],datedSnapshots:['2026-12-24']}},records:[
    {...row,id:'short1',status:'TARGET',source:'archive',returnPct:15,netReturnPct:14.3,cost:{total:420,fee:180,tax:180,slippage:55,borrow:5}},
    {...row,id:'short2',code:'2016',status:'TIMEOUT',source:'archive',returnPct:0.1,netReturnPct:-0.6,cost:{total:420}},
    {...row,id:'long1',side:'long',status:'WAIT',source:'forward',entry:null,exit:null,bars:[]},
    {...row,id:'inv1',side:'inverse',status:'NO_SIGNAL',source:'forward',name:'反一',code:'00632R'}
  ]}}));
  await page.goto('/review.html');
  await expect(page.locator('#status')).toContainText('2026-12-28');
  await expect(page.locator('#metrics')).toContainText('淨勝率50.0%');
  await expect(page.locator('#metrics')).toContainText('平均淨報酬+6.85%');
  await page.locator('#source').selectOption('archive');
  await expect(page.locator('#cards .card')).toHaveCount(2);
  await page.locator('#query').fill('2015');
  await expect(page.locator('#cards .card')).toHaveCount(1);
  await expect(page.locator('#cards')).toContainText('420 元');
  await expect(page.locator('#cards')).toContainText('+14.3%');
  await page.locator('#cards summary').click();
  await expect(page.locator('#cards table')).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
});
