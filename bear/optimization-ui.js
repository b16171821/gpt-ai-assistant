const OptimizationView=(()=>{
  let tw=null,century=null,wave=null,busy=null,view='wave',phase='50';
  const root=()=>document.getElementById('optimization');
  const n=v=>Number.isFinite(v)?v.toLocaleString('zh-TW'):'—';
  const pct=v=>Number.isFinite(v)?v.toFixed(2)+'%':'—';
  const net=v=>Number.isFinite(v)?(v>0?'+':'')+pct(v):'—';
  const cls=v=>v>0?'opt-pos':v<0?'opt-neg':'';
  const table=(list)=>'<table class="opt-table"><thead><tr><th>區間</th><th>筆數</th><th>淨勝率</th><th>平均淨報酬</th><th>壓力後</th></tr></thead><tbody>'+list.map(([name,m])=>'<tr><td>'+esc(name)+'</td><td>'+n(m.n)+'</td><td>'+pct(m.win)+'</td><td class="'+cls(m.mean)+'">'+net(m.mean)+'</td><td class="'+cls(m.stress)+'">'+net(m.stress)+'</td></tr>').join('')+'</tbody></table>';
  const metrics=m=>'<div class="opt-metrics"><div><small>歷史淨勝率</small><b>'+pct(m.win)+'</b></div><div><small>每筆平均淨報酬</small><b class="'+cls(m.mean)+'">'+net(m.mean)+'</b></div><div><small>完成模擬</small><b>'+n(m.n)+' 筆</b></div></div>';
  function why(r){
    const reason=[];
    if(r.full.n<100)reason.push('全期樣本不足100筆');
    if(r.validation.n<20)reason.push('中間驗證期樣本不足20筆');
    if(r.test.n<30)reason.push('近兩年僅'+r.test.n+'筆');
    if((r.validation.win??0)<55)reason.push('驗證期勝率低於55%');
    if((r.validation.stress??-1)<=0)reason.push('驗證期三倍滑價未獲利');
    if((r.full.stress??-1)<=0)reason.push('全期壓力測試未獲利');
    return reason.length?reason.join('；'):'未通過完整樣本、分期、風險與成本門檻';
  }
  function twCard(r){
    return '<article class="opt-card"><h3>'+esc(r.name)+'</h3><div class="opt-muted">'+esc(r.filterLabel)+'</div>'+metrics(r.full)+'<p class="opt-note">'+(r.source==='replay'?'重播對照':'研究候選')+' · '+esc(why(r))+'</p>'+
      '<details><summary>查看進場條件、停損及分期數據</summary><p>'+esc(r.rule)+'</p><p>'+esc(r.exitLabel)+'</p><p>額外條件：'+esc(r.filterLabel)+'。歷史與現行可放空價格限制不同，須另核券源、平盤與回補。</p>'+table([['前六年',r.train],['中間兩年',r.validation],['最近兩年',r.test],['全十年',r.full]])+'<p>不同進場日 '+n(r.full.days)+' 天；獲利因子 '+(r.full.pf??'—')+'；勝率 Wilson 下限 '+pct(r.full.wilson)+'（未校正交易相關性）。</p></details></article>';
  }
  function renderTW(){
    if(!tw)return '<div class="pick-empty">台股回測資料讀取失敗。請按更新重試。</div>';
    return '<p class="opt-muted">'+esc(tw.start)+' ～ '+esc(tw.end)+' · '+n(tw.stocks)+' 檔歷史股票池 · '+n(tw.sessions)+' 交易日</p>'+
      '<div class="opt-status"><strong>'+n(tw.qualified)+' 組通過完整門檻</strong><p>不將研究候選加入正式偏空名單。原選股最低達標淨利 3% 不變。</p></div>'+
      '<p class="opt-muted">'+n(tw.records)+' 筆既有模擬紀錄（'+n(tw.uniqueOpportunities)+' 個不同股票／訊號／進場組合，策略間重疊）；'+n(tw.combos)+' 組條件，含 '+n(tw.replayCombos)+' 組實際 K 線重播。</p>'+
      '<h3 class="opt-sub">歷史勝率 ≥ 55%、平均淨報酬為正</h3><div class="opt-cards">'+(tw.highHistorical.length?tw.highHistorical.map(twCard).join(''):'<p>沒有符合的研究候選。</p>')+'</div>'+
      '<details><summary>耐成本研究對照（歷史勝率可能低於55%）</summary><div class="opt-cards">'+tw.durable.map(twCard).join('')+'</div></details>'+
      '<details><summary>五種原型態：出場條件重播結果</summary><p>核對 '+n(tw.replay.records)+' 筆原交易的訊號與價格，'+n(tw.replay.verified)+' 筆可重播；'+n(tw.replay.actionsExcluded)+' 筆持有期有公司行動，缺少精確現金／分割序列故排除。以相同進場及原 K 線，測六種不延長原交易的出場規則，並測開盤條件。</p><div class="opt-cards">'+tw.replayBest.map(twCard).join('')+'</div><p>這只是原成交樣本的條件重播，不是全股票池重新偵測；不能推論被原條件排除的交易。</p></details>'+
      '<details><summary>門檻、成本與資料來源</summary><p>全期至少100筆、前六年至少40筆、中間兩年至少20筆、近兩年至少30筆；各期淨勝率≥55%、平均淨報酬和進場日等權平均均為正、獲利因子≥1.1、三倍滑價後仍正，進場日數至少門檻60%，全期至少7年獲利。全樣本曾受研究選擇影響，不是全新的樣本外試驗。</p><p>原模擬：雙邊手續費0.1425%（最低20元）、賣出稅0.3%、單邊滑價0.05%、年券費6%、股息調整。歷史券源、價位限制與存活者偏差未完全核實；目前放空限制另查。</p><div class="opt-source"><a href="optimization.json" download>研究摘要 JSON</a><a href="optimization-grid.csv" download>下載全部優化組合 CSV</a><a href="regime-trades.csv.gz" download>環境策略逐筆</a><a href="ranked-trades.csv.gz" download>型態逐筆</a><a href="shape-trades.csv.gz" download>原型態逐筆</a><a href="https://twse-regulation.twse.com.tw/tw/int/DAT01.aspx?FLCODE=FE402062" target="_blank" rel="noopener">證交所放空限制</a></div></details>';
  }
  function indexCard(r){
    const terms=century.exits[r.exit];
    return '<article class="opt-card"><h3>'+esc(century.patterns[r.key])+'</h3><div class="opt-muted">'+esc(century.filters[r.env])+'</div>'+metrics(r.full)+'<p class="opt-note">指數收盤價代理 · '+(r.qualified?'通過模型門檻，仍非台股實盤訊號':'未通過完整驗證')+'</p><details><summary>查看假設與分期</summary><p>'+esc(century.rules[r.key])+'</p><p>'+esc(century.openFilters[r.entry])+'；以每日收盤觀測，目標 '+terms[0]+'%、停損 '+terms[1]+'%、最多 '+terms[2]+' 筆後續收盤觀測。</p>'+table([['開始–1974',r.train],['1975–1999',r.validation],['2000–末期',r.test],['全百年',r.full]])+'</details></article>';
  }
  function renderIndex(){
    if(!century)return '<div class="pick-empty">百年指數資料讀取失敗。請按更新重試。</div>';
    const ix=century.bestMean||[],q=century.results.find(r=>r.id===century.phaseCandidate);
    const phases=century.phase[phase]||{};
    return '<p class="opt-muted">道瓊工業指數 '+esc(century.begin)+' ～ '+esc(century.end)+' · '+n(century.observations)+' 筆實際每日收盤觀測</p><div class="opt-status"><strong>'+n(century.tested)+' 組模型 · '+n(century.qualified)+' 組通過完整門檻</strong><p>指數價格序列的假設性放空回測，不是台股、期貨或反一實盤成績；沒有歷史日內開高低資料，不宣稱100年K線成交。台灣證交所1962年開業，故百年研究不沿用台股個股勝率。</p></div>'+
      '<h3 class="opt-sub">百年平均淨報酬較佳的型態（至少30筆）</h3><div class="opt-cards">'+ix.slice(0,3).map(indexCard).join('')+'</div>'+
      '<h3 class="opt-sub">康波週期敏感度</h3><article class="opt-card">'+(century.macroStudy?'<div class="opt-status"><strong>'+n(century.macroStudy.tested)+' 組分期回測 · '+n(century.macroStudy.robust)+' 組跨45／50／55年皆通過</strong><p>分期後通過完整門檻 '+n(century.macroStudy.qualified)+' 組。日期式週期沒有足夠證據成為正式訊號。</p></div>':'')+'<p class="opt-muted">以1929年10月作為假設冬季起點，測45、50、55年四季週期。這是研究用的固定時間假說，不是已確認的經濟分期，也未作為選股觸發條件。</p><p>'+esc(q?'事後研究對照：'+century.patterns[q.key]+'｜'+century.filters[q.env]:'研究對照')+'</p><label>假設週期 <select id="optPhase"><option value="45" '+(phase==='45'?'selected':'')+'>45年</option><option value="50" '+(phase==='50'?'selected':'')+'>50年</option><option value="55" '+(phase==='55'?'selected':'')+'>55年</option></select></label>'+table(['春','夏','秋','冬'].map(k=>[k,phases[k]]).filter(x=>x[1]))+'<p class="opt-note">百年只有約兩輪長週期，日期切換敏感；不能據此預言2027一定下跌。實際市場走弱（均線、回撤、型態）須獨立確認。</p></article>'+
      '<details><summary>資料與模擬限制</summary><p>道瓊歷史收盤來自 MeasuringWorth 歷史序列、2015–2025 原站匯出及2025–2026 FRED 收盤；重疊區段逐日核對。收盤後確認訊號，以下一交易觀測收盤作模擬進場，退出只按觀測收盤，不假設盤中成交。每筆假設雙邊總摩擦0.70%、年化借券6%及股息拖累3%，壓力測試再加0.20%；不是百年實際成本。無槓桿、單一未重疊持倉，收益逐筆等權而非資產累積。</p><p>訓練至1974年、驗證1975–1999年、測試2000年至末期；門檻各期≥55%勝率、正平均與正壓力結果、獲利因子≥1.1，訓練45筆、驗證25筆、測試30筆、全期100筆。各策略重疊，不是獨立實驗。</p><div class="opt-source"><a href="century.json" download>百年完整回測 JSON</a><a href="century-phase-grid.csv" download>康波分期全部組合 CSV</a><a href="https://measuringworth.com/datasets/DJA/index.php" target="_blank" rel="noopener">歷史資料來源</a><a href="https://fred.stlouisfed.org/series/DJIA" target="_blank" rel="noopener">FRED 收盤資料</a><a href="https://doi.org/10.1080/09538259.2023.2280803" target="_blank" rel="noopener">康波研究</a></div></details>';
  }
  function waveCard(r,caption){
    const phaseText=r.phase==='all'?'不分康波':r.phase.replace('-',' 年・');
    return '<article class="opt-card"><h3>'+esc(caption)+'</h3><div class="opt-muted">'+esc(wave.patterns[r.pattern])+'｜'+esc(wave.environments[r.env])+'｜'+esc(phaseText)+'</div>'+metrics(r.full)+'<p class="opt-note">研究對照，未通過完整驗證</p><details><summary>查看模型條件與分期</summary><p>'+esc(wave.rules[r.pattern])+'。'+esc(wave.entries[r.entry])+'。</p><p>毛停利 '+n(r.target)+'%；停損觸發 '+n(r.stop)+'%；最長 '+n(r.hold)+' 個收盤觀測。跳空可能超過停損。</p>'+table([['1926–1974',r.train],['1975–1999',r.validation],['2000–末期',r.test],['全百年',r.full]])+'</details></article>';
  }
  function renderWave(){
    if(!wave)return '<div class="pick-empty">主跌段回測讀取失敗。請按更新重試。其他研究與選股不受影響。</div>';
    const g=wave.group, m=wave.mainWave, macro=wave.macroOverall, tiny=macro.smallSamples[0], best=m.bestMean[0], pbest=wave.macroBest30[0],tw=wave.taiwanArchive;
    const macroRows=Object.entries(wave.phaseGroups).map(([k,v])=>'<tr><td>'+esc(k.replace('-','年・'))+'</td><td>'+n(v.tested)+'</td><td>'+n(v.hits100)+'</td><td>'+n(v.qualified)+'</td></tr>').join('');
    const archive=tw?'<details><summary>台股十年對照（非新60日回測）</summary><p>原十年 '+n(tw.tested)+' 組條件重新核對；達60%勝率、10%平均淨報酬且滿100筆：'+n(tw.hits)+' 組。原個股逐筆K線最多11筆後續觀測，缺少完整60日價格、券源及公司行動紀錄，不能用其宣稱新版主跌段績效。</p><article class="opt-card"><h3>原空頭旗形＋廣度／開盤下半區</h3>'+metrics(tw.bestWin60n30.full)+'<p class="opt-note">舊研究30筆以上且勝率≥60%的最高平均淨報酬對照；非新模型，非正式訊號。</p></article></details>':'';
    return '<p class="opt-muted">道瓊指數 '+esc(wave.start)+' ～ '+esc(wave.end)+' · '+n(wave.observations)+' 筆日收盤</p>'+
      '<div class="opt-status wave-verdict"><strong>'+n(wave.qualified)+' 組通過完整門檻 · 不啟用新選股</strong><p>目標：勝率 ≥60%、每筆平均淨報酬 ≥10%、全期 ≥100 筆、各期獲利因子 ≥2。</p></div>'+
      '<div class="opt-metrics wave-count"><div><small>測試模型</small><b>'+n(wave.total)+'</b></div><div><small>雙達標 ≥30 筆</small><b>'+n(wave.hits30)+'</b></div><div><small>雙達標最多樣本</small><b>'+n(wave.maxHitN)+' 筆</b></div></div>'+
      '<p class="opt-muted">未分期 '+n(g.tested)+' 組、康波分期 '+n(wave.macroTested)+' 組。'+n(wave.rawHits)+' 組未限制樣本時表面雙達標，最多只有 '+n(wave.maxHitN)+' 筆；多組共享交易，不能當成獨立證據。</p>'+
      '<h3 class="opt-sub">主跌段實測對照</h3><div class="opt-cards">'+(best?waveCard(best,'20～60日、至少100筆：平均淨報酬最高'):'')+(pbest?waveCard(pbest,'康波分期、至少30筆：平均淨報酬最高'):'')+'</div>'+
      '<details><summary>表面達標但樣本不足的例子</summary>'+(tiny?waveCard(tiny,'最多'+n(tiny.full.n)+'筆的康波研究對照'):'<p>無表面雙達標案例。</p>')+'<p>同時有足夠樣本、各期穩定性及成本壓力證據才可考慮上線；不因歷史表面達標而放寬門檻。</p></details>'+
      '<details><summary>康波45／50／55年敏感度</summary><p>用1929年10月作假設冬季起點，四季等分週期；重新模擬每個週期、季節及模型，不是事後挑出獲利交易。</p><table class="opt-table wave-phase"><thead><tr><th>分期</th><th>測試</th><th>雙達標100筆</th><th>完整通過</th></tr></thead><tbody>'+macroRows+'</tbody></table><p>跨三個長度全部通過：'+n(wave.robust)+' 組。不能由康波年份推論2027一定下跌。</p></details>'+archive+
      '<details><summary>回測假設、成本及完整資料</summary><p>19種型態、5種市場環境、2種進場確認、毛停利15/20/25/30/40%、價格停損觸發3/4/5/6%、最長5/10/20/40/60個收盤觀測；無槓桿、單一不重疊持倉，以放空名目金額計算報酬。</p><p>訊號以收盤確認、其後才模擬進場；觸發停損/停利後下一筆收盤模擬退出，無日內成交假設、可能跳空；到達預設期限或資料末日以收盤計價。歷史成本用雙邊0.70%、年券費6%、股息拖累3%代理；壓力再加0.50%及年化3%。</p><p>訓練1926–1974至少40筆、驗證1975–1999至少25筆、測試2000–末期至少30筆；跨期交易只算全期。各期要求60%淨勝率、10%平均淨報酬、正壓力結果與獲利因子≥2。歷史區間已多次研究、並非真正前瞻樣本外。百年收盤是指數代理，非實盤道瓊、台股個股或反一；歷史券源與費用不完整。</p><div class="opt-source"><a href="deep-bear.json" download>研究摘要 JSON</a><a href="deep-bear-grid.csv.gz" download>完整未分期模型 CSV.GZ</a><a href="deep-bear-phase-summary.csv" download>康波分期摘要 CSV</a><a href="deep_bear.py">重現程式</a><a href="deep_bear.cpp">模擬引擎</a><a href="DEEP_BEAR.md">研究與驗證說明</a></div></details>';
  }
  function paint(){
    root().innerHTML='<div class="opt-head"><h2>空方策略優化</h2><p>主跌段高報酬研究 × 台股十年與百年指數</p></div><div class="opt-tabs" role="group" aria-label="優化資料"><button data-opt-view="wave" aria-pressed="'+(view==='wave')+'">主跌段10%</button><button data-opt-view="tw" aria-pressed="'+(view==='tw')+'">台股十年</button><button data-opt-view="index" aria-pressed="'+(view==='index')+'">美股百年・康波</button></div>'+(view==='wave'?renderWave():view==='tw'?renderTW():renderIndex());
    const select=document.getElementById('optPhase');
    if(select)select.onchange=e=>{phase=e.target.value;paint();document.getElementById('optPhase')?.focus();};
  }
  async function load(force=false){
    if(busy)return busy;
    if(!force&&tw&&century&&wave){paint();return;}
    busy=Promise.allSettled([get('optimization.json'),get('century.json'),get('deep-bear.json')]).then(([a,b,c])=>{
      tw=a.status==='fulfilled'&&a.value.version===1&&Array.isArray(a.value.highHistorical)?a.value:null;
      century=b.status==='fulfilled'&&Array.isArray(b.value.results)&&b.value.phase?b.value:null;
      wave=c.status==='fulfilled'&&c.value.version===1&&c.value.group&&c.value.mainWave&&c.value.macroOverall&&c.value.phaseGroups?c.value:null;
      paint();
    }).finally(()=>{busy=null;});return busy;
  }
  document.addEventListener('click',e=>{const b=e.target.closest('[data-opt-view]');if(b){view=b.dataset.optView;paint();}});
  return {load};
})();
