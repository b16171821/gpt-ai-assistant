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
  const reason={
    D1:'股價衝過前高又跌回來。以前高上方停損，回到前波低點買回。',
    D2:'收盤跌破十日平台。從平台底部往下量一個箱高，站回平台上方停損。',
    D3:'月線下彎，反彈沒過前高又收黑。以前波低點為目標，突破反彈高點上方就停損。',
    D4:'高點、低點一路下移。從反彈高點往下量前一段跌幅，突破短線高點上方就停損。'
  };
  function validFile(d){
    return d?.version===1&&dateOK(d.date)&&dateOK(d.from_date)&&dateOK(d.to_date)&&d.from_date<d.to_date&&
      d.to_date<d.date&&d.min_net>=3&&Array.isArray(d.rows)&&d.counts?.shown===d.rows.length&&
      d.counts.checked>=d.rows.length&&d.counts.checked>0&&new Set(d.rows.map(v=>v?.code)).size===d.rows.length;
  }
  function passes(r,day){
    const s=r?.stats,p=r?.plan;
    if(!p||!s||!/^\d{4}$/.test(r.code)||!['上市','上櫃'].includes(r.market)||!Object.hasOwn(reason,p.key)||
       !Number.isSafeInteger(s.n)||s.n<5||!Number.isSafeInteger(s.wins)||s.wins<0||s.wins>s.n||
       !Number.isFinite(s.win_rate)||Math.abs(100*s.wins/s.n-s.win_rate)>.00001||
       !Number.isFinite(s.mean_ret)||s.mean_ret<=0||!Number.isFinite(r.close)||r.close<=0||
       !Array.isArray(r.bars)||r.bars.length!==60||r.bars.at(-1)?.[0]!==day||
       !Number.isFinite(r.bars.at(-1)?.[4])||Math.abs(r.bars.at(-1)[4]-r.close)>.00501)return false;
    if(![p.lo,p.hi,p.entry,p.stop,p.target].every(v=>Number.isFinite(v)&&v>0&&BearPlans.tick(v,false)===v)||
       !(p.target<p.lo&&p.lo<p.hi&&p.hi<p.level&&p.level<=p.stop&&p.lo<=p.entry&&p.entry<=p.hi&&p.hold===7))return false;
    for(const [entry,gain,loss] of [[p.lo,p.gain,p.risk],[p.hi,p.gainTop,p.riskTop]]){
      const u=Bear.size({etf:false,entry,target:p.target,stop:p.stop});
      if(!u||!Number.isFinite(gain)||!Number.isFinite(loss)||gain<3||loss>=0||gain+1e-6< -loss||
         Math.abs(u.oneLotGain/(entry*10)-gain)>.0001||Math.abs(-u.oneLotLoss/(entry*10)-loss)>.0001)return false;
    }
    return true;
  }
  const rank=(a,b)=>{
    const win=b.stats.win_rate-a.stats.win_rate, gain=b.plan.gain-a.plan.gain;
    return (order==='gain'?gain||win:win||gain)||a.code.localeCompare(b.code);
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
    const {code,stats:s,plan:p}=r;
    const score=fmt(s.win_rate,2)+'%';
    const badge=s.n<20?' · 樣本少':'';
    const href=BearLeader.quote(r);
    const historic=savedAt?`<p class="pick-notice">加入追蹤 ${esc(savedAt.date)} · 當時收盤 ${fmt(savedAt.close)} 元</p>`:'';
    const sample=Number.isFinite(r.same?.win_rate)?`<p>其中「${esc(r.pattern)}」出現 ${fmt(r.same.n,0)} 筆，${r.same.wins} 筆賺錢。</p>`:'';
    const button=watch[code]?'取消追蹤':'＋ 追蹤';
    return `<article class="pick-card" data-code="${code}">
      <div class="pick-top"><div><span class="pick-no">${n}</span><h3>${esc(r.name)} <small>${code}</small></h3></div><span class="pick-tag">${esc(r.pattern)}</span></div>
      ${historic}
      <div class="pick-stats">
        <div><span>個股十年勝率</span><b>${score}</b><small>${s.wins} 勝 / ${s.n} 筆${badge}</small></div>
        <div><span>達標預估淨利</span><b class="pick-profit">${delta(p.gain)}<small>～${fmt(p.gainTop)}%</small></b><small>歷史平均每筆 ${delta(s.mean_ret)}</small></div>
      </div>
      <div class="pick-prices">
        <div><span>放空區間</span><b class="${p.hi>=1000?'long-band':''}">${fmt(p.lo)}～${fmt(p.hi)}</b></div>
        <div><span>目標買回</span><b class="pick-profit">${fmt(p.target)}</b></div>
        <div><span>停損買回</span><b class="pick-loss">${fmt(p.stop)}</b></div>
      </div>
      <div class="pick-bottom"><span>收盤 ${fmt(r.close)}</span><span>停損估損 ${delta(p.risk)}～${delta(p.riskTop)}</span></div>
      ${s.test?.mean_ret<0||s.stress<0?'<div class="pick-caution">'+[s.test?.mean_ret<0?'近兩年平均 '+delta(s.test.mean_ret):'',s.stress<0?'滑價加重後轉虧':''].filter(Boolean).join(' · ')+'</div>':''}
      <details class="pick-chart"  data-symbol="${code}">
        <summary>看 K 線與買賣點</summary>
        <div class="pick-drawing"></div>
        <p>${reason[p.key]}</p>
        <table aria-label="區間兩端的預估損益"><thead><tr><th>放空賣出</th><th>達標淨利</th><th>停損淨損</th></tr></thead><tbody>
        <tr><td>最低 ${fmt(p.lo)}</td><td class="pick-profit">${delta(p.gain)}</td><td class="pick-loss">${delta(p.risk)}</td></tr>
        <tr><td>最高 ${fmt(p.hi)}</td><td class="pick-profit">${delta(p.gainTop)}</td><td class="pick-loss">${delta(p.riskTop)}</td></tr></tbody></table>
        ${sample}
        ${Number.isFinite(s.test?.mean_ret)?`<p>近兩年 ${s.test.n} 筆，平均每筆 ${delta(s.test.mean_ret)}。</p>`:''}
        <p>限次日開盤在區間內才模擬。含進場日共 7 個交易日未碰價，下一個可交易日開盤買回。</p>
      </details>
      <div class="pick-actions"><button data-pick-calc="${code}">帶入試算</button><button data-pick-watch="${code}">${button}</button>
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
    const query=$('pickQuery').value.trim().toLowerCase(),min=Number($('pickMin').value)||3;
    const found=rows.filter(r=>r.plan.gain>=min&&(r.name+r.code+r.pattern).toLowerCase().includes(query));
    $('pickTotal').textContent=data?found.length+' 檔':'';
    $('pickList').innerHTML=found.length?found.map(r=>draw(r,rows.indexOf(r)+1)).join(''):
      `<div class="pick-empty">${!data?'資料暫停，請稍後重新掃描。':query?'符合條件的名單裡查無此股票。':min>3?'沒有達標淨利至少 '+min+'% 的股票。':'這次沒有符合條件的偏空股。'}</div>`;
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
    $('pickDate').textContent=data?data.date+(current?' 收盤':' 歷史回顧'):'資料未更新';
    $('pickDate').classList.toggle('stale',!current);
    $('pickWarning').textContent=current?'僅供觀察，放空前先確認券源。':'歷史價位僅供回顧，請勿沿用。';
    $('pickWarning').hidden=!data;
    $('pickWatchDate').textContent=data?(current?'本次收盤 ':'歷史回顧 ')+data.date:'資料待核';
    if(page==='calc')calc();
  }
  async function refresh(){
    if(busy)return;
    busy=true;
    try{
      let d=await get('shortlist.json').catch(()=>null);
      if(!validFile(d)||!BearModel.tradeWindow(d.date)){
        const remote=await get(raw+'bear/shortlist.json').catch(()=>null);
        if(validFile(remote)&&(!validFile(d)||remote.date>d.date))d=remote;
      }
      if(!validFile(d)||d.date>new Date(Date.now()+28800000).toISOString().slice(0,10)||
         (data&&d.date<data.date))throw Error('dated report unavailable');
      data=d;
      rows=d.rows.filter(r=>passes(r,d.date)).sort(rank);
      $('pickMethod').textContent=`${d.from_date} 至 ${d.to_date}。以同一檔股票的四種偏空型態合計，扣成本後賺錢的筆數除以完成筆數。每筆以一張計。至少 5 筆、平均淨報酬為正才列出。${d.counts.checked} 檔有完整 K 線。`;
      $('pickAll').textContent=d.allStocks?.n?`整體回測 ${fmt(d.allStocks.n,0)} 筆，勝率 ${fmt(d.allStocks.win_rate)}%，平均每筆 ${delta(d.allStocks.mean_ret)}。使用期末股票名單，有存活者偏差，未核實歷年券源。`:'';
    }catch{data=null;rows=[];$('pickMethod').textContent='未取得可驗證的回測資料。';$('pickAll').textContent='';}
    finally{
      busy=false;
      timeState();render();saved();
    }
  }
  function mount(){
    $('refresh').onclick=update;
    $('pickQuery').oninput=render;$('pickMin').onchange=render;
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
        $('pickTie').textContent=order==='win'?'同勝率看淨利':'同淨利看勝率';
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
        lastRef={...r,etf:false,pick:true,ready:false,date:data.date,past:!current,plan:{...p,rule:r.pattern}};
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


