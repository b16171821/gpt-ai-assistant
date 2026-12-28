'use strict';
const $=id=>document.getElementById(id);
const raw='https://raw.githubusercontent.com/b16171821/gpt-ai-assistant/main/';
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=(v,n=2)=>Number.isFinite(v)?v.toLocaleString('zh-TW',{minimumFractionDigits:n,maximumFractionDigits:n}):'—';
const delta=v=>Number.isFinite(v)?(v>0?'+':'')+fmt(v)+'%':'—';
const metrics=pairs=>'<div class="metrics">'+pairs.map(([k,v])=>`<div><small>${esc(k)}</small><b>${esc(v)}</b></div>`).join('')+'</div>';
const names=r=>r.captions?r.captions:r.etf?['大盤','反彈','位置','反一','風報比']:['均線','動能','量能','型態','風報比'];
const missing=r=>r.lights.map((l,i)=>l.pass?'':names(r)[i]+(l.pass===null?'待核':'')).filter(Boolean);
const memoKey='apo.bear.research.2';
let report=null, group='all', pageSize=12, watch={}, lastRef=null, readOK=false, toastTimer, diagramTab=0;
try {
  const old=JSON.parse(localStorage.getItem(memoKey)||'{}');
  if(old && typeof old==='object') watch=Object.fromEntries(Object.entries(old).filter(([key,v])=>/^(\d{4}|00632R)$/.test(key)&&v&&v.code===key));
} catch {}
const active=()=>!!report && readOK && BearModel.tradeWindow(report.date);
function toast(text) {
  clearTimeout(toastTimer);$('toast').hidden=false;$('toast').textContent=text;
  toastTimer=setTimeout(()=>$('toast').hidden=true,2600);
}
async function copy(text) {
  try {await navigator.clipboard.writeText(text);toast('已複製');}
  catch {const viewer=$('clip');viewer.querySelector('textarea').value=text;viewer.showModal();viewer.querySelector('textarea').select();}
}
async function get(url,kind='json'){
  const r=await fetch(url+'?v='+Date.now(),{cache:'no-store',signal:AbortSignal.timeout(18000)});
  if(!r.ok) throw Error(String(r.status));
  return kind==='json'?r.json():r.text();
}
function valid(r) {
  return r?.version===2 && /^\d{4}-\d\d-\d\d$/.test(r.date) && r.market &&
    r.rows?.length>0 && r.rows.length===r.stats?.total && r.rows.every(s=>
      /^\d{4}$/.test(s.code) && s.lights?.length===5 && Number.isFinite(s.close));
}
async function read() {
  // The two mirrors may have different versions for the same date.
  // Prefer a complete same-origin report, never splice two snapshots.
  const charted=v=>valid(v)&&v.experiments?.asOf===v.date&&
    v.experiments.shapeVersion===1&&Object.keys(v.experiments.shapeCharts||{}).length>0;
  let r=await get('report.json').catch(()=>null);
  if(!charted(r)||!BearModel.tradeWindow(r.date)){
    const remote=await get(raw+'bear/report.json').catch(()=>null);
    if(valid(remote)&&(!valid(r)||remote.date>r.date||
        (remote.date===r.date&&!charted(r)&&charted(remote))))r=remote;
  }
  if(valid(r))return r;
  let fallback=await get('../data/latest.json').catch(()=>get(raw+'data/latest.json'));
  return BearModel.build(fallback);
}
let breadth=null,gapData=null,whole=null,inverseV2=null;
let rankScope=new URLSearchParams(location.search).get('scope')||'all';
let rankings=null, pools={stock:[],etf:[]},rankSide=new URLSearchParams(location.search).get('side')==='etf'?'etf':'stock';
let rankPeriod='full',rankOrder='win',rankDense=false,rankPage=1;
const newKey=k=>/^(?:[AB]\d\d-[1-7]|mix[SE])$/.test(k);
const hasMasks=()=>!!(rankings&&original?.experiments?.asOf===original?.date&&original?.experiments?.patterns);
const keyKind=k=>k==='mixE'||/^[BE]/.test(k)?'etf':'stock';
function yahoo(r){
  const url=BearLeader.quote(r);
  return url?`<a class="priceLink" href="${url}" target="_blank" rel="noopener noreferrer" aria-label="查看 ${esc(r.code)} 股價，開啟 Yahoo 股市">查看股價 ↗</a>`:'';
}
function referenceFor(r){
  return BearAction.priceReference(r,{date:report?.date,verified:readOK,current:active()});
}
function planView(r,ref){
  const table=BearAction.edgeTable(ref,BearLeader.edges(ref,r));
  if(!r.rank)return ref?.past?BearAction.pricePanel(ref,r,table):BearAction.render(r,active(),table);
  const m=r.rank.full;
  const metric=`<div class="rankMetric"><span>策略十年勝率 <b>${fmt(m.win_rate)}${m.n?'%':''}</b></span><span>${fmt(m.n,0)} 筆</span><span>平均淨報酬 <b class="${m.mean_ret>0?'pos':'up'}">${delta(m.mean_ret)}</b></span></div>`;
  return (ref?BearAction.pricePanel(ref,r,table):'<div class="ba-note">沒有完整可核對的價位，暫停試算。</div>')+metric;
}
function rankPanel(scroll=false) {
  if(!rankings)return;
  const sources={all:whole,main:rankings,regime:breadth,pivot:gapData};
  if(!Object.hasOwn(sources,rankScope)||!sources[rankScope])rankScope='all';
  if(rankScope==='pivot')rankSide='etf';
  $('breadth').hidden=rankScope!=='regime';
  $('gap').hidden=rankScope!=='pivot';
  $('rankMethod').hidden=!['all','main'].includes(rankScope);
  $('regimeSwitch').hidden=!breadth&&!gapData;
  for(const b of document.querySelectorAll('[data-rank-scope]')){
    b.hidden=!sources[b.dataset.rankScope];
    b.setAttribute('aria-pressed',b.dataset.rankScope===rankScope);
  }
  const switcher=$('regimeSwitch');
  const expanded=$('rankTools')?.hidden===false;
  $('leaders').innerHTML=BearRank.render(sources[rankScope],rankSide,rankPeriod,rankOrder,rankDense,rankPage);
  $('scopeSlot').append(switcher);
  setTools(expanded);
  if(scroll)$('leaders').scrollIntoView();
}
function setTools(show){
  $('rankTools').hidden=!show;
  const button=document.querySelector('[data-rank-tools]');
  button.setAttribute('aria-expanded',String(show));
  const changed=rankDense||rankScope!=='all'||rankOrder!=='win'||rankPeriod!=='full';
  button.textContent=show?'收起':changed?'已篩選':'篩選';
}
function reportMethod(d){
  const folds=['stock','etf'].map(side=>{
    const g=d.walk[side],m=g.combined;
    return `<h3>${side==='stock'?'放空':'反一'} · 六年實際選出 ${g.steps.filter(q=>q.key).length} 年</h3>
      <p>${g.steps.map(q=>esc(q.year)+' '+(q.key?esc(q.key)+'（'+q.result.n+' 筆）':'空手')).join('　')}</p>
      <p>${m.n?'共 '+m.n+' 筆，勝率 '+fmt(m.win_rate)+'%，每筆平均 '+delta(m.mean_ret):'沒有完成交易，無法估計勝率。'}</p>`;
  }).join('');
  const n=Object.values(whole.results);
  const passed=n.filter(r=>r.qualified).length;
  const gap=n.length<223?'<p class="warn">加測資料尚未載齊，先列出已核對的組合，按重新掃描可再讀取。</p>':'';
  const freq=n.filter(BearLeader.dense);
  return `<div class="rankSummary"><div>${gap}<b>${n.length} 組回測 · ${passed} 組通過全部研究條件</b><p>十年達頻率要求 ${freq.length} 組，其中 ${freq.filter(x=>x.full.mean_ret>0).length} 組每筆平均為正。每日掃描使用 175 組型態與進出場組合。其餘為事後加測，僅供回顧。</p></div>
    <details><summary>逐年驗證、門檻、交易成本與下載</summary>
    <p>第一輪 25 種型態分別測 7 種進出場。以下逐年結果只含第一輪。每年只用過去四年成績，要求每年平均 10 筆、6 個不同進場日、勝率至少 55%、至少 3 年獲利，交易、日均與單一持倉淨報酬均為正、獲利因子至少 1.1、三倍滑價後仍有利潤。依勝率威爾遜下限選出一組，下一年才計績效。沒有合格組就空手。</p>
    ${folds}
    <h3>排名驗收</h3>
    <p>全十年、前六年、接下來兩年、最近兩年及後六年都要達到交易頻率、正平均淨報酬、正平均淨利、進場日等權為正和獲利因子至少 1.1。全期、最近兩年、後六年各自還須勝率至少 55%、三倍滑價後平均與合計為正，且限一部位有獲利。十年至少 7 年、後六年至少 4 年淨利為正。</p>
    <p>股票池為 ${esc(d.universe)} 現存個股 ${fmt(d.stocks,0)} 檔。臺灣 50 共 ${d.sessions} 天，反一自身日線 ${d.etf_sessions} 天。個股使用 Yahoo Finance 還原資料及當時名目價格。反一與指數使用 TWSE 歷史資料，排除反分割停牌期。當日名單另查風險資料，故與歷史研究範圍不同。</p>
    <p>收盤觀察，只在下個交易日開盤於區間內才模擬，以開盤價推算停損與目標。非日內組從進場日計天數。跳空超過停損按開盤價，日線雙觸先算停損。同股持有時不加碼。單一價日不模擬進場或出場。除權息當天不進場，未結束或持有期間中斷的交易排除，可能帶來偏差。</p>
    <p>每筆獨立假設 100 萬本金、風險 0.25%、金額上限 20%、一張 1,000 股。雙邊手續費各 0.1425% 最低 20 元、單邊滑價 0.05% 或加壓 0.15%。個股賣出稅 0.3%，即使日內也不假設減稅，年券費 6% 依曆日計費。反一賣出稅 0.1%。費率是模擬假設。歷史券源、禁空限制與能否按開盤價成交未核實。排名可能受集中交易與多重比較影響。</p>
    <a download href="ranked-trades.csv.gz">下載逐筆模擬 CSV（gzip 壓縮） ↗</a>　<a href="rankings.json">完整統計 JSON ↗</a></details></div>`;
}
async function loadBreadth(){
  try{
    const d=await get('regime.json').catch(()=>get(raw+'bear/regime.json'));
    if(!d?.experimental||d.version!==4||Object.keys(d.results).length!==24)return;
    $('breadth').innerHTML=`<div class="rankSummary"><b>另外測試 24 組環境條件 · ${Object.values(d.results).filter(r=>r.qualified).length} 組通過</b>
    <p>看過第一輪後，將四種市場狀況加在型態及對照組之前，從頭重算成交與成本。這些是事後測試，不能當作獨立驗證。</p>
    <details><summary>四種市場狀況與計算方式</summary>
    <p>以固定股票池中有連續 65 天日線、無分割或明顯異常、當天高低不同的股票計算。每日可計算 ${d.min_coverage}～${d.max_coverage} 檔。至少要有 500 檔，不加成交額門檻。交易標的另查流動性。</p>
    <ul>${Object.entries(d.regimes).map(([k,v])=>`<li>${esc(k)}　${esc(v.label)} · ${v.days} 天</li>`).join('')}</ul><a href="regime.json">加測資料 ↗</a>　<a download href="regime-trades.csv.gz">逐筆模擬 CSV ↗</a></details></div>`;
    breadth=d;

  }catch{}
}
async function loadGap(){
  try{
    const d=await get('pivot.json').catch(()=>get(raw+'bear/pivot.json'));
    if(!d?.experimental||d.version!==4||Object.keys(d.results).length!==24)return;
    $('gap').innerHTML=`<div class="rankSummary"><b>反一開盤缺口加測 24 組 · ${Object.values(d.results).filter(r=>r.qualified).length} 組通過</b>
      <p>以前一日收盤判斷波動度及量價，再用 00632R 自己的次日開盤計算。此輪為事後加測，僅供回顧。</p>
      <details><summary>條件與資料</summary><p>六種市場環境分別測開低 1% 當日退出、開低 2% 持兩日、開高 1% 持一日，並保留不限開盤方向的對照組。持有期間觸及停損或目標便提早退出。</p>
      <a href="pivot.json">加測資料 ↗</a>　<a download href="pivot-trades.csv.gz">逐筆模擬 CSV ↗</a></details></div>`;
    gapData=d;
  }catch{}
}
async function loadRanks(){
  try{
    const d=await get('rankings.json').catch(()=>get(raw+'bear/rankings.json'));
    if(d?.version!==4||!d.walk?.stock||!d.walk?.etf||!d.results)throw Error('incomplete');
    const choices={stock:BearLeader.pool(d,'stock'),etf:BearLeader.pool(d,'etf')};
    if(choices.stock.length!==91||choices.etf.length!==84)throw Error('incomplete');
    await Promise.all([loadBreadth(),loadGap()]);
    if(breadth?.to_date!==d.to_date||breadth?.from_date!==d.from_date)breadth=null;
    if(gapData?.to_date!==d.to_date||gapData?.from_date!==d.from_date)gapData=null;
    whole={version:4,results:{...d.results,...breadth?.results,...gapData?.results}};
    const html=reportMethod(d);
    $('rankMethod').innerHTML=html;
    rankings=d;pools=choices;rankPanel();
    if(original){selectView(true);display();}
  }catch{
    if(!rankings)$('leaders').innerHTML='<div class="empty">暫時讀不到完整回測，請按上方「重新掃描」。</div>';
  }
}
function jumpRule(key){
  if(!hasMasks()||!rankings.results[key]||!readOK){
    toast('僅回顧歷史，尚無可核對的當日研究名單');return;
  }
  const side=keyKind(key);
  if(side==='stock'){toast('個股僅使用正式偏空觀察名單；策略排名留作歷史研究。');return;}
  if(!Object.values(original.experiments.patterns).some(bits=>Number.isInteger(bits[key.split('-')[0]]))){
    toast('這組沒有同日核實資料');return;
  }
  if(side==='stock')chosenStock=key;else chosenEtf=key;
  $('query').value='';
  const url=new URL(location.href);
  url.searchParams.set('rule',key);url.searchParams.delete('code');
  history.replaceState(null,'',url);
  selectView(true);display();tab(side==='stock'?'stocks':'inverse');
}
function rankEvent(data){
  if(data.rankTools){setTools($('rankTools').hidden);return;}
  if(data.rankRule){jumpRule(data.rankRule);return;}
  if(data.rankScope){
    rankScope=data.rankScope;
    if(rankScope==='pivot')rankSide='etf';
    rankDense=false;
  }
  if(data.rankPage)rankPage=Number(data.rankPage);
  else rankPage=1;
  if(data.rankSide){
    rankSide=data.rankSide;
    if(rankScope==='pivot'&&rankSide==='stock'){rankScope='all';rankDense=false;}
  }
  if(data.rankSide||data.rankScope){
    const url=new URL(location.href);
    url.searchParams.set('side',rankSide);
    url.searchParams.set('scope',rankScope);history.replaceState(null,'',url);
  }
  if(data.rankPeriod)rankPeriod=data.rankPeriod;
  if(data.rankOrder)rankOrder=data.rankOrder;
  if(data.rankFrequent!=null)rankDense=data.rankFrequent==='1';
  rankPanel(!!data.rankPage);
}

