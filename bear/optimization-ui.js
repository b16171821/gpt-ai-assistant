/* Only current Taiwan daily OHLC research; retired analyses remain archived. */
const OptimizationView=(()=>{
 let data=null,busy=null;
 const root=()=>document.getElementById('optimization');
 const n=v=>Number.isFinite(v)?v.toLocaleString('zh-TW'):'—';
 const pct=v=>Number.isFinite(v)?v.toFixed(2)+'%':'—';
 const net=v=>Number.isFinite(v)?(v>0?'+':'')+pct(v):'—';
 const table=rows=>'<table class="opt-table"><thead><tr><th>型態與目標</th><th>筆數</th><th>勝率</th><th>平均淨報酬</th></tr></thead><tbody>'+rows.map(r=>'<tr><td>'+esc(r.name)+' '+r.target+'%<small> / '+r.hold+'日</small></td><td>'+n(r.full.n)+'</td><td>'+pct(r.full.win_rate)+'</td><td class="'+(r.full.mean_ret>0?'opt-pos':'opt-neg')+'">'+net(r.full.mean_ret)+'</td></tr>').join('')+'</tbody></table>';
 function paint(){
  if(!data){root().innerHTML='<div class="pick-empty">主跌段回測資料暫停。</div>';return;}
  const d=data;
  root().innerHTML='<div class="opt-head"><h2>台股主跌段策略績效</h2><p>'+esc(d.from_date)+' ～ '+esc(d.date)+' · '+n(d.counts.checked)+'檔個股</p></div><div class="opt-status"><strong>'+n(d.qualified)+' 組通過完整門檻</strong><p>要求勝率≥60%、平均淨報酬≥10%、至少100筆。未通過只列觀察候選。</p></div><div class="opt-metrics"><div><small>模型</small><b>'+n(d.models)+'</b></div><div><small>日K觀測</small><b>'+n(d.observations)+'</b></div><div><small>型態候選</small><b>'+n(d.rows.length)+'</b></div></div><h3 class="opt-sub">訓練與驗證期優先模型</h3>'+table(d.research)+'<details><summary>各模型驗證與測試績效</summary>'+d.research.map(r=>'<article class="opt-card"><h3>'+esc(r.name)+'｜'+r.target+'% / '+r.hold+'日</h3><p>停損 '+r.stop+'% · '+(r.env?'月季線空頭排列':'不另限制均線')+' · '+(r.qualified?'通過':'未通過')+'</p><p>訓練 '+n(r.train.n)+'筆 / '+pct(r.train.win_rate)+' / '+net(r.train.mean_ret)+'</p><p>驗證 '+n(r.validation.n)+'筆 / '+pct(r.validation.win_rate)+' / '+net(r.validation.mean_ret)+'</p><p>測試 '+n(r.test.n)+'筆 / '+pct(r.test.win_rate)+' / '+net(r.test.mean_ret)+'</p></article>').join('')+'</details><details><summary>資料、成本與下載</summary><p>當前流動性股票池 '+d.universe+' 檔，實際核對 '+d.counts.checked+' 檔，具研究起點以前資料 '+d.counts.fullTenYear+' 檔。非完整歷史上市母體，可能有存活者偏差。個股日開高低收、股息及公司行動資料；已核對並修補 '+n(d.counts.repairs??0)+' 筆官方行情；仍有 '+n(d.counts.missingBars??0)+' 筆未通過資料驗證，不進行交易模擬。實際券源、價格限制與成本須另核。</p><p>毛目標15–40%、停損4–8%、持有20–60日。次日開盤在區間才假設成交，同日觸及停損與目標以停損優先；計入手續費、稅、滑價、券費及已知股息。訓練至2022、驗證2023–2024、測試2025起；期內非前瞻盲測。<a href="tw-wave-grid.csv" download>完整模型統計 CSV</a></p></details>';
 }
 async function load(force=false){if(busy)return busy;if(data&&!force){paint();return;}busy=(async()=>{let x=await get('tw-wave.json').catch(()=>null);if(!x||!BearModel.tradeWindow(x.date)){const r=await get(raw+'bear/tw-wave.json').catch(()=>null);if(r?.version===2&&(!x||r.date>x.date))x=r;}data=x?.version===2&&Array.isArray(x.research)?x:null;paint();})().catch(()=>{data=null;paint();}).finally(()=>busy=null);return busy;}
 return {load};
})();
