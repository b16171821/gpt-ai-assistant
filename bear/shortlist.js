/* Stock returns are per name, not a strategy-wide rate. */
const PickBoard=(()=>{
  const landing=location.hash.slice(1);
  const routes=['picks','inverse','calc','watch','optimization','patterns','rank','study'];
  const researchRoutes=['inverse','optimization','patterns','rank','study'];
  const normalize=name=>routes.includes(name)?name:'picks';
  const initial=new URL(location.href);
  if(initial.searchParams.has('view')){
    initial.searchParams.delete('view');history.replaceState(null,'',initial);
  }
  const openChart=new Set();
  let data=null, rows=[], order='win', page='picks', current=false, busy=false, researchAttempt=false, researchLoad=null;
  const dateOK=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s))&&
      new Date(s).toISOString().slice(0,10)===s;
  const reasons=['B20','B60','F','M','H','T','R','W'];
  function validFile(d){
    return d?.version===2&&dateOK(d.date)&&dateOK(d.from_date)&&d.from_date<d.date&&
      Array.isArray(d.rows)&&d.counts?.shown===d.rows.length&&d.counts.checked>0&&d.counts.checked>=d.rows.length&&
      new Set(d.rows.map(v=>v?.code)).size===d.rows.length&&Number.isFinite(d.qualified);
  }
  function passes(r,day){
    const s=r?.stats,p=r?.plan,m=r?.model;
    if(!p||!s||!m||!/^\d{4}$/.test(r.code)||!['上市','上櫃'].includes(r.market)||!reasons.includes(p.key)||
       !['watch','validated'].includes(r.status)||(r.status==='validated'&&m.qualified!==true)||
       !Number.isSafeInteger(s.n)||s.n<0||!Number.isSafeInteger(s.wins)||s.wins<0||s.wins>s.n||
       (s.n?(!Number.isFinite(s.win_rate)||Math.abs(100*s.wins/s.n-s.win_rate)>.00002||!Number.isFinite(s.mean_ret)):(s.win_rate!==null||s.mean_ret!==null))||
       !Number.isFinite(r.close)||r.close<=0||!Array.isArray(r.bars)||r.bars.length!==100||r.bars.at(-1)?.[0]!==day||
       Math.abs(r.bars.at(-1)[4]-r.close)>.00501)return false;
    return [p.lo,p.hi,p.entry,p.stop,p.target,p.gain,p.gainTop,p.risk,p.riskTop].every(Number.isFinite)&&
      p.target>0&&p.target<p.lo&&p.lo<=p.entry&&p.entry<=p.hi&&p.hi<p.stop&&
      [15,20,25,30,40].includes(p.grossTarget)&&[20,40,60].includes(p.hold)&&p.gain>0&&p.risk<0;
  }
  const rank=(a,b)=>{
    const quality=r=>Number(r.status==='validated')*8+Number(r.model.researchReady)*4+Number(r.stats.n>=5&&r.stats.mean_ret>0)*2+Number(r.stats.n>=5);
    const win=(b.stats.win_rate??-1)-(a.stats.win_rate??-1),gain=b.plan.gain-a.plan.gain;
    return quality(b)-quality(a)||(order==='gain'?gain||win:win||gain)||a.code.localeCompare(b.code);
  };
  function ensureResearch(force=false){
    if(researchLoad)return researchLoad;
    if(researchAttempt&&!force)return Promise.resolve();
    researchAttempt=true;
    researchLoad=load().catch(()=>{}).finally(()=>{researchLoad=null;});
    return researchLoad;
  }
  function switchTo(name,scroll=false,push=false){
    page=normalize(name);
    const group=['picks','inverse'].includes(page)?'picks':researchRoutes.includes(page)?'patterns':page;
    for(const id of routes)$(id).hidden=id!==page;
    $('stocks').hidden=true;
    for(const b of document.querySelectorAll('[data-slim-tab]'))b.setAttribute('aria-pressed',String(b.dataset.slimTab===group));
    for(const b of document.querySelectorAll('#selectNav [data-tab],#researchNav [data-tab]'))
      b.setAttribute('aria-pressed',String(b.dataset.tab===page));
    $('selectNav').hidden=group!=='picks';
    $('researchNav').hidden=group!=='patterns';
    $('strictReview').hidden=page!=='patterns';
    $('archiveLink').hidden=page!=='study';
    document.querySelector('main').classList.toggle('show-rank',page==='rank');
    document.querySelector('main').classList.toggle('show-patterns',page==='patterns');
    if(location.hash!=='#'+page)history[push?'pushState':'replaceState'](null,'','#'+page);
    if(page==='watch')saved();
    if(page==='calc')calc();
    if(page==='patterns')ShapeView.paint();
    if(page==='optimization')OptimizationView.load();
    if(researchRoutes.includes(page)&&page!=='optimization')ensureResearch();
    if(scroll)window.scrollTo({top:0,behavior:'instant'});
  }
  function navigate(name,scroll=true){switchTo(name,scroll,true);}
  async function update(){
    if($('refresh').disabled)return;
    $('refresh').disabled=true;$('refresh').textContent='更新中';
    try{
      const tasks=[refresh()];
      if(page==='optimization')tasks.push(OptimizationView.load(true));
      if(researchAttempt||(researchRoutes.includes(page)&&page!=='optimization'))tasks.push(ensureResearch(true));
      await Promise.allSettled(tasks);
    }finally{$('refresh').disabled=false;$('refresh').textContent='更新';}
  }
  function draw(r,n,savedAt){
    const {code,stats:s,plan:p,model:m}=r;
    const score=s.n?fmt(s.win_rate,2)+'%':'無樣本';
    const badge=s.n<5?' · 樣本少':'';
    const href=BearLeader.quote(r);
    const historic=savedAt?`<p class="pick-notice">加入追蹤 ${esc(savedAt.date)} · 當時收盤 ${fmt(savedAt.close)} 元</p>`:'';
    const button=watch[code]?'取消追蹤':'＋ 追蹤';
    return `<article class="pick-card" data-code="${code}">
      <div class="pick-top"><div><h3>${esc(r.name)} <small>${code}</small></h3></div><span class="pick-tag">${esc(r.pattern)}</span></div>
      <div class="wave-label ${r.status==='validated'?'pass':''}">${r.status==='validated'?'模型通過研究門檻，仍須核券源':'型態已確認・觀察候選（未達完整驗證）'}</div>${historic}
      <div class="pick-stats">
        <div><span>個股同策略淨勝率</span><b>${score}</b><small>${s.wins} 勝 / ${s.n} 筆${badge}</small></div>
        <div><span>達標預估淨利</span><b class="pick-profit">${delta(p.gain)}</b><small>毛目標 ${p.grossTarget}% · 最長 ${p.hold} 日</small></div>
      </div>
      <div class="wave-avg">個股歷史平均淨報酬 <b class="${s.mean_ret>0?'pick-profit':'pick-loss'}">${delta(s.mean_ret)}</b></div>
      <div class="pick-prices">
        <div><span>放空區間</span><b class="${p.hi>=1000?'long-band':''}">${fmt(p.lo)}～${fmt(p.hi)}</b></div>
        <div><span>目標買回</span><b class="pick-profit">${fmt(p.target)}</b></div>
        <div><span>停損買回</span><b class="pick-loss">${fmt(p.stop)}</b></div>
      </div>
      <div class="pick-bottom"><span>收盤 ${fmt(r.close)}</span><span>停損估損 ${delta(p.risk)}～${delta(p.riskTop)}</span></div>
      ${s.n&&s.mean_ret<=0?'<div class="pick-caution">個股歷史平均虧損 · 僅供研究</div>':s.n<5?'<div class="pick-caution">個股樣本不足，不以策略平均替代</div>':''}
      <details class="pick-chart" data-symbol="${code}"><summary>看 K 線及策略績效</summary>
        <div class="pick-drawing"></div><p>${esc(r.rule||'')}</p>
        <p>同策略股票池：${m.full.n} 筆，勝率 ${fmt(m.full.win_rate)}%，平均淨報酬 ${delta(m.full.mean_ret)}。</p>
        <p>2025年起測試期：${m.test.n} 筆，勝率 ${fmt(m.test.win_rate)}%，平均 ${delta(m.test.mean_ret)}。</p>
        <p>個股近兩年：${s.test?.n??0} 筆，平均 ${delta(s.test?.mean_ret)}。毛目標為模擬出場參數，非價格預測；跳空可能超過停損。</p>
      </details>
      <div class="pick-actions"><a href="../review.html?side=short&amp;code=${encodeURIComponent(code)}">策略復盤</a><button data-pick-calc="${code}">帶入試算</button><button data-pick-watch="${code}">${button}</button>
        <a href="${href}" target="_blank" rel="noopener noreferrer" aria-label="${code} 查看 Yahoo 股價">Yahoo 股價 ↗</a></div>
    </article>`;
  }
  function plot(d){
    const r=rows.find(v=>v.code===d.dataset.symbol);if(!r)return;
    const p=r.plan;
    const chart=BearChart.render(r.bars,{signal_date:data.date,entry:p.entry,lo:p.lo,hi:p.hi,
        stop:p.stop,level:p.level,target:p.target},false);
    d.querySelector('.pick-drawing').innerHTML=chart?`<div class="shape-pic">${chart}
        <button class="shape-save" data-save-chart="${r.code} 放空試算-${data.date}">儲存 K 線圖 ↓</button></div>`:'K 線資料不足';
  }
  function render(){
    const query=$('pickQuery').value.trim().toLowerCase(),min=Number($('pickMin').value)||15;
    $('pickHistoryLink').href='../review.html?side=short'+(query?'&code='+encodeURIComponent(query):'');
    const found=rows.filter(r=>r.plan.grossTarget>=min&&($('pickStatus').value==='all'||($('pickStatus').value==='validated'?r.status==='validated':r.stats.n>=5&&r.stats.mean_ret>0))&&(r.name+r.code+r.pattern).toLowerCase().includes(query));
    $('pickTotal').textContent=data?found.length+' 檔':'';
    $('pickList').innerHTML=found.length?found.map(r=>draw(r,rows.indexOf(r)+1)).join(''):
      `<div class="pick-empty">${!data?'資料暫停，請稍後重新掃描。':query?'符合條件的名單裡查無此股票。':$('pickStatus').value==='validated'?'目前沒有通過完整驗證的股票，請切回觀察候選。':$('pickStatus').value==='positive'?'這個目標下沒有個股平均為正且至少5筆的候選，可切換全部觀察。':'沒有符合此目標的型態候選。'}</div>`;
    for(const d of $('pickList').querySelectorAll('.pick-chart')){
      if(openChart.has(d.dataset.symbol))d.open=true;
    }
  }
  function saved(){
    const entries=Object.values(watch);
    $('pickCount').textContent=entries.length?' '+entries.length:'';
    $('saved').innerHTML=entries.length?entries.map(w=>{
      const r=rows.find(v=>v.code===w.code);
      if(r)return draw(r,rows.indexOf(r)+1,w);
      if(w.code==='00632R'){
        const latest=readOK&&original?.etf;
        return `<article class="pick-card"><div class="pick-top"><h3>${esc(w.name||'元大台灣50反1')} <small>00632R</small></h3><button data-pick-watch="00632R">取消追蹤</button></div><p class="pick-notice">加入時 ${esc(w.date)} · 收盤 ${fmt(w.close)} 元</p><p>${latest?'最新快照 '+esc(original.date)+' · '+fmt(latest.close)+' 元':'最新行情待核'}</p><div class="pick-actions"><button data-tab="inverse">查看反一</button></div></article>`;
      }
      return `<article class="pick-card"><div class="pick-top"><h3>${esc(w.name||'')} ${esc(w.code)}</h3><button data-pick-watch="${esc(w.code)}">取消追蹤</button></div>
       <p class="pick-notice">${esc(w.date)} 加入 · ${data?'目前不在偏空名單':'目前行情待核'}，不沿用舊價。</p></article>`;
    }).join(''):'<div class="pick-empty">在偏空名單按「＋ 追蹤」就會出現在這裡。</div>';
  }
  function timeState(){
    current=!!data&&BearModel.tradeWindow(data.date);
    $('pickDate').textContent=data?data.date+(current?' 收盤':' 收盤快照'):'資料未更新';
    $('pickDate').classList.toggle('stale',!current);
    $('pickWarning').textContent=current?'觀察候選非進場許可；先確認券源。':'上次收盤快照；新交易日須重新驗價，不沿用舊價。';
    $('pickWarning').hidden=!data;
    $('pickWatchDate').textContent=data?(current?'本次收盤 ':'歷史回顧 ')+data.date:'資料待核';
    if(page==='calc')calc();
  }
  async function refresh(){
    if(busy)return;
    busy=true;
    try{
      let d=await get('tw-wave.json').catch(()=>null);
      if(!validFile(d)||!BearModel.tradeWindow(d.date)){
        const remote=await get(raw+'bear/tw-wave.json').catch(()=>null);
        if(validFile(remote)&&(!validFile(d)||remote.date>d.date))d=remote;
      }
      if(!validFile(d)||d.date>new Date(Date.now()+28800000).toISOString().slice(0,10)||
         (data&&d.date<data.date))throw Error('dated report unavailable');
      data=d;
      rows=d.rows.filter(r=>passes(r,d.date)).sort(rank);
      $('pickSummary').textContent=`已核對 ${d.counts.checked}/${d.universe} 檔流動性股票 · ${d.counts.validated} 檔通過完整門檻 · ${rows.length} 檔型態候選 · ${d.counts.positive??rows.filter(r=>r.stats.n>=5&&r.stats.mean_ret>0).length} 檔個股平均為正`;
      $('pickMethod').textContent=`${d.from_date} 至 ${d.date}：以同一個股、同一策略的已完成交易計算。未達門檻仍可觀察，但不可當作正式訊號。`;
      $('pickAll').textContent='達標淨利為假設跌至目標的名目報酬，扣估計手續費、交易稅、滑價及持有期券費；未含未知未來股息及券源。歷史報酬已計入資料可辨識的股息。';
    }catch{data=null;rows=[];$('pickSummary').textContent='資料待核';$('pickMethod').textContent='未取得可驗證的回測資料。';$('pickAll').textContent='';}
    finally{
      busy=false;
      timeState();render();saved();
    }
  }
  function mount(){
    $('refresh').onclick=update;
    $('pickQuery').oninput=render;$('pickMin').onchange=render;$('pickStatus').onchange=render;
    document.addEventListener('toggle',e=>{
      const d=e.target;
      if(!d.matches?.('.pick-chart'))return;
      if(d.open){openChart.add(d.dataset.symbol);plot(d);}else openChart.delete(d.dataset.symbol);
    },true);
    document.addEventListener('click',e=>{
      const b=e.target.closest('button');if(!b)return;
      const {slimTab,pickWatch,pickCalc}=b.dataset;
      if(b.dataset.sortPick){
        order=b.dataset.sortPick;rows.sort(rank);
        for(const el of document.querySelectorAll('[data-sort-pick]'))el.setAttribute('aria-pressed',el.dataset.sortPick===order);
        $('pickTie').textContent=order==='win'?'先看驗證與樣本，再按勝率':'先看驗證與樣本，再按淨利';
        render();return;
      }
      if(slimTab&&!b.dataset.tab){navigate(slimTab==='patterns'?'optimization':slimTab);return;}
      if(pickWatch){
        if(watch[pickWatch])delete watch[pickWatch];
        else{
          const r=rows.find(r=>r.code===pickWatch);if(!r)return;
          watch[pickWatch]={code:pickWatch,name:r.name,date:data.date,rule:r.plan.key,close:r.close,stage:r.pattern};
        }
        try{localStorage.setItem(memoKey,JSON.stringify(watch));toast(watch[pickWatch]?'已加入追蹤':'已取消追蹤');}
        catch{toast('瀏覽器僅能暫存這次追蹤');}
        for(const el of document.querySelectorAll('[data-pick-watch]'))if(el.dataset.pickWatch===pickWatch)el.textContent=watch[pickWatch]?'取消追蹤':'＋ 追蹤';
        saved();return;
      }
      if(pickCalc){
        const r=rows.find(r=>r.code===pickCalc);if(!r)return;
        const p=r.plan;
        $('side').value='short';$('entry').value=p.entry;$('stop').value=p.stop;$('target').value=p.target;
        $('days').value=Math.ceil(p.hold*7/5);lastRef={...r,etf:false,pick:true,wave:true,ready:false,date:data.date,past:!current,plan:{...p,rule:r.pattern}};
        navigate('calc');
      }
    });
    addEventListener('hashchange',()=>switchTo(location.hash.slice(1)));
    document.addEventListener('visibilitychange',timeState);
    setInterval(timeState,30000);
    switchTo(landing);saved();update();
  }
  return {mount,navigate,saved,active:day=>current&&day===data?.date};
})();


