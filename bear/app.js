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
  // A token-driven data commit may reach raw GitHub before Pages rebuilds.
  const remote=raw+'bear/report.json';
  let r=await get(remote).catch(()=>null);
  if(!valid(r) || !BearModel.tradeWindow(r.date)){
    const site=await get('report.json').catch(()=>null);
    if(valid(site) && (!valid(r)||site.date>=r.date)) r=site;
  }
  if(valid(r))return r;
  let fallback=await get('../data/latest.json').catch(()=>get(raw+'data/latest.json'));
  return BearModel.build(fallback);
}
let study=null,original=null,chosenStock='',chosenEtf='',seen=false;
const requested=new URLSearchParams(location.search).get('rule');
if(/^S[0-5]$/.test(requested))chosenStock=requested;
if(/^E[0-5]$/.test(requested))chosenEtf=requested;
const hasResearch=()=>!!(original&&study&&original.experiments?.asOf===original.date);
function variant(s,key){
  if(!s||!key||key.endsWith('0')||!hasResearch())return s;
  const x=original.experiments;
  return BearPlans.alternative(s,(s.etf?x.etf:x.stocks?.[s.code])?.[key],key,study);
}
function selectView(reset=false){
  if(!original)return;
  const x=hasResearch()?original.experiments:null;
  const stock=Object.keys(x?.stocks||{}).length>0,etf=!!x?.etf?.E1;
  const picked=study?.picks.stock.key;
  if(!chosenStock&&stock)chosenStock=original.rows.some(r=>r.ready)?'S0':picked;
  const sk=stock?chosenStock:'S0',ek=etf&&chosenEtf?chosenEtf:'E0';
  const rows=sk==='S0'?original.rows:original.rows.map(s=>variant(s,sk)).filter(Boolean)
    .sort((a,b)=>Number(b.ready)-Number(a.ready)||Number(!!b.plan.lo)-Number(!!a.plan.lo)||b.score-a.score||a.code.localeCompare(b.code));
  report={...original,rows,etf:variant(original.etf,ek)};
  if(reset){
    pageSize=12;group=!$('query').value&&rows.some(s=>s.liquid&&s.score>=3)?'ideas':'all';
    $('shape').value='';
  }
  $('shape').hidden=sk!=='S0';
  function selector(prefix,enabled,key,node){
    if(!enabled){$(node).innerHTML='';return;}
    const opts=Array.from({length:6},(_,i)=>prefix+i).map(k=>
      `<option value="${k}" ${k===key?'selected':''}>${k}　${esc(study.results[k].name)}</option>`).join('');
    const m=study.results[key].full,base=key.endsWith('0');
    const count=prefix==='S'?rows.length+' 檔有完整研究資料。':'';
    const hint=base?'原版五燈僅供模擬。':count+'灰框只供試算。'+(m.mean_ret<0?'這組扣成本後平均虧損，即使五燈全亮也不進場。':'沒有通過驗收不得進場。');
    $(node).innerHTML=`<div class="mode"><label>切換策略<select id="rule${prefix}" aria-label="${prefix==='S'?'個股':'反一'}研究版本">${opts}</select></label>
      <div><b>十年 ${m.n} 筆　勝率 ${fmt(m.win_rate)}%　平均 ${delta(m.mean_ret)}</b><p>${hint}</p></div></div>`;
    $('rule'+prefix).onchange=e=>{
      if(prefix==='S')chosenStock=e.target.value;else chosenEtf=e.target.value;
      const url=new URL(location.href);
      url.searchParams.set('rule',e.target.value);
      history.replaceState(null,'',url);
      selectView(true);display();
    };
  }
  selector('S',stock,sk,'stockMode');
  selector('E',etf,ek,'etfMode');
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
  const el=$('studyHint');el.hidden=!study||!original;
  if(el.hidden)return;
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

async function load() {
  if($('refresh').disabled)return;
  if(!study)loadStudy();
  $('refresh').disabled=true;$('refresh').textContent='核對中…';
  try {
    const r=await read();
    if(!valid(r)||report && r.date<report.date)throw Error('快照無法驗證');
    const changed=r.date!==report?.date;
    original={...r,rows:r.rows.map(BearPlans.original),etf:r.etf?BearPlans.original(r.etf):null};
    readOK=true;selectView(changed);
    if(lastRef)lastRef=null;

  } catch {readOK=false;}
  $('refresh').disabled=false;$('refresh').textContent='重新掃描';
  display();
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
  else if(!active()){title='歷史快照，暫停判讀';sub='尚無台北當日完整收盤。休市、盤中或資料落後時，只瀏覽舊結果。';}
  else if(!m.ready){title='資料暫停';sub='臺灣 50 日線不足，個股只看初篩，暫停空方候選。';}
  else if(!m.weak){title='空手觀察';sub=m.close>=m.ma5?'臺灣 50 仍在 5 日線附近或上方，等收盤跌破再看。':'等 5 日線低於月線，且月線下彎。';}
  else if(!t.normal){title='風險資料待核';sub='處置名單未與收盤對齊，個股暫停列入候選。';}
  else if(count || etf?.ready){title=count?count+' 檔待核券源':'反一等次日驗價';sub='個股需先核券源與回補限制。反一另查隔日開盤與成本。';}
  else {title='空手，等反抽失敗';sub='大盤符合空方條件，個股與反一還未通過全部門檻。';}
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
    <small>近 ${a.length} 日收盤走勢 · 以最新收盤為基準</small>`;
}
function card(r,track=false) {
  const key=r.code,captions=names(r),signal=active()&&r.ready,saved=watch[key];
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
    ${r.captions&&active()&&!signal?'':`<p>${esc(checkList)}</p>`}
    ${BearAction.render(r,active())}
    ${active()&&r.plan.rule==='S4'&&r.plan.lo?`<details class="compareExit"><summary>比較兩日近目標 · 事後研究</summary><p>沿用上方試算賣出區間與停損，將買回目標改為 ${fmt(BearPlans.tick(r.close*.975,false,false))} 元。進場算第 1 天，兩天未觸價則在下一個可交易日開盤回補。此變體放寬風報比，無進場訊號。</p></details>`:''}
    <details ${r.etf?'open':''}><summary>逐燈依據${r.trace?.length?'與走勢':''}</summary>${spark(r.trace)}${detail}</details>
    <div class="actions"><button data-action="watch" data-code="${key}" data-mode="${r.plan.rule}">${saved?'移除追蹤':'＋ 追蹤'}</button>
    ${r.plan?.lo&&active()?`<button data-action="calc" data-code="${key}" data-mode="${r.plan.rule}">帶入試算</button>`:''}<button data-action="copy" data-code="${key}" data-mode="${r.plan.rule}">複製分析</button></div>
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
  const query=$('query').value.trim().toLowerCase(),shape=$('shape').value;
  const filter=groups.find(g=>g[0]===group)[2];
  const found=rows.filter(s=>filter(s) && (!shape||s.pattern===shape||s.stage===shape) && (s.code+s.name).toLowerCase().includes(query));
  $('listTitle').innerHTML=`<span>${found.length} 檔 · ${group==='all'?'依流動性、燈數排序':'已篩流動性'}</span><span>亮燈通過　灰燈未過　虛線待核</span>`;
  const partial=report && !report.stats.checked?'<div class="empty"><b class="warn">只顯示前兩燈</b><p>未取得完整的空方日線報告，暫用主升段同日均線與動能初篩。量能、型態及風報比先留空。</p></div>':'';
  $('list').innerHTML=partial+(found.length?found.slice(0,pageSize).map(r=>card(r)).join(''):`<div class="empty"><b>${report?'這組條件目前沒有結果':'等候完整行情'}</b><p>${report?'可以切回全部，或到下方看型態圖解。':'資料暫停時不顯示候選。'}</p></div>`);
  $('more').hidden=pageSize>=found.length;
}
function extra() {
  const etf=report?.etf;
  $('etfBody').innerHTML=`<div class="grid">${etf?card(etf):'<div class="empty"><b>反一資料暫停</b><p>臺灣 50 與 00632R 至少需 26 個對齊的交易日，不以加權指數替代。</p></div>'}
    <div class="panel"><h2>反一看自己的價格</h2>
    <p>00632R 追蹤臺灣 50 的單日反向一倍。多日報酬會受複利、追蹤誤差與成本影響，僅作短期研究。</p>
    <p>${etf?.plan?.rule==='E0'?'原版等指數破底、反彈站不回去，再看反一是否站穩 5 日線和月線。模擬停損 −2.5%，目標 +7.5%。':'研究組以反一收盤價試算停損 −1.8%、目標 +5.5%，詳細條件看逐燈依據。'}</p>
    <p>全亮後仍要比對下一交易日開盤，偏離超過 1% 或扣成本後風報比低於 2 就取消。價位試算不代表實際成交。</p></div></div>`;
  const saved=Object.values(watch);
  $('nwatch').textContent=saved.length?' '+saved.length:'';
  $('saved').innerHTML=saved.length?saved.map(w=>{
    const latest=lookup(w.code,w.rule);
    return latest?card(latest,true):`<div class="panel">${esc(w.code)} · ${esc(w.date)} 追蹤，最新行情待核<div class="actions"><button data-action="watch" data-code="${esc(w.code)}">移除追蹤</button></div></div>`;
  }).join(''):'<div class="empty"><b>還沒有追蹤標的</b><p>在個股或反一卡片按「＋ 追蹤」，就能保留當時的燈號與收盤。</p></div>';
}
function display(){
  summary();studyHint();list();extra();calc();
  const open=$('lesson').querySelector('details')?.open;
  $('lesson').innerHTML=BearAction.overview(report,active());
  if(open)$('lesson').querySelector('details').open=true;
}
function tab(name) {
  if(!['stocks','inverse','calc','watch','study'].includes(name))return;
  $('lesson').hidden=!['stocks','inverse'].includes(name);
  if(location.hash!=='#'+name)history.replaceState(null,'','#'+name);
  document.querySelectorAll('[data-tab]').forEach(btn=>{
    const on=name===btn.dataset.tab;
    btn.setAttribute('aria-pressed',on);$(btn.dataset.tab).hidden=!on;
  });
  if(seen)document.querySelector('nav').scrollIntoView();
}
function calc(){
  const etf=$('side').value==='etf';
  document.querySelectorAll('.borrow').forEach(label=>{label.hidden=etf;label.querySelector('input').disabled=etf;});
  const v=Object.fromEntries(['entry','stop','target','capital','riskPct','capPct','borrowPct','days'].map(k=>[k,$(k).valueAsNumber]));
  const tied=lastRef && lastRef.etf===etf;
  $('origin').textContent=tied?lastRef.code+' · '+lastRef.plan.rule+' · '+lastRef.date+' 收盤帶入，原區間 '+fmt(lastRef.plan.lo)+'～'+fmt(lastRef.plan.hi)+' 元。修改不會改動燈號。':'以下是自訂試算，範例數字不代表行情。';
  const p=Bear.size({...v,etf});
  if(!p){$('result').innerHTML='<b class="warn">確認數字與方向</b><p>'+(etf?'反一買進須符合 停損 ＜ 參考價 ＜ 目標。':'個股放空須符合 目標 ＜ 參考價 ＜ 停損。')+'</p>';return;}
  const deviation=v.entry/(lastRef?.close||v.entry)-1;
  const why=[!p.lots?'預算不足一張':'',p.rr<2?'淨風報比不足 2':'',
    !etf && (v.stop/v.entry>1.04+1e-9||v.stop/v.entry<1.01-1e-9)?'停損距離超出 1～4%':'',
    [v.entry,v.target,v.stop].some(n=>BearPlans.tick(n,etf)!==n)?'價格不符合升降單位':'',
    tied&&(v.entry<lastRef.plan.lo||v.entry>lastRef.plan.hi||Math.abs(deviation)>.01+1e-9)?'開盤超出區間，取消':'',
    tied&&(v.target!==lastRef.plan.target||v.stop!==lastRef.plan.stop)?'已另改目標或停損':'',
    tied&&(!active()||lastRef.date!==report?.date||!lastRef.ready)?'來源未通過今日條件':''].filter(Boolean);
  $('result').innerHTML=`<h2 class="${why.length?'warn':'pos'}">${why.length?'只作試算':'風險預算可容納 '+p.lots+' 張'}</h2>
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
    else if(r)watch[code]={code,rule:r.plan.rule,date:report.date,score:r.score,stage:r.stage,close:r.close};
    try{localStorage.setItem(memoKey,JSON.stringify(watch));toast(removing?'已移除追蹤':'已在此裝置追蹤');}
    catch{toast('瀏覽器未開放儲存，只能暫存本次');}
    list();extra();
  }
  if(!r)return;
  if(action==='calc'&&r.plan?.lo&&active()){
    $('side').value=r.etf?'etf':'short';
    $('entry').value=r.close;$('target').value=r.plan.target;$('stop').value=r.plan.stop;
    lastRef={...r,etf:!!r.etf,date:report.date};tab('calc');calc();
  }
  if(action==='copy')await copy([
    `阿波空方研究｜${report.date} ${active()?'收盤':'歷史，暫停判讀'}`,
    `${r.code} ${r.name}　收盤 ${fmt(r.close)}　${r.score}/5 燈`,
    r.pattern+' · '+r.stage+' · '+r.reason,
    ...r.lights.map((l,i)=>names(r)[i]+' '+(l.pass?'通過':l.pass===null?'待核':'未過')+'｜'+l.detail),
    active()&&r.plan?.lo?`${r.ready?'模擬候選':'假設試算，未啟動'}｜${r.etf?'反一買進':'個股放空'} ${fmt(r.plan.lo)}～${fmt(r.plan.hi)} 元，次日開盤超區取消。停損 ${fmt(r.plan.stop)}，目標 ${fmt(r.plan.target)}，參考淨風報比 ${fmt(r.plan.rr)}。${r.plan.hold} 個交易日都未觸價，在下一個可交易日開盤退出。`:'沒有啟用的價位。',
    r.etf?'單日反向，未確認次日開盤。':'未核券源與回補限制。僅供研究。'
  ].filter(Boolean).join('\n'));
});
$('refresh').onclick=load;
$('query').oninput=()=>{
  seen=true;pageSize=12;group='all';
  if($('query').value.trim()&&chosenStock&&chosenStock!=='S0'&&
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
let wasOpen=false;
function recheck(){if(wasOpen!==active()){wasOpen=active();display();}}
setInterval(recheck,30000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)recheck();});
addEventListener('hashchange',()=>tab(location.hash.slice(1)||'stocks'));
tab(location.hash.slice(1));diagram(0);calc();extra();load().then(()=>{wasOpen=active();});