let study=null,original=null,chosenStock='',chosenEtf='',seen=false;
const requested=new URLSearchParams(location.search).get('rule');
const initialCode=new URLSearchParams(location.search).get('code');
if(/^\d{4}$/.test(initialCode))$('query').value=initialCode;
if(/^S[0-5]$/.test(requested)||newKey(requested)&&keyKind(requested)==='stock')chosenStock=requested;
if(/^E[1-5]$/.test(requested)||newKey(requested)&&keyKind(requested)==='etf')chosenEtf=requested;
const hasResearch=()=>!!(original&&study&&original.experiments?.asOf===original.date);
function variant(s,key){
  if(!s||!key||key.endsWith('0'))return s;
  if(newKey(key)){
    if(!hasMasks())return null;
    const auto=key.startsWith('mix'),choices=auto?pools[keyKind(key)]:[rankings.results[key]].filter(Boolean);
    return BearLeader.match(s,original.experiments.patterns[s.code],choices,auto);
  }
  if(!hasResearch())return null;
  const x=original.experiments;
  return BearPlans.alternative(s,(s.etf?x.etf:x.stocks?.[s.code])?.[key],key,study);
}
function selectView(reset=false){
  if(!original)return;
  const x=hasResearch()?original.experiments:null;
  const stock=Object.keys(x?.stocks||{}).length>0,etf=!!x?.etf?.E1;
  const current=hasMasks()?original.experiments.patterns:{};
  const haveStock=Object.values(current).some(q=>Number.isInteger(q?.A01));
  const haveEtf=Number.isInteger(current['00632R']?.B01);
  const sk=haveStock?chosenStock||'mixS':stock&&!newKey(chosenStock)?chosenStock||study.picks.stock.key:'S0';
  const ek=haveEtf?chosenEtf||'mixE':etf&&!newKey(chosenEtf)?chosenEtf||'E0':'E0';
  const rows=sk==='S0'?original.rows:original.rows.map(s=>variant(s,sk)).filter(Boolean)
    .sort((a,b)=>newKey(sk)?(b.rank.full.win_rate??-1)-(a.rank.full.win_rate??-1)||b.score-a.score||
       b.rank.full.n-a.rank.full.n||a.code.localeCompare(b.code):
       Number(b.ready)-Number(a.ready)||Number(!!b.plan.lo)-Number(!!a.plan.lo)||b.score-a.score||a.code.localeCompare(b.code));
  report={...original,rows,etf:variant(original.etf,ek),sk,ek};
  if(reset){
    pageSize=12;group=!$('query').value&&newKey(sk)&&rows.some(s=>s.score===5)?'five':
      !$('query').value&&rows.some(s=>s.liquid&&s.score>=3)?'ideas':'all';
    $('shape').value='';
  }
  $('shape').hidden=sk!=='S0';
  function selector(prefix,enabled,key,node,hasNew){
    if(prefix==='S'||!enabled&&!hasNew){$(node).innerHTML='';return;}
    const side=prefix==='S'?'stock':'etf';
    let opts='';
    if(hasNew){
      opts=`<option value="mix${prefix}">預設風控 · 先驗收淨報酬</option><optgroup label="舊型態 · 僅研究對照">`+
       pools[side].map(v=>`<option value="${v.key}">${fmt(v.full.win_rate)}% · ${v.key} ${esc(v.name)} · ${esc(v.policy[0])}</option>`).join('')+'</optgroup>';
    }
    if(enabled)opts+='<optgroup label="歷史對照策略">'+Array.from({length:5},(_,i)=>prefix+(i+1)).map(k=>
      `<option value="${k}">${k}　${esc(study?.results[k]?.name||'研究策略')}</option>`).join('')+'</optgroup>';
    if(key==='E0')opts='<option value="E0">目前無同日研究價位</option>'+opts;
    const m=(rankings?.results[key]||study?.results[key])?.full,base=key.endsWith('0');
    const count=prefix==='S'?rows.length+' 檔已核實。':'';
    const hint=key.startsWith('mix')?count+'反一僅允許通過樣本、淨報酬、分期及滑價壓力門檻的策略進入綜合觀察；沒有合格組合即空手。':
      base?'原版五燈僅供模擬。':count+'灰框只供試算。'+(m?.mean_ret<0?'扣成本後平均虧損，五燈全亮也不進場。':'仍須新期間驗證，暫不啟動。');
    const title=m?`十年 ${fmt(m.n,0)} 筆　勝率 ${fmt(m.win_rate)}%　平均 ${delta(m.mean_ret)}`:'依策略十年勝率由高到低排列';
    $(node).innerHTML=`<details class="panel"><summary>比較其他反一研究策略</summary><div class="mode"><label>切換策略<select id="rule${prefix}" aria-label="${prefix==='S'?'個股':'反一'}研究版本">${opts}</select></label>
      <div><b>${title}</b><p>${hint}</p></div></div></details>`;
    $('rule'+prefix).value=key;
    $('rule'+prefix).onchange=e=>{
      if(prefix==='S')chosenStock=e.target.value;else chosenEtf=e.target.value;
      const url=new URL(location.href);
      url.searchParams.set('rule',e.target.value);
      history.replaceState(null,'',url);
      selectView(true);display();
    };
  }
  selector('S',stock,sk,'stockMode',haveStock);
  selector('E',etf,ek,'etfMode',haveEtf);
}

