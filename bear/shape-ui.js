/* Pattern replay: use recorded candles, never estimate OHLC from a trace. */
const ShapeView = (()=>{
  const params = new URLSearchParams(location.search);
  let side=params.get('side')==='etf'?'etf':'stock',key=params.get('pattern')||'';
  if(/^I[1-6]$/.test(key))side='etf';
  let index=Math.max(0,Math.trunc(Number(params.get('trade'))||0)),reveal=true;
  let dataset=null, chartToken=0, logToken=0, snapshot=null, plans=[], dates=[], pending=false;
  const pages=new Map(), codeOK=x=>/^(?:\d{4}|00632R)$/.test(x);
  const dateOK=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x))&&new Date(x).toISOString().slice(0,10)===x;
  const keyOK=k=>/^(M[1-5]|I[1-6])$/.test(k);
  const rate=m=>Number.isFinite(m?.win_rate)?fmt(m.win_rate)+'%':'—';
  const net=n=>`<b class="${n>0?'pos':n<0?'up':''}">${delta(n)}</b>`;
  const tiny=m=>m.n>0&&(m.n<100||m.days<60);
  const chosen=()=>Object.values(dataset?.results||{}).filter(v=>v.side===side)
    .sort((a,b)=>(b.full.win_rate??-1)-(a.full.win_rate??-1)||b.full.n-a.full.n||a.key.localeCompare(b.key));
  const fromSite=path=>get(path).catch(()=>get(raw+'bear/'+path));
  const note='<p class="shape-note">目前僅供研究，沒有下單。先看目標與停損，再核對過去每筆平均損益。</p>';
  const saveButton=(label,day)=>`<button class="shape-save" data-save-chart="${esc(label+'-'+day)}">儲存 K 線圖 ↓</button>`;
  function fromBars(row,ref,bars,day){
    if(!Array.isArray(bars)||bars.at(-1)?.[0]!==day||!Number.isFinite(row.close)||
       !Number.isFinite(bars.at(-1)?.[4])||Math.abs(bars.at(-1)[4]-row.close)>.00501)return '';
    const t={signal_date:day,entry:ref?.entry??row.close};
    if(ref)Object.assign(t,{target:ref.target,stop:ref.stop,lo:row.plan.lo,hi:row.plan.hi});
    if(row.shape)t.level=row.plan.level;
    const image=BearChart.render(bars,t,!!row.etf);
    return image?`<div class="shape-pic">${image}${saveButton(row.code+' '+(row.shape||row.plan?.rule||''),day)}</div>`:'';
  }
  function live(row,ref){
    const x=original?.experiments;
    if(!readOK||!row.history||!x||x?.asOf!==original.date||x.shapeVersion!==1)return '';
    return fromBars(row,ref,x.shapeCharts?.[row.code],original.date);
  }
  async function init(){
    if(pending)return;
    pending=true;
    try{
      const v=await fromSite('shapes.json');
      if(v?.charts!==1||v.version!==1||v.pageSize!==20||!dateOK(v.to_date)||!dateOK(v.from_date)||
         Object.keys(v.results||{}).length!==11||!Object.entries(v.results).every(([k,r])=>
            keyOK(k)&&r?.key===k&&r.side===(k[0]==='M'?'stock':'etf')&&r.min_rr===2&&
            Number.isInteger(r.recordCount)&&r.recordCount>=0&&r.recordCount===r.full?.n))throw Error();
      dataset=v;
      paint();
    }catch{if(!dataset)$('patterns').innerHTML='<p class="empty">型態圖冊暫時無法讀取，請按「重新掃描」。</p>';}
    finally{pending=false;}
  }
  async function refreshDates(){
    const url='shape-log/index.json';
    try{
      const d=await get(raw+'bear/'+url).catch(()=>get(url));
      if(Array.isArray(d)){dates=d.filter(day=>dateOK(day)&&original?.date&&day<=original.date);dateList();}
    }catch{/* A new installation has no frozen dates until its first close. */}
  }
  function dateList(){
    const select=$('shapeDays');
    if(!select)return;
    select.hidden=!dates.length;
    select.innerHTML='<option value="">最新盤後</option>'+dates.map(d=>`<option value="${d}">${d} 留圖</option>`).join('');
    select.value=snapshot?.date||'';
  }
  async function frozen(day){
    const token=++logToken;
    if(!day){snapshot=null;paint();return;}
    if(!dates.includes(day))return;
    try{
      const path='shape-log/'+day+'.json';
      const d=await get(raw+'bear/'+path).catch(()=>get(path));
      if(!d||d.date!==day||!Array.isArray(d.signals))throw Error();
      if(logToken===token){snapshot=d;paint();}
    }catch{if(token===logToken){dateList();toast('這天的留圖暫時讀不到');}}
  }
  function journal(){
    const x=original?.experiments,day=snapshot?.date||original?.date;
    const synced=readOK&&dateOK(day)&&original?.market?.ready&&x?.asOf===day&&x.shapeVersion===1&&x.shapes;
    plans=[];
    if(!snapshot&&!synced)return '<p class="shape-note">收盤型態尚待核對，下方可看十年歷史交易。</p>';
    const etf=side==='etf';
    const list=snapshot?snapshot.signals.map(s=>({...s,history:true,etf:s.code==='00632R'}))
      :[...(original.rows||[]),original.etf].filter(Boolean);
    for(const rule of chosen()){
      for(const stock of list){
        if(!stock||!codeOK(stock.code)||!stock.history||(stock.code==='00632R')!==etf)continue;
        const pp=snapshot?stock.plans:x.shapes[stock.code];
        const p=Array.isArray(pp)?pp.find(p=>p.key===rule.key):null;
        if(!p||p.entry!==stock.close||!Number.isFinite(p.level)||!(etf?p.lo>p.level:p.hi<p.level))continue;
        const r={...stock,etf,shape:rule.key,ready:false,stage:'研究觀察',
           plan:{...p,rule:rule.key,preview:true,enabled:false}};
        const ref=BearAction.priceReference(r,{date:day,verified:true,current:active()&&day===original?.date});
        const edges=BearLeader.edges(ref,r);
        if(!edges?.every(q=>q.lots>0&&q.gain>=-2*q.loss-1e-7))continue;
        plans.push({rule,r,day,ref,edges,bars:snapshot?stock.bars:x.shapeCharts?.[stock.code],saved:!!snapshot});
      }
    }
    const label=snapshot?'當日留圖':active()?'收盤':'歷史收盤';
    const head=`<div class="shape-label">${day} ${label} · ${plans.length} 組符合型態與風報比</div>`;
    if(!plans.length)return head+'<p class="shape-note">這天沒有符合條件的價位。下方是歷史回測。</p>';
    return head+'<div class="grid">'+plans.map(({rule,r,ref,edges,bars,saved},i)=>`<article class="card shape-hit">
       <div class="row"><h3>${esc(r.name)} ${esc(r.code)}</h3><b class="warn">${saved||ref.past?'歷史留圖':'僅供試算'}</b></div>
       <b>${esc(rule.name)}</b>　${rate(rule.full)} · ${fmt(rule.full.n,0)} 筆 · 平均 ${net(rule.full.mean_ret)}
       ${fromBars(r,ref,bars,day)}
       ${BearAction.edgeTable(ref,edges)}
       <p class="shape-note">次日開盤超出區間就取消。最長觀察 ${ref.hold??r.plan.hold} 個交易日，期滿後下次可交易開盤退出。</p>
       <div class="actions">${yahoo(r)}<button data-shape-calc="${i}">帶入試算</button></div>
     </article>`).join('')+'</div>';
  }
  function rank(rows){
    return `<div class="shape-board"><div class="shape-cols shape-thead"><span>排名</span><span>型態</span><span>筆數</span><span>勝率 ↓</span><span>平均淨報酬</span></div>
      ${rows.map((r,i)=>`<button class="shape-cols shape-row" data-rule="${r.key}" aria-pressed="${r.key===key}">
      <span>${r.full.n?i+1:'—'}</span><span>${esc(r.name)}${tiny(r.full)?'<small>樣本少</small>':''}</span><span>${fmt(r.full.n,0)}</span><b>${rate(r.full)}</b>${net(r.full.mean_ret)}</button>`).join('')}</div>`;
  }
  function rules(r){
    return `<details class="shape-rules"><summary>怎麼認型態、怎麼算目標？</summary>
      <p>${esc(r.rule)}</p><p>十年中有 ${r.full.years} 年賺錢。最近兩年共 ${r.test.n} 筆，平均 ${net(r.test.mean_ret)}。十年滑價放大三倍後平均 ${net(r.full.stress)}。</p>
      <p>${r.qualified?'通過回顧條件，仍須新資料驗證。':'未通過穩定獲利條件。'}</p>
      ${r.controls.map(c=>`<p>${c.min_rr?'獲利至少同風險一樣高':'不設倍數門檻'} · ${c.full.n} 筆 · 勝率 ${rate(c.full)} · 平均 ${net(c.full.mean_ret)}</p>`).join('')}
      </details>`;
  }
  function paint(){
    if(!dataset||location.hash!=='#patterns')return;
    const rows=chosen();
    const r=rows.find(v=>v.key===key)||rows[0];
    key=r.key;
    if(index<0||index>=r.recordCount)index=0;
    $('patterns').innerHTML=`<div class="shape-tabs"><button data-pattern-side="stock" aria-pressed="${side==='stock'}">個股放空</button>
      <button data-pattern-side="etf" aria-pressed="${side==='etf'}">買進反一</button>
      <select aria-label="每日型態紀錄" id="shapeDays" hidden></select></div>
      <div id="shapeToday">${journal()}</div>
      <h2>型態勝率榜 <small>十年 · 點一列看 K 線</small></h2>
      ${rank(rows)}
      <div id="shapeReplay" class="panel"></div>
      <details class="shape-rules"><summary>回測期間與交易明細</summary>
        <p>${dataset.from_date} 至 ${dataset.to_date}，${fmt(dataset.stocks,0)} 檔個股與 00632R。以 2026/12/21 的股票名單回溯，有存活者偏差，未核實歷年券源。扣除預設手續費、稅、滑價及放空券費。反一使用本身成交價，合併停牌缺日不補值。</p>
        <p>訊號日收盤才定型，次日開盤落在區間、結構有效且預估淨利至少是風險兩倍才計入。若同日觸及目標和停損，按停損優先。不同型態可能重疊。當日留圖只保存首次核驗的訊號，不計為已成交。</p>
        <p>這是已看過歷史資料後的研究。榜上勝率按扣成本後賺錢筆數計算，平均淨報酬包含虧損。明細的 R2 是榜上規則，R1／R0 為放寬條件的對照組。</p>
        <a href="shape-trades.csv.gz" download>下載逐筆回測 CSV（gzip） ↗</a>　<a href="shapes.json">查看完整統計 ↗</a>
      </details>${note}`;
    dateList();
    replay();
  }
  function url(){
    const u=new URL(location.href);
    u.searchParams.set('side',side);u.searchParams.set('pattern',key);u.searchParams.set('trade',index);
    history.replaceState(null,'',u);
  }
  async function replay(){
    const token=++chartToken;
    const r=dataset.results[key],n=r.recordCount, el=$('shapeReplay');
    if(!el)return;
    const info=`<h2>${esc(r.name)} <small>歷史模擬</small></h2>`;
    if(!n){el.innerHTML=info+'<p>沒有符合條件的已完成交易。</p>'+rules(r);return;}
    const chunk=Math.floor(index/dataset.pageSize);
    const path='shape-bars/'+key+'-'+chunk+'.json';
    if(!pages.has(path))el.innerHTML=info+'正在讀取逐筆 K 線…';
    try{
      const pack=pages.get(path)||await fromSite(path);
      if(token!==chartToken)return;
      if(pack?.key!==key||pack.total!==n||pack.offset!==chunk*dataset.pageSize||!Array.isArray(pack.trades))throw Error();
      const t=pack.trades[index-pack.offset],etf=r.side==='etf';
      if(!Array.isArray(t.before)||!Array.isArray(t.after)||!dateOK(t.signal_date)||
         !/^(?:\d{4}\.TWO?|00632R\.TW)$/.test(t.symbol))throw Error();
      pages.set(path,pack);
      const ref={signal_date:t.signal_date,entry:t.reference,target:t.target,stop:t.stop,level:t.level,lo:t.lo,hi:t.hi};
      const plot=reveal?BearChart.render(t.before.concat(t.after),t,etf):BearChart.render(t.before,ref,etf);
      if(!plot)throw Error();
      const id=t.symbol.split('.')[0];
      const name=(etf?original?.etf:original?.rows?.find(v=>v.code===id))?.name;
      el.innerHTML=info+`<div class="shape-nav"><button data-step="-1" ${index===0?'disabled':''}>較新</button>
       <b>${index+1} / ${n}</b><button data-step="1" ${index===n-1?'disabled':''}>較早</button></div>
       <div class="shape-label">${esc(name||'')} ${id} · ${t.signal_date} 收盤</div>
       <div class="shape-pic">${plot}<div class="shape-tabs"><button class="primary" data-reveal="1">${reveal?'只看訊號當天':'揭曉買賣結果'}</button>
       ${saveButton(id+' '+r.name+(reveal?' 歷史模擬':' 訊號當天'),t.signal_date)}</div></div>
       <p>${etf?'買入':'放空'}區間 ${fmt(t.lo)}～${fmt(t.hi)} 元　目標 ${fmt(t.target)}　停損 ${fmt(t.stop)}</p>
       ${reveal?`<p>扣成本後 ${net(t.ret)} · 模擬 ${t.lots} 張，淨損益 ${fmt(t.net,0)} 元</p>`:'<p class="warn">隱藏了訊號日之後的 K 線。這些案例來自已完成的模擬交易。</p>'}
       ${rules(r)}`;
    }catch{
      if(token===chartToken)el.innerHTML=info+'<p>這筆圖表無法核對，暫停顯示。</p><button data-shape-retry="1">重新讀取</button>'+rules(r);
    }
  }
  function save(btn){
    const svg=btn.closest('.shape-pic')?.querySelector('svg');
    if(!svg)return;
    const title=btn.dataset.saveChart;
    const h=svg.viewBox.baseVal.height;
    const source=`<svg xmlns="http://www.w3.org/2000/svg" width="1170" height="${(h+42)*3}" viewBox="0 0 390 ${h+42}"><rect width="390" height="${h+42}" fill="#091723"/><text x="10" y="27" fill="#e7f1fa" font-size="16" font-family="sans-serif">${esc(title)}</text><g transform="translate(0,42)">${svg.innerHTML}</g></svg>`;
    const img=new Image(),src=URL.createObjectURL(new Blob([source],{type:'image/svg+xml;charset=utf-8'}));
    img.onload=()=>{
      const c=document.createElement('canvas');c.width=img.naturalWidth;c.height=img.naturalHeight;
      c.getContext('2d').drawImage(img,0,0);URL.revokeObjectURL(src);
      c.toBlob(b=>{
        if(!b){toast('無法產生圖片');return;}
        const a=document.createElement('a');a.download=title+'.png';a.href=URL.createObjectURL(b);a.click();
        setTimeout(()=>URL.revokeObjectURL(a.href),30000);
      });
    };
    img.onerror=()=>{URL.revokeObjectURL(src);toast('圖片無法儲存');};
    img.src=src;
  }
  function event(btn){
    const d=btn.dataset;
    if(d.saveChart){save(btn);return true;}
    if(d.patternSide||d.rule){
      if(d.patternSide)side=d.patternSide==='etf'?'etf':'stock';
      key=d.rule||chosen()[0].key;index=0;reveal=true;url();paint();
      if(d.rule)$('shapeReplay')?.scrollIntoView({block:'start'});return true;
    }
    if(d.reveal||d.step||d.shapeRetry){
      if(d.reveal)reveal=!reveal;
      if(d.step)index=Math.max(0,Math.min(dataset.results[key].recordCount-1,index+Number(d.step)));
      url();replay();return true;
    }
    if(d.shapeCalc!==undefined){
      const p=plans[Number(d.shapeCalc)];
      if(p){
        $('side').value=p.r.etf?'etf':'short';
        $('entry').value=p.ref.entry;$('target').value=p.ref.target;$('stop').value=p.ref.stop;
        lastRef={...p.r,date:p.day,past:p.ref.past||p.saved};
        tab('calc');calc();
      }
      return true;
    }
    return false;
  }
  document.addEventListener('change',e=>{if(e.target.id==='shapeDays')frozen(e.target.value);});
  return {init,paint,event,live,refreshDates};
})();

