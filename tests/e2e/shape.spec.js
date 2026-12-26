import {expect,test} from '@playwright/test';
import Bear from '../../bear/engine.js';

const day='2026-12-23';
const cases=[
  {side:'stock',code:'1319',plan:{key:'M3',entry:40,lo:39.90,hi:40.10,level:40.20,target:34,stop:40.85,hold:10},
    net:[['+13.97%','-3.23%'],['+14.18%','-2.98%'],['+14.39%','-2.72%']]},
  {side:'etf',code:'00632R',plan:{key:'I1',entry:12,lo:11.95,hi:12.02,level:11.94,target:13.50,stop:11.80,hold:5},
    net:[['+12.45%','-1.74%'],['+11.98%','-2.15%'],['+11.79%','-2.31%']]}
];

function report(){
  const stock={code:'1319',name:'東陽',market:'上市',close:40,history:true,liquid:true,
    lights:Array.from({length:5},()=>({pass:false,detail:'測試'})),stage:'待核',score:0,ready:false};
  const shapes={};
  for(const {code,plan,side} of cases){
    const {rr}=Bear.size({...plan,etf:side==='etf'});
    shapes[code]=[{...plan,rr:Number(rr.toFixed(3))}];
  }
  return {version:2,date:day,market:{ready:true,weak:true,close:36060,ma5:36100,ma20:36579},
    rows:[stock],etf:{...stock,code:'00632R',name:'反一',market:'ETF',etf:true,close:12},
    stats:{total:1,liquid:1,checked:1,normal:1},experiments:{asOf:day,stocks:{'1319':{}},etf:{},
      patterns:{'1319':{A01:0},'00632R':{B01:0}},shapeVersion:1,shapes}};
}

test('型態學手機版依勝率排序，三種進場價共用型態目標和停損，分別重算淨損益',async({page,request})=>{
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.setViewportSize({width:360,height:800});
  await page.clock.setFixedTime(new Date('2026-12-23T18:16:00+08:00'));
  const json=report();
  // Register last so the same fixture covers both raw GitHub and local Pages.
  await page.route('https://raw.githubusercontent.com/**',r=>r.abort());
  await page.route('**/bear/report.json*',r=>r.fulfill({json,headers:{'access-control-allow-origin':'*'}}));
  const study=await request.get('/bear/shapes.json');
  expect(study.ok()).toBe(true);
  const {results}=await study.json();
  const fits=async()=>expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
  await page.goto('/bear/?view=classic#patterns');
  const panel=page.locator('#patterns');
  for(const {side,code,plan,net} of cases){
    await panel.locator('[data-pattern-side="'+side+'"]').click();
    const rows=panel.locator('.shape-row[data-rule]');
    const scores=Object.values(results).filter(x=>x.side===side).map(x=>x.full.win_rate??-1);
    await expect(rows).toHaveCount(scores.length);
    const keys=await rows.evaluateAll(els=>els.map(el=>el.dataset.rule));
    expect(new Set(keys).size).toBe(scores.length);
    expect(keys.map(k=>results[k].full.win_rate??-1)).toEqual(scores.sort((a,b)=>b-a));
    const card=panel.locator('.shape-hit');
    await expect(card).toHaveCount(1);
    await expect(card).toContainText(code);
    const table=card.locator('.price-grid-table');
    const edges=[['lo',plan.lo],['mid',plan.entry],['hi',plan.hi]];
    for(const [i,[key,price]] of edges.entries()){
      const row=table.locator('[data-edge="'+key+'"]');
      await expect(row).toBeVisible();
      for(const text of [price.toFixed(2),plan.target.toFixed(2),plan.stop.toFixed(2),...net[i]]){
        await expect(row).toContainText(text);
      }
    }
    await fits();
    await card.locator('button[data-shape-calc]').click();
    await expect(page.locator('#entryEdges')).toBeVisible();
    await expect(page.locator('#side')).toHaveValue(side==='stock'?'short':'etf');
    expect(Number(await page.locator('#entry').inputValue())).toBe(plan.entry);
    for(const [i,[key,price]] of edges.entries()){
      await page.locator('#entryEdges [data-fill-edge="'+key+'"]').click();
      for(const [field,v] of Object.entries({entry:price,stop:plan.stop,target:plan.target})){
        expect(Number(await page.locator('#'+field).inputValue())).toBe(v);
      }
      for(const text of ['只作試算',...net[i]])await expect(page.locator('#result')).toContainText(text);
      await fits();
    }
    await page.locator('[data-slim-tab="patterns"]').click();
    await page.locator('#researchNav [data-tab="patterns"]').click();
  }
  expect(errors).toEqual([]);
});

import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import BearChart from '../../bear/shape-chart.js';

const archive=async path=>JSON.parse(await readFile(process.cwd()+'/bear/'+path,'utf8'));