async function loadStudy(){
  try{
    const d=await get('decade.json').catch(()=>get(raw+'bear/decade.json'));
    const html=BearStudy.render(d);
    if(!html.includes('bs-study'))throw Error('invalid');
    study=d;$('study').innerHTML=html;
    if(original){selectView(!seen);display();}
  }catch{
    if(!study)$('study').innerHTML='<div class="empty">無法核對十年回測，暫停研究版本。請稍後按重新掃描。</div>';
  }
}
function studyHint(){
  const el=$('studyHint');el.hidden=(!study&&!rankings)||!original;
  if(el.hidden)return;
  if(rankings){
    const all=Object.values(whole.results);
    const pass=all.filter(r=>r.qualified).length;
    const full=report.rows.filter(r=>r.score===5&&r.rank).length;
    const summary=newKey(report.sk)?'本頁個股有 '+full+' 檔型態亮滿五燈。':'目前顯示前版個股條件。';
    el.innerHTML=`<div><b>${all.length} 組策略　${pass} 組通過穩定性檢查</b><p>${active()?summary:'非當日有效收盤。'}亮滿仍需檢查成本及績效，僅供研究。</p></div><button data-open="rank">看勝率榜 ↗</button>`;
    return;
  }
  const a=study.results.S0,b=study.results.E0;
  const links=[];
  if(hasResearch()&&active()){
    for(const key of ['S1','S2','S3','S4','S5']){
      const hit=Object.values(original.experiments.stocks||{}).filter(item=>
        item[key]?.market===true&&item[key].plan&&item[key].flags?.length===5&&item[key].flags.every(x=>x===true));
      if(hit.length)links.push(`<a class="quick" href="?rule=${key}#stocks">看 ${key} 五燈試算 · ${hit.length} 檔 ↗</a>`);
    }
  }
  el.innerHTML=`<div><b>原版個股 ${a.full.n} 筆，反一 ${b.full.n} 筆</b><p>這是十年內完成的模擬交易。${!study.picks.stock.qualified&&!study.picks.etf.qualified?'兩邊都未達高勝率門檻，今天僅作觀察。':'詳見保留期驗收。'}</p>${links.length?'<div class="quickLinks">'+links.join('')+'</div>':''}</div><button data-open="study">看十年回測 ↗</button>`;
}

