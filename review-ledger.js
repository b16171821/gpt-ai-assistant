'use strict';
const el=id=>document.getElementById(id);
const e=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const n=v=>Number.isFinite(v)?v.toLocaleString('zh-TW',{maximumFractionDigits:2}):'—';
const pct=v=>Number.isFinite(v)?(v>0?'+':'')+n(v)+'%':'樣本未結束';
const names={long:'主升段',short:'主跌段',inverse:'反一'};
const statuses={TARGET:'達標',STOP:'停損',TIMEOUT:'期限到期',ACTIVE:'追蹤中',WAIT:'等次日開盤',NO_ENTRY:'未進場',NO_SIGNAL:'無訊號',GAP:'待補行情',ARCHIVE_ONLY:'僅歷史存檔'};
let rows=[], limit=30;
const url=new URL(location.href);
if(Object.hasOwn(names,url.searchParams.get('side')))el('side').value=url.searchParams.get('side');
if(url.searchParams.get('code'))el('query').value=url.searchParams.get('code');
const state=r=>r.gapDate?'GAP':r.status;
function metric(label,value){return '<div class="metric"><small>'+e(label)+'</small><b>'+e(value)+'</b></div>'}
function render(){
  const q=el('query').value.trim().toLowerCase(),side=el('side').value,cohort=el('cohort').value,source=el('source').value,out=el('outcome').value;
  const scope=rows.filter(r=>(!side||r.side===side)&&(!source||r.source===source)&&(!cohort||r.cohort===cohort)&&(!q||(r.code+' '+r.name).toLowerCase().includes(q)));
  const closed=scope.filter(r=>['TARGET','STOP','TIMEOUT'].includes(r.status)&&Number.isFinite(r.netReturnPct));
  const hit=closed.filter(r=>r.status==='TARGET').length,win=closed.filter(r=>r.netReturnPct>0).length;
  const rate=x=>closed.length?(100*x/closed.length).toFixed(1)+'%':'—';
  el('metrics').innerHTML=metric('目標達成率',rate(hit))+metric('淨勝率',rate(win))+metric('已結束模擬',closed.length+' 筆')+metric('平均淨報酬',closed.length?pct(closed.reduce((a,r)=>a+r.netReturnPct,0)/closed.length):'—');
  el('counts').textContent='達標 '+hit+'｜停損 '+closed.filter(r=>r.status==='STOP').length+'｜到期 '+closed.filter(r=>r.status==='TIMEOUT').length+'｜追蹤／等待 '+scope.filter(r=>['ACTIVE','WAIT'].includes(state(r))).length+'｜未進場 '+scope.filter(r=>r.status==='NO_ENTRY').length+'｜待補行情 '+scope.filter(r=>r.gapDate).length+'｜無訊號 '+scope.filter(r=>r.status==='NO_SIGNAL').length+'｜僅歷史存檔 '+scope.filter(r=>r.status==='ARCHIVE_ONLY').length;
  const filtered=scope.filter(r=>!out||state(r)===out);
  el('cards').innerHTML=filtered.slice(0,limit).map(card).join('')||'<p>沒有符合篩選的紀錄。新策略尚未經過次一交易日，不會先算勝率。</p>';
  el('more').hidden=filtered.length<=limit;
}
function card(r){
  const s=state(r),cls=s==='TARGET'?'good':s==='STOP'?'bad':'warn';
  const last=r.bars?.at(-1),mark=last&&r.entry?((r.side==='short'?-1:1)*(last.close/r.entry-1)*100):null;
  const price=(label,val)=>'<div><small>'+e(label)+'</small><b>'+e(val)+'</b></div>';
  const log=(r.bars||[]).map(b=>'<tr><td>'+e(b.date)+'</td>'+['open','high','low','close'].map(k=>'<td>'+n(b[k])+'</td>').join('')+'</tr>').join('');
  return '<article class="card"><div class="top"><h2>'+e(r.name)+' '+e(r.code)+'</h2><span class="tag '+cls+'">'+e(statuses[s]||s)+'</span></div><small>'+e(r.date)+' · '+e(names[r.side])+' · '+e(r.rule)+' · '+(r.cohort==='qualified'?'通過原門檻':r.cohort==='legacy'?'舊版研究':'研究觀察')+' · '+(r.source==='archive'?'Git 歷史存檔':'每日前瞻')+'</small>'+
  (s==='NO_SIGNAL'?'<p>當日沒有符合型態的反一研究計畫，不計入成交樣本。</p>':
   '<div class="prices">'+price('原始進場區',n(r.lo)+'～'+n(r.hi))+price('原始目標',n(r.target))+price('原始停損',n(r.stop))+price('觀察期限',r.hold+' 交易日')+price('模擬成交',n(r.entry))+price('模擬出場',n(r.exit))+price('最近核對收盤',n(last?.close??r.signalClose))+price('毛報酬',Number.isFinite(r.returnPct)?pct(r.returnPct):Number.isFinite(mark)?pct(mark)+' 未結束':'—')+price('淨報酬',Number.isFinite(r.netReturnPct)?pct(r.netReturnPct):'—')+price('一張總成本',Number.isFinite(r.cost?.total)?n(r.cost.total)+' 元':'—')+'</div><small>成交日 '+e(r.entryDate)+'｜結束日 '+e(r.exitDate)+'｜已追蹤 '+e(r.days)+' 日</small>'+
   (r.cost?'<p>費 '+n(r.cost.fee)+'｜稅 '+n(r.cost.tax)+'｜滑價 '+n(r.cost.slippage)+'｜券費 '+n(r.cost.borrow)+' 元</p>':'')+(r.archiveReason?'<p class="warn">'+e(r.archiveReason)+'；不計入勝率。</p>':'')+(r.snapshotSha?'<p><a href="https://github.com/b16171821/gpt-ai-assistant/commit/'+e(r.snapshotSha)+'" target="_blank" rel="noopener">原始存檔 '+e(r.snapshotSha.slice(0,8))+'</a> '+e(r.snapshotTime)+'</p>':'')+(r.gapDate?'<p class="warn">缺少或異常行情 '+e(r.gapDate)+'，暫停判定。'+e(r.gapReason||'')+'</p>':'')+
   (r.sameDayBoth?'<p class="warn">同日觸及目標與停損，依保守規則計為停損。</p>':'')+
   '<details><summary>每日復盤紀錄</summary>'+(log?'<table><thead><tr><th>日期</th><th>開</th><th>高</th><th>低</th><th>收</th></tr></thead><tbody>'+log+'</tbody></table>':'<p>尚未經過下一個正式交易日。</p>')+'</details>')+'</article>';
}
for(const id of ['side','cohort','source','outcome','query'])el(id).addEventListener(id==='query'?'input':'change',()=>{limit=30;render()});
el('more').onclick=()=>{limit+=30;render()};
fetch('data/forward_review.json',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('HTTP '+r.status);return r.json()}).then(d=>{
  if(d.version!==2||!Array.isArray(d.records))throw Error('資料格式錯誤');
  rows=d.records;el('status').textContent='最後官方收盤 '+d.asOf+'｜主升 '+(d.sourceDates.long||'未核')+'｜主跌 '+(d.sourceDates.short||'未核')+'｜反一 '+(d.sourceDates.inverse||'未核')+'。';
  el('coverage').textContent='歷史原始存檔（可驗證時點／有日期存檔）｜'+Object.entries(names).map(([k,v])=>v+' '+(d.archiveCoverage?.[k]?.eligibleDates?.length??0)+' / '+(d.archiveCoverage?.[k]?.datedSnapshots?.length??0)+' 日').join('｜')+'。舊版可驗證：主跌 '+(d.archiveCoverage?.legacyShort?.eligibleDates?.length??0)+' 日、反一 '+(d.archiveCoverage?.legacyInverse?.eligibleDates?.length??0)+' 日。缺存檔日不補造訊號。';
  if(url.searchParams.has('code'))el('cohort').value='';
  render();
}).catch(()=>{el('status').textContent='復盤帳本尚未發布或讀取失敗；不估算成功率。';render()});