test('十一組型態逐頁核對原始成交、K 線買賣點與十年回測統計',async()=>{
  test.setTimeout(60_000);
  const {charts,pageSize,results}=await archive('shapes.json');
  assert.equal(charts,1);
  assert.equal(pageSize,20);
  assert.deepEqual(Object.keys(results).sort(),['I1','I2','I3','I4','I5','I6','M1','M2','M3','M4','M5']);
  for(const [key,row] of Object.entries(results)){
    const {recordCount,full}=row;
    const etf=row.side==='etf';
    assert.equal(row.key,key);
    assert.equal(row.side,key.startsWith('I')?'etf':'stock');
    assert.ok(Number.isSafeInteger(recordCount)&&recordCount>=0,key);
    assert.equal(recordCount,full.n,key);
    const seen=new Set();
    let wins=0,netReturn=0;
    for(let p=0;p<Math.ceil(recordCount/pageSize);p++){
      const filename='shape-bars/'+key+'-'+p+'.json';
      const chunk=await archive(filename);
      assert.equal(chunk.key,key,filename);
      assert.equal(chunk.total,recordCount,filename);
      assert.equal(chunk.offset,p*pageSize,filename);
      assert.equal(chunk.trades.length,Math.min(pageSize,recordCount-chunk.offset),filename);
      for(const t of chunk.trades){
        const id=filename+' '+t.symbol+' '+t.entry_date+' '+t.reason;
        const identity=t.symbol+' '+t.entry_date;
        assert.ok(!seen.has(identity),id);
        seen.add(identity);
        assert.ok(t.before.length>0&&t.after.length>0,id);
        assert.equal(t.before.at(-1)[0],t.signal_date,id);
        assert.equal(t.after[0][0],t.entry_date,id);
        assert.equal(t.after.at(-1)[0],t.exit_date,id);
        assert.ok(t.signal_date<t.entry_date&&t.entry_date<=t.exit_date,id);
        const bars=[...t.before,...t.after];
        const chart=BearChart.render(bars,t,etf);
        // Same-session stops have two fills on one candle. A favourable gap
        // is credited at the target even if the whole bar lies beyond it.
        assert.ok(chart.includes('data-point="entry"')&&chart.includes('data-point="exit"'),id);
        assert.equal((chart.match(/data-bar="/g)||[]).length,bars.length,id);
        if(!t.actions){
          const open=t.after.at(-1)[1];
          const expected=['target','gap_target'].includes(t.reason)?t.target:
            t.reason==='stop'?t.stop:open;
          assert.ok(Math.abs(t.exit-expected)<.00011,id);
          if(t.reason==='gap_stop')assert.ok(etf?open<=t.stop+.0001:open>=t.stop-.0001,id);
        }
        assert.ok(Number.isFinite(t.net)&&Number.isFinite(t.ret)&&t.lots>0,id);
        assert.ok(Math.abs(t.ret-100*t.net/(t.entry*t.lots*1000))<.0001,id);
        wins+=Number(t.net>0);
        netReturn+=t.ret;
      }
    }
    assert.equal(seen.size,full.n,key);
    assert.equal(wins,full.wins,key);
    if(seen.size){
      // Both the records and aggregate are stored to five decimal places.
      assert.ok(Math.abs(100*wins/seen.size-full.win_rate)<.000011,key);
      assert.ok(Math.abs(netReturn/seen.size-full.mean_ret)<.000011,key);
    }else{
      assert.equal(full.win_rate,null,key);
      assert.equal(full.mean_ret,null,key);
    }
  }
  assert.ok(results.M5.recordCount>=2,'M5 回放至少需兩筆實際存檔');
});

test('型態回放可隱藏與重看交易點，再換到下一筆',async({page})=>{
  const {trades}=await archive('shape-bars/M5-0.json');
  await page.route('https://raw.githubusercontent.com/**',r=>r.abort());
  await page.goto('/bear/?view=classic#patterns');
  const panel=page.locator('#shapeReplay');
  const svg=panel.locator('svg');
  const entry=svg.locator('[data-point="entry"]');
  await expect(entry).toBeVisible();
  await expect(svg).toHaveAttribute('aria-label',new RegExp(trades[0].entry_date));
  await panel.locator('[data-reveal]').click();
  await expect(svg).toBeVisible();
  await expect(panel.locator('[data-point]')).toHaveCount(0);
  await panel.locator('[data-reveal]').click();
  await expect(entry).toBeVisible();
  await expect(svg.locator('[data-point="exit"]')).toBeVisible();
  await panel.locator('[data-step="1"]').click();
  await expect(entry).toBeVisible();
  await expect(svg).toHaveAttribute('aria-label',new RegExp(trades[1].entry_date));
  await expect(svg).toHaveAttribute('aria-label',new RegExp(trades[1].exit_date));
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
});

test('同一收盤日的兩份快照，保留含真實開高低收的版本',async({page})=>{
  await page.clock.setFixedTime(new Date('2026-12-23T18:16:00+08:00'));
  const old=report(),fresh=report();
  delete old.experiments.shapeVersion;
  delete old.experiments.shapes;
  fresh.experiments.shapeCharts={'1319':[['2026-12-22',41.5,42,40.5,41],[day,41,41.1,39.8,40]]};
  const remote='https://raw.githubusercontent.com/';
  for(const sameOrigin of [true,false]){
    await page.route('**/bear/report.json*',r=>r.fulfill({json:r.request().url().startsWith(remote)===sameOrigin?old:fresh,
        headers:{'access-control-allow-origin':'*'}}));
    await page.goto('/bear/#patterns');
    await page.locator('#patterns [data-pattern-side="stock"]').click();
    const chart=page.locator('#patterns .shape-hit .shape-pic svg');
    await expect(chart).toBeVisible();
    await expect(chart.locator('[data-bar]')).toHaveCount(2);
    await expect(chart.locator('[data-point]')).toHaveCount(0);
    await expect(page.locator('#patterns .shape-hit .spark')).toHaveCount(0);
    await page.unroute('**/bear/report.json*');
  }
});