async function loadInverseV2(){
  try {
    const d=await get('inverse-v2.json').catch(()=>get(raw+'bear/inverse-v2.json'));
    const keys=['V2A-5','V2A-8','V2B-5','V2B-8','V2C-5','V2C-8'];
    if(d?.version!==2||d.retrospective!==true||d.sessions<2400||
       Object.keys(d.results||{}).length!==keys.length||
       !keys.every(k=>d.results[k]?.key===k&&typeof d.results[k].qualified==='boolean'&&
         ['full','train','validation','test','oot'].every(p=>Number.isInteger(d.results[k][p]?.n))))throw Error('invalid');
    inverseV2=d;
  } catch {inverseV2=null;}
  if(original)extra();
}
async function load() {
  const tasks=[];
  if(!study)tasks.push(loadStudy());
  tasks.push(ShapeView.init());
  tasks.push(loadInverseV2());
  if(!rankings||!gapData||!breadth)tasks.push(loadRanks());
  try {
    const r=await read();
    if(!valid(r)||report && r.date<report.date)throw Error('快照無法驗證');
    const changed=r.date!==report?.date;
    original={...r,rows:r.rows.map(BearPlans.original),etf:r.etf?BearPlans.original(r.etf):null};
    readOK=true;selectView(changed);
    if(lastRef&&!lastRef.pick&&lastRef.date!==r.date)lastRef.past=true;
  } catch {readOK=false;}
  display();
  await Promise.allSettled(tasks);
  await ShapeView.refreshDates();
}

function summary() {
  if(!report) {
    $('asof').textContent='連線未完成';
    $('overview').innerHTML='<div><h2 class="warn">資料暫停</h2><p>未取得完整收盤快照。請重新掃描，仍可使用資金試算和下方型態圖解。</p></div>';
    return;
  }
  const {stats:t,market:m,etf,rows,date}=original;
  $('asof').textContent=date+' 收盤';
  const count=rows.filter(s=>s.ready).length;
  let title,sub;
  if(!readOK){title='更新失敗，暫停判讀';sub='僅保留上次畫面，重新掃描後再核對。';}
  else if(!active()){title='歷史快照，僅供回顧';sub='價位以 '+date+' 收盤試算，尚未核實今日收盤，請勿沿用舊價。';}
  else if(!m.ready){title='資料暫停';sub='臺灣 50 日線不足，個股只看初篩，暫停空方候選。';}
  else if(!m.weak){title='空手觀察';sub=m.close>=m.ma5?'臺灣 50 仍在 5 日線附近或上方，等收盤跌破再看。':'等 5 日線低於月線，且月線下彎。';}
  else if(!t.normal){title='風險資料待核';sub='處置名單未與收盤對齊，個股暫停列入候選。';}
  else if(count || etf?.ready){title=count?count+' 檔待核券源':'反一等次日驗價';sub='個股需先核券源與回補限制。反一另查隔日開盤與成本。';}
  else {title='空手，等反抽失敗';sub='大盤符合空方條件，個股與反一還未通過全部門檻。';}
  if(active()&&m.ready&&newKey(report.sk)){
    title='空手觀察';
    sub='今日 '+report.rows.filter(r=>r.score===5).length+' 檔亮滿五燈。研究組尚未通過穩定性驗證，價格只供試算。';
  }
  const marketInfo=m.ready?`<div class="between"><b>臺灣 50</b><span class="pill ${m.weak?'on':'wait'}">${m.weak?'空方成立':'空方未成立'}</span></div>
  ${metrics([['收盤',fmt(m.close)],['5 日線',fmt(m.ma5)],['20 日線',fmt(m.ma20)]])}`:
    '<b>臺灣 50 待核</b><p>需確認收盤低於 5 日線，5 日線低於下彎的月線。</p>';
  $('overview').innerHTML=`<div><h2 class="${active()&&m.ready?'pos':'warn'}">${title}</h2>
    <p>${sub}</p><p><small>掃描 ${fmt(t.total,0)} 檔　流動性通過 ${t.liquid} 檔　日 K 核實 ${t.checked} 檔<br>原版三燈以上 ${rows.filter(r=>r.history&&r.liquid&&r.score>=3).length} 檔　五燈 ${rows.filter(r=>r.history&&r.liquid&&r.score===5).length} 檔</small></p>
    </div><div class="market">${marketInfo}<small>原版 00632R　${etf?fmt(etf.close)+'　'+etf.score+' / 5 燈':'日線待核'}　·　${active()?'收盤研究':'僅供回顧'}</small></div>`;
}
function spark(a){
  if(!Array.isArray(a)||a.length<2||!a.every(Number.isFinite)) return '';
  const lo=Math.min(...a),hi=Math.max(...a);
  const points=a.map((n,i)=>[10+i*340/(a.length-1),hi===lo?44:78-(n-lo)*68/(hi-lo)]);
  const line=points.map(([x,y])=>x.toFixed(1)+','+y.toFixed(1)).join(' ');
  return `<svg class="spark" viewBox="0 0 360 93" role="img" aria-label="近 ${a.length} 日相對收盤走勢">
    <path d="M10 10H350 M10 44H350 M10 78H350" stroke="#2b4051" stroke-dasharray="4 4"/>
    <polygon points="10,86 ${line} 350,86" fill="#5fe4c50c"/>
    <polyline points="${line}" fill="none" stroke="#65dfcf" stroke-width="2.3" stroke-linejoin="round"/>
    <circle cx="350" cy="${points.at(-1)[1]}" fill="#5fe4c5" r="4"/></svg>
    <small>缺少完整開高低收，僅顯示近 ${a.length} 日收盤折線。</small>`;
}
function card(r,track=false) {
  const key=r.code,captions=names(r),signal=active()&&r.ready,saved=watch[key];
  const reference=referenceFor(r);
  const candles=ShapeView.live(r,reference);
  const stamp=!active()?'歷史回顧':signal?(r.etf?'等次日驗價':'待查券源'):r.stage;
  const lamps=r.lights.map((l,i)=>`<span class="lamp ${l.pass?'pass':l.pass===null?'unknown':''}" aria-label="${captions[i]} ${l.pass?'通過':l.pass===null?'未核實':'未通過'}"><i></i>${captions[i]}</span>`).join('');
  const detail=r.lights.map((l,i)=>`<div class="rule"><b class="${l.pass?'pos':l.pass===null?'warn':''}">${captions[i]} · ${l.pass?'通過':l.pass===null?'未核實':'未過'}</b>${esc(l.detail)}</div>`).join('');
  const checkList=r.captions?r.reason:r.reason+(missing(r).length&&r.history?'。缺 '+missing(r).join('、'):'');
  const ref=track && saved?`<p class="warn">加入時　${esc(saved.rule||"原版")} · ${esc(saved.date)} · ${fmt(saved.close)} · ${esc(saved.score)} 燈<br>標的收盤變動 ${delta((r.close/saved.close-1)*100)}　${esc(saved.stage)}</p>`:'';
  return `<article class="card">
    <div class="title"><div><h3>${esc(r.name)} <span class="ticker">${esc(key)}</span></h3><small>${esc(r.market)}　${esc(r.pattern)}${r.breakDate?' · '+esc(r.breakDate.slice(5))+' 破位':''}</small></div>
    <div class="price">${fmt(r.close)}<br><small class="${r.changePct>=0?'up':'pos'}">${delta(r.changePct)}</small></div></div>
    ${ref}<div class="lights">${lamps}</div>
    <div class="tagline"><span class="pill ${signal?'on':''}">${r.score} / 5 燈</span><span class="pill wait">${esc(stamp)}</span>${!active()?`<span class="pill">${esc(r.stage)}</span>`:''}</div>
    ${r.rank||reference?.past||r.captions&&active()&&!signal?'':`<p>${esc(checkList)}</p>`}
    ${planView(r,reference)}
    ${active()&&r.plan.rule==='S4'&&r.plan.lo?`<details class="compareExit"><summary>比較兩日近目標 · 事後研究</summary><p>沿用上方試算賣出區間與停損，將買回目標改為 ${fmt(BearPlans.tick(r.close*.975,false,false))} 元。進場算第 1 天，兩天未觸價則在下一個可交易日開盤回補。此變體放寬風報比，無進場訊號。</p></details>`:''}
    <details ${r.etf||initialCode===key?'open':''}><summary>研究條件${candles?'與 K 線':r.trace?.length?'與走勢':''}</summary>${candles||spark(r.trace)}${detail}</details>
    <div class="actions">${yahoo(r)}<button data-action="watch" data-code="${key}" data-mode="${r.plan.rule}">${saved?'移除追蹤':'＋ 追蹤'}</button>
    ${reference?`<button data-action="calc" data-code="${key}" data-mode="${r.plan.rule}">${reference.past?'帶入歷史試算':'帶入試算'}</button>`:''}<button data-action="copy" data-code="${key}" data-mode="${r.plan.rule}">複製分析</button></div>
  </article>`;
}
function lookup(code,key){
  const base=code==='00632R'?original?.etf:original?.rows.find(q=>q.code===code);
  return variant(base,key);
}
function list() {
  const rows=report?.rows||[];
  const groups=[['ideas','三燈以上',s=>s.liquid&&s.score>=3],['four','四燈',s=>s.liquid&&s.score===4],['five','五燈',s=>s.liquid&&s.score===5],['all','全部',()=>true]];
  $('filters').innerHTML=groups.map(([id,label,fn])=>`<button data-filter="${id}" aria-pressed="${group===id}">${label}<b>${id!=='all'&&!report?.stats.checked?'—':fmt(rows.filter(fn).length,0)}</b></button>`).join('');
  const query=$('query').value.trim().toLowerCase(),shape=$('shape').hidden?'':$('shape').value;
  const filter=groups.find(g=>g[0]===group)[2];
  const found=rows.filter(s=>filter(s) && (!shape||s.pattern===shape||s.stage===shape) && (s.code+s.name).toLowerCase().includes(query));
  if(query&&report&&report.sk!=='S0'&&!(query===initialCode&&newKey(requested)&&!rankings)&&!rows.some(s=>(s.code+s.name).toLowerCase().includes(query))){
    chosenStock='S0';selectView(true);toast('研究組無此標的，已切回原版全市場');list();return;
  }
  $('listTitle').innerHTML=`<span>${found.length} 檔 · ${newKey(report?.sk)?'依策略勝率排序':group==='all'?'依流動性、燈數排序':'已篩流動性'}</span><span>亮燈通過　灰燈未過　虛線待核</span>`;
  const partial=report && !report.stats.checked?'<div class="empty"><b class="warn">只顯示前兩燈</b><p>未取得完整的空方日線報告，暫用主升段同日均線與動能初篩。量能、型態及風報比先留空。</p></div>':'';
  $('list').innerHTML=partial+(found.length?found.slice(0,pageSize).map(r=>card(r)).join(''):`<div class="empty"><b>${report?'這組條件目前沒有結果':'等候完整行情'}</b><p>${report?'可以切回全部，或到下方看型態圖解。':'資料暫停時不顯示候選。'}</p></div>`);
  $('more').hidden=pageSize>=found.length;
}
function inverseDecision(){
  const el=$('inverseDecision');
  if(!el)return;
  const quote=original?.etf, current=active()&&quote?.history===true;
  const choices=pools.etf||[], checked=choices.length===84;
  const allowed=choices.filter(BearLeader.inverseEligible);
  const v2=Object.values(inverseV2?.results||{});
  const passed=v2.filter(r=>r.qualified);
  const exp=original?.experiments?.inverseV2;
  const daily=exp?.version===2&&exp.asOf===original?.date&&Array.isArray(exp.plans)?exp.plans:null;
  const hits=(daily||[]).filter(p=>passed.some(r=>r.key===p.key)&&
    [p.lo,p.hi,p.stop,p.target,p.rr].every(Number.isFinite)&&p.rr>=2&&
    p.stop<p.lo&&p.lo<=p.hi&&p.hi<p.target);
  const prior=checked?choices.filter(r=>Number.isFinite(r.full.mean_ret)).sort((a,b)=>b.full.mean_ret-a.full.mean_ret):[];
  const status=!current?'等待當日收盤資料':!checked?'等待回測核對':hits.length?'研究條件成立｜仍不啟動交易':
    !allowed.length?'空手｜沒有通過驗收的策略':'空手｜等待新期間驗證';
  const reasons=!current?'非當日有效收盤；禁止沿用舊價。':
    hits.length?'僅供新策略模擬，次日開盤仍需驗價；既有十年已被研究使用，未經新期間實測。':
    '亮滿五燈不等於有獲利優勢，不提供預設買點。';
  const rankRows=v2.map(r=>'<tr><td>'+esc(r.name)+' · '+r.hold+'日</td><td>'+fmt(r.full.n,0)+'</td><td>'+fmt(r.full.win_rate)+'%</td><td>'+delta(r.full.mean_ret)+'</td><td>'+delta(r.test.mean_ret)+'（'+fmt(r.test.n,0)+'筆）'+'</td><td>'+delta(r.full.stress)+'</td><td>'+(r.qualified?'研究通過':'未通過')+'</td></tr>').join('');
  const names={'V2A':'空頭續跌・10日收盤新低','V2B':'弱勢反彈失敗・5日線再破','V2C':'月線轉空・首次跌破'};
  el.innerHTML=`<article class="panel card inverse-decision">
    <div class="title"><div><h3>00632R 反一決策</h3><small>${esc(original?.date||'資料待核')} 收盤研究</small></div><span class="pill wait">不下單</span></div>
    <h2 class="warn">${status}</h2><p>${reasons}</p><p><a href="../review.html?side=inverse&amp;code=00632R">策略復盤｜逐日達標紀錄</a></p>
    ${metrics([['反一收盤',quote?fmt(quote.close):'—'],['舊組驗收',checked?allowed.length+' / '+choices.length:'待核'],['V2回測驗收',v2.length?passed.length+' / '+v2.length:'待產出']])}
    ${prior.length?`<p>舊組最佳平均淨報酬 ${delta(prior[0].full.mean_ret)}（${esc(prior[0].key)}，${prior[0].full.n} 筆）。全期正報酬 ${prior.filter(r=>r.full.mean_ret>0).length} 組；勝率不單獨決策。</p>`:''}
    <h3>反一 V2｜趨勢研究</h3>
    <p>三種型態、5／8 日退出；臺灣50轉弱、反一站上5日與月線、量價確認、不追急漲。停損使用前14日波動、次日開盤重算淨風報比至少2，停損距離不超過4%。</p>
    <p><b>同日型態：</b>${!daily?'等待新版同日資料':daily.length?daily.map(p=>esc(names[p.key?.split('-')[0]]||p.key)+' · '+esc(p.key?.split('-')[1])+'日').join('、'):'無符合條件'}。</p>
    ${current&&hits.length?hits.map(p=>'<p>模擬參考 '+esc(p.key)+'｜區間 '+fmt(p.lo)+'～'+fmt(p.hi)+'｜停損 '+fmt(p.stop)+'｜目標 '+fmt(p.target)+'｜淨R/R '+fmt(p.rr)+'</p>').join(''):''}
    <details><summary>V2 十年回測結果與成本</summary>
      ${v2.length?`<p>${esc(inverseV2.from_date)}～${esc(inverseV2.to_date)}，真實ETF日線；歷史分期檢查，非未見過的盲測。</p><div style="overflow-x:auto"><table><thead><tr><th>型態</th><th>筆數</th><th>勝率</th><th>平均淨報酬</th><th>近兩年</th><th>三倍滑價</th><th>驗收</th></tr></thead><tbody>${rankRows}</tbody></table></div><a href="inverse-v2.json">完整回測 JSON</a>`:'<p>新版歷史回測尚未產出；不能把測試訊號視為策略獲利。</p>'}
      <p>手續費雙邊各0.1425%（最低20元）、反一賣出稅0.1%、單邊滑價0.05%，壓力0.15%。模擬單筆風險0.25%、部位20%上限，不重疊持倉。跳空可能超出停損。</p>
    </details>
  </article>`;
}
function extra() {
  inverseDecision();
  const etf=report?.etf,quote=original?.etf;
  const research=etf&&report?.ek!=='E0'&&etf.plan?.rule!=='E0';
  $('inverseDate').textContent=original?.date?original.date+(active()?' 收盤':' 歷史回顧'):'資料待核';
  const content=research?card({...etf,ready:false}):
    quote?`<article class="card"><div class="title"><h3>${esc(quote.name||'元大台灣50反1')} <span class="ticker">00632R</span></h3><div class="price">${fmt(quote.close)}</div></div><p>預設不顯示未通過驗收的研究買點。舊組可由上方研究策略選單手動檢視，不作交易建議。</p><div class="actions">${yahoo(quote)}<button data-action="watch" data-code="00632R" data-mode="E0">${watch['00632R']?'移除追蹤':'＋ 追蹤'}</button></div></article>`:
    '<div class="empty"><b>反一資料暫停</b><p>臺灣 50 與 00632R 至少需 26 個對齊的交易日，不以加權指數替代。</p></div>';
  $('etfBody').innerHTML=`<div class="grid">${content}<details class="panel"><summary>反一策略與風險說明</summary>
    <p>00632R 追蹤臺灣 50 的單日反向一倍。多日報酬會受複利、追蹤誤差與成本影響。</p>
    <p>反一研究僅供模擬，未啟動交易。超出參考區間則不成交。</p><button data-tab="patterns">查看型態回測</button></details></div>`;
  PickBoard.saved();
}
function display(){
  extra();calc();ShapeView.paint();
}
function tab(name) {
  PickBoard.navigate(name);
}
function calc(){
  const etf=$('side').value==='etf';
  document.querySelectorAll('.borrow').forEach(label=>{label.hidden=etf;label.querySelector('input').disabled=etf;});
  const v=Object.fromEntries(['entry','stop','target','capital','riskPct','capPct','borrowPct','days'].map(k=>[k,$(k).valueAsNumber]));
  const names=BearAction.labels(etf);
  $('entryLabel').textContent=names.entry;
  $('stopLabel').textContent=names.stop;
  $('targetLabel').textContent=names.target;
  const tied=lastRef && lastRef.etf===etf;
  const past=tied&&(lastRef.past||(lastRef.pick?!PickBoard.active(lastRef.date):!active()||lastRef.date!==report?.date));
  $('entryEdges').hidden=!tied;
  if(tied){
    for(const [key,n] of Object.entries({lo:lastRef.plan.lo,mid:lastRef.plan.entry??lastRef.close,hi:lastRef.plan.hi})){
      const b=$('entryEdges').querySelector('[data-fill-edge="'+key+'"]');
      b.querySelector('b').textContent=fmt(n);
      b.setAttribute('aria-pressed',v.entry===n);
    }
  }
  if(tied&&lastRef.rank){
    const adj=BearLeader.price(lastRef.plan.policy,lastRef.close,etf,v.entry);
    if(adj){
      $('stop').value=v.stop=adj.stop;$('target').value=v.target=adj.target;
    }
  }
  $('stop').readOnly=$('target').readOnly=!!(tied&&lastRef.rank);
  $('origin').textContent=tied?(past?'歷史試算，僅供回顧。':'')+lastRef.code+' · '+lastRef.plan.rule+' · '+lastRef.date+' 收盤帶入，原區間 '+fmt(lastRef.plan.lo)+'～'+fmt(lastRef.plan.hi)+(lastRef.rank?' 元。修改參考價會連動停損與目標，按還原範例可改成自訂。':' 元。修改不會改動燈號。'):'以下是自訂試算，範例數字不代表行情。';
  const p=Bear.size({...v,etf});
  if(!p){$('result').innerHTML='<b class="warn">確認數字與方向</b><p>'+(etf?'反一買進須符合 停損 ＜ 參考價 ＜ 目標。':'個股放空須符合 目標 ＜ 參考價 ＜ 停損。')+'</p>';return;}
  const out=BearLeader.outcome({...v,etf},p);
  const deviation=v.entry/(lastRef?.close||v.entry)-1;
  const why=[!p.lots?'預算不足一張':'',p.rr<(tied&&lastRef.pick?1:2)?(tied&&lastRef.pick?'獲利空間小於風險':'淨風報比不足 2'):'',
    !etf && !(tied&&lastRef.wave) && (v.stop/v.entry>1.04+1e-9||v.stop/v.entry<(tied&&lastRef.pick?1.0075:1.01)-1e-9)?(tied&&lastRef.pick?'停損距離超出 0.75～4%':'停損距離超出 1～4%'):'',
    [v.entry,v.target,v.stop].some(n=>BearPlans.tick(n,etf)!==n)?'價格不符合升降單位':'',
    tied&&(v.entry<lastRef.plan.lo||v.entry>lastRef.plan.hi||(!lastRef.rank&&!lastRef.pick&&Math.abs(deviation)>.01+1e-9))?'開盤超出區間，取消':'',
    tied&&!lastRef.rank&&(v.target!==lastRef.plan.target||v.stop!==lastRef.plan.stop)?'已另改目標或停損':'',
    past?'歷史試算，不適用於今日':tied&&lastRef.pick?'偏空觀察，仍須確認券源':tied&&lastRef.shape?'型態回顧，未啟動交易':tied&&!lastRef.ready?'來源未通過今日條件':''].filter(Boolean);
  $('result').innerHTML=`<h2 class="${why.length?'warn':'pos'}">${why.length?'只作試算':'風險預算可容納 '+p.lots+' 張'}</h2>
    ${out?`<div class="calc-percent"><b>達標 ${BearAction.changeText(out.gain)}</b><b>停損 ${BearAction.changeText(out.loss)}</b></div>
    <small>${p.lots?'以預算內張數':'超出預算，僅按一張'}試算，已扣成本。分母為進場金額。</small>`:''}
    <p>${why.join('，')||'需另查實際成交條件。'}</p>
    ${metrics([['預算內張數',fmt(p.lots,0)+' 張'],['名目金額',fmt(p.amount,0)],['停損估損',fmt(p.loss,0)],['達標估益',fmt(p.gain,0)],[p.lots?'淨風報比':'一張理論比',fmt(p.rr)],['單筆預算',fmt(v.capital*v.riskPct/100,0)]])}
    <small>每張停損估損 ${fmt(p.oneLotLoss,0)} 元，跳空或軋空可能擴大損失。</small>`;
}
function preset(etf){
  lastRef=null;
  [$('entry').value,$('stop').value,$('target').value]=etf?[12,11.7,12.9]:[49,50.30,45];calc();
}
function diagram(i) {
  diagramTab=i;
  const dbl=i===1,bad=i===2;
  const path=(dbl?'M14 132 L50 90 88 29 122 64 148 104 178 80 212 34 244 71':'M14 61 L50 103 84 54 118 88 147 104 179 62 208 87 239 68')+
    (bad?' 273 147 292 130 315 91 345 57':' 273 147 292 130 315 108 345 169');
  $('diagram').innerHTML=`<div class="choices">${['跌破箱底','M 頭','站回失效'].map((label,j)=>`<button data-diagram="${j}" aria-pressed="${i===j}">${label}</button>`).join('')}</div>
  <svg viewBox="0 0 364 226" role="img" aria-label="教學示意，${bad?'跌破後收復支撐，型態失效':'放量跌破，反彈受阻轉弱'}">
    <rect width="364" height="226" fill="#08141f"/>
    <path d="M12 35H352M12 69H352M12 139H352M12 173H352" stroke="#203447"/>
    <path d="M12 104H352" stroke="#ffd185" stroke-width="1.6" stroke-dasharray="5 4"/>
    <path d="${path}" stroke="#69e4ce" stroke-width="3" stroke-linejoin="round" fill="none"/>
    <g fill="#ffdb95"><circle cx="273" cy="147" r="4"/><circle cx="315" cy="${bad?91:108}" r="4"/></g>
    <g font-size="12" fill="#f2ce85"><text x="63" y="124">${dbl?'雙峰之間的頸線':'箱底支撐'}</text><text x="205" y="164">放量跌破</text><text x="347" y="${bad?35:80}" text-anchor="end">${bad?'站回，取消':'反抽受阻'}</text></g>
    ${[16,12,19,10,11,15,14,11,13,17,12,15,14,15,13,33,18,13,11,12].map((v,j)=>`<rect x="${15+j*17}" y="${216-v}" width="8" height="${v}" rx="1.5" fill="${j===15?'#ffce80':'#34576a'}"/>`).join('')}
    </svg><p>教學示意圖，無實際報價。${bad?'破位後收盤站回原支撐，原本的空方型態就失效。':dbl?'兩峰要夠接近，中間要有明顯谷底。沒跌破頸線就繼續等。':'第一根跌破先不追。等反彈碰到壓力、量縮，收盤再轉弱。'}</p>`;
}
document.addEventListener('click',async e=>{
  const btn=e.target.closest('button');if(!btn)return;
  seen=true;
  if(ShapeView.event(btn))return;
  if(btn.dataset.fillEdge&&lastRef){
    const p=lastRef.plan;
    $('entry').value={lo:p.lo,mid:p.entry??lastRef.close,hi:p.hi}[btn.dataset.fillEdge];
    calc();return;
  }
  if(Object.keys(btn.dataset).some(k=>k.startsWith('rank'))){rankEvent(btn.dataset);return;}
  const {tab:dest,action,code,filter,diagram:d,mode,demo,open}=btn.dataset;
  if(open)tab(open);
  if(demo&&BearAction.examples[demo]){
    const p=BearAction.examples[demo];
    $('side').value=p.etf?'etf':'short';preset(p.etf);tab('calc');
  }
  if(dest)tab(dest);
  if(filter){group=filter;pageSize=12;list();}
  if(d!==undefined)diagram(+d);
  if(!action)return;
  const r=lookup(code,mode);
  if(action==='watch'){
    const removing=!!watch[code];
    if(removing)delete watch[code];
    else if(r)watch[code]={code,name:r.name,rule:r.plan.rule,date:report.date,score:r.score,stage:r.stage,close:r.close};
    try{localStorage.setItem(memoKey,JSON.stringify(watch));toast(removing?'已移除追蹤':'已在此裝置追蹤');}
    catch{toast('瀏覽器未開放儲存，只能暫存本次');}
    extra();
  }
  if(!r)return;
  const ref=referenceFor(r);
  if(action==='calc'&&ref&&(r.etf?r.plan.rule!=='E0':false)){
    $('side').value=r.etf?'etf':'short';
    $('entry').value=ref.entry;$('target').value=r.plan.target;$('stop').value=r.plan.stop;
    lastRef={...r,etf:!!r.etf,date:report.date,past:ref.past};tab('calc');calc();
  }
  if(action==='copy')await copy([
    `阿波空方研究｜${report.date} ${active()?'收盤':'歷史，暫停判讀'}`,
    `${r.code} ${r.name}　收盤 ${fmt(r.close)}　${r.score}/5 燈`,
    ref?ref.summary:'沒有可核實的完整價位。',
    BearAction.edgeSummary(ref,BearLeader.edges(ref,r)),
    ref?ref.method+ref.exit+' 淨風報比 '+fmt(ref.rr)+'。':'',
    ref?.past?r.pattern+' · 當時的條件僅供回顧':r.pattern+' · '+r.stage+' · '+r.reason,
    r.rank?'策略十年勝率 '+fmt(r.rank.full.win_rate)+'%，平均淨報酬 '+delta(r.rank.full.mean_ret)+'。':'',
    ref&&r.plan.lots===0?'預設風險或部位上限不足一張。':'',
    ...r.lights.map((l,i)=>names(r)[i]+' '+(l.pass?'通過':l.pass===null?'待核':'未過')+'｜'+l.detail),
    r.etf?'單日反向，未確認次日開盤。':'未核券源與回補限制。僅供研究。'
  ].filter(Boolean).join('\n'));
});
$('query').oninput=()=>{
  seen=true;pageSize=12;group='all';
  if(initialCode){const url=new URL(location.href);url.searchParams.delete('code');history.replaceState(null,'',url);}
  if($('query').value.trim()&&report&&report.sk!=='S0'&&
    !report?.rows.some(r=>(r.code+r.name).includes($('query').value.trim()))){
     chosenStock='S0';selectView(true);toast('研究組無此標的，已切回原版全市場');
  }
  list();
};
$('shape').onchange=()=>{pageSize=12;group='all';list();};
$('more').onclick=()=>{pageSize+=12;list();};
$('form').onsubmit=e=>e.preventDefault();
$('form').oninput=calc;
$('side').onchange=()=>preset($('side').value==='etf');
$('reset').onclick=()=>{$('form').reset();preset(false);};
$('prompt').onclick=async()=>{try{await copy(await get('PROMPT.md','text'));}catch{toast('請從右側開啟全文');}};
PickBoard.mount();
let wasOpen=active();
function recheck(){
  if(wasOpen!==active()){
    wasOpen=active();display();
  }
}
setInterval(recheck,30000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)recheck();});
