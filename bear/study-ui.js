/* Decade report v3. Display the frozen selection from Python. Do not rank by test returns. */
(function (root, factory) {
  'use strict';
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.BearStudy = factory();
})(globalThis, function () {
  'use strict';
  const esc = s => typeof s === 'string' ? s.replace(/[&<>"']/g, c =>
    ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[c]) : '';
  const format = [0,1,2].map(n=>new Intl.NumberFormat('zh-TW',{minimumFractionDigits:n,maximumFractionDigits:n}));
  const num = (v, n=0, suffix='') => !Number.isFinite(v) ? '—' : format[n].format(v)+suffix;
  const pct = v => num(v,2,'%');
  const cash = v => num(v,0,' 元');
  const price = v => num(v,2);
  const tone = v => !Number.isFinite(v) || v===0 ? '' : v>0 ? 'bs-gain' : 'bs-loss';
  const date = v => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v) &&
    Number.isFinite(Date.parse(v)) && new Date(v).toISOString().slice(0,10) === v;
  const day = v => date(v) ? v.replace(/-/g,'/') : '—';
  const before = v => date(v) ? new Date(Date.parse(v)-86400000).toISOString().slice(0,10) : null;
  const keys = prefix => Array.from({length:7},(_,i)=>prefix+i);
  const stages = [['train','訓練'],['validation','驗證'],['test','保留測試'],
    ['stress_test','保留加壓'],['full','全期'],['stress_full','全期加壓']];
  const checks = ['prior','enough','win55','edge','stress'];
  const exits = {stop:'停損',gap_stop:'跳空停損',target:'達標',gap_target:'跳空達標',
    time:'到期退出',locked_exit:'鎖價後退出'};
  const exitName = code => typeof code === 'string' && Object.hasOwn(exits,code) ? exits[code] : '其他出場';
  const field = (k,v,c='') => `<div><dt>${k}</dt><dd class="${c}">${v}</dd></div>`;
  const data = fields => `<dl class="bs-data">${fields.map(f=>field(...f)).join('')}</dl>`;
  const ratio = m => m?.n && Number.isFinite(m.pf) ? num(m.pf,2) :
    m?.n && m.losses===0 ? '無虧損筆' : '—';
  const empty = '<div class="bs-box"><b>十年回測待核對</b><p>報告尚未備齊，暫不顯示通過結果。</p></div>';
  function qualified(p,r) {
    return p.qualified===true && p.qualified_before_test===true &&
      checks.every(c=>p.checks[c]===true) && r.test.n>0 && r.test.n===r.stress_test.n;
  }

  function issues(m, min) {
    const missing = [];
    if (!m?.n) return ['無已平倉樣本'];
    if (m.n<min) missing.push('未滿 '+num(min)+' 筆');
    if (m.days<Math.floor(min/2)) missing.push('進場日少於 '+num(Math.floor(min/2))+' 天');
    if (!(m.mean_ret>0)) missing.push('平均報酬未轉正');
    if (!(m.mean_net>0)) missing.push('平均淨利未轉正');
    if (!(m.day_weighted>0)) missing.push('按進場日平均未轉正');
    return missing;
  }
  function pickCard(p, r, etf) {
    const t = r.test, s = r.stress_test;
    const [train,valid,test] = p.minimums;
    const pass = qualified(p,r);
    const names = {prior:'前兩段未達標',enough:'保留期樣本不足',win55:'勝率未達 55%',
      edge:'淨收益未過關',stress:'加壓後未過關'};
    const why = checks.filter(k=>p.checks[k]!==true).map(k=>names[k]);
    const verdict = pass ? '通過回測門檻' : p.qualified_before_test ? '未通過保留測試' : '未入選 · 僅供比較';
    const rows = [
      ['prior','訓練與驗證', ['訓練','驗證'].map((label,i)=>{
        const m=i===0?r.train:r.validation, gaps=issues(m,i===0?train:valid);
        return label+' '+num(m.n)+' 筆'+(gaps.length?'，'+gaps.join('、'):'');
      }).join('。')],
      ['enough','保留期樣本',`${num(t.n)} 筆、${num(t.days)} 個不同進場日，至少需 ${num(test)} 筆、${num(Math.floor(test/2))} 天`],
      ['win55','保留期勝率',t.n?`${num(t.wins)} 勝，${pct(t.win_rate)}，門檻 55%`:'無已平倉樣本'],
      ['edge','扣成本後表現',`平均淨利 ${cash(t.mean_net)}，按日平均 ${pct(t.day_weighted)}，獲利因子 ${ratio(t)}（門檻 1.1）`],
      ['stress','三倍滑價',`平均報酬 ${pct(s.mean_ret)}，平均淨利 ${cash(s.mean_net)}，按日平均 ${pct(s.day_weighted)}`]
    ];
    const width = Number.isFinite(t.win_rate) ? Math.min(100,Math.max(0,t.win_rate)) : 0;
    return `<article class="bs-box bs-pick">
      <div class="bs-row"><b>${etf?'反一買進':'個股放空'}</b><span class="bs-tag ${pass?'bs-pass':''}">${verdict}</span></div>
      <h3>${p.key}　${esc(r.name)}</h3>
      <div class="bs-rate"><strong>${pct(t.win_rate)}</strong><small>保留期勝率 · ${num(t.n)} 筆</small></div>
      <div class="bs-track" aria-hidden="true"><span style="width:${width}%"></span></div>
      <small>白線為 55% 門檻</small>
      ${data([['每筆平均',pct(t.mean_ret),tone(t.mean_ret)],['加壓後平均',pct(s.mean_ret),tone(s.mean_ret)]])}
      <p class="${pass?'bs-gain':'bs-warn'}">${pass?'五項檢查通過，仍須核對當日行情與成交條件。':
        why.length ? why.join('、')+'。' : '資料待核對，暫不採用。'}</p>
      <details><summary>查看五項判定</summary>
        ${rows.map(([k,label,msg])=>`<div class="bs-check"><b>${label}</b>
          <span class="${p.checks[k]===true?'bs-gain':'bs-warn'}">${p.checks[k]===true?'通過':'未過'}</span>
          <p>${msg}</p></div>`).join('')}
      </details>
    </article>`;
  }

  function sample(t, etf) {
    if (!t || !date(t.entry_date) || !date(t.exit_date)) return '';
    const ticker = esc(t.symbol).replace(/\.(TW|TWO)$/,'');
    const valid = [t.lo,t.hi].every(x=>Number.isFinite(x)&&x>0) && t.lo<=t.hi;
    const range = valid ? price(t.lo)+(t.hi>t.lo?'～'+price(t.hi):'') : '未記錄';
    return `<div class="bs-sample">
      <div class="bs-row"><b>${ticker} · ${exitName(t.reason)}</b><b class="${tone(t.ret)}">${pct(t.ret)}</b></div>
      ${/^(?:\d{4}\.TWO?|00632R\.TW)$/.test(t.symbol)?`<a class="priceLink" href="https://tw.stock.yahoo.com/quote/${encodeURIComponent(t.symbol)}" target="_blank" rel="noopener noreferrer">查看股價 ↗</a>`:''}
      <small>${day(t.signal_date)} 收盤訊號 · ${num(t.lots)} 張</small>
      ${data([[etf?'買進區間':'放空賣出區間',range],['持有天數',num(t.sessions,0,' 個交易日')],
        [etf?'停損賣出':'停損買回',price(t.stop)],[etf?'達標賣出':'目標回補',price(t.target)]])}
      <div class="bs-line">${day(t.entry_date)}　${etf?'買進':'放空'} <b>${price(t.entry)}</b></div>
      <div class="bs-line">${day(t.exit_date)}　${etf?'賣出':'回補'} <b>${price(t.exit)}</b></div>
      <div class="bs-line">扣成本後損益 <b class="${tone(t.net)}">${cash(t.net)}</b></div>
    </div>`;
  }

  function table(headings, rows, caption) {
    return `<table class="bs-table" aria-label="${caption}"><thead><tr>${headings.map(h=>'<th scope="col">'+h+'</th>').join('')}</tr></thead>
      <tbody>${rows.map(([label,...values])=>`<tr><th scope="row">${label}</th>${values.map(v=>'<td>'+v+'</td>').join('')}</tr>`).join('')}</tbody></table>`;
  }
  const colored = v => `<span class="${tone(v)}">${pct(v)}</span>`;
  function details(r,etf) {
    const full=r.full, audit=r.audit||{}, book=r.one_position||{};
    const examples = Array.isArray(r.examples) ? r.examples.slice(-3).reverse().map(t=>sample(t,etf)).join('') : '';
    const yearly = Object.entries(r.annual||{}).filter(([y,s])=>/^\d{4}$/.test(y)&&s).map(([y,s])=>
      [y,num(s.n),pct(s.win_rate),colored(s.mean_ret),ratio(s)]);
    const exitCounts = Object.entries(r.by_exit||{}).map(([k,n])=>exitName(k)+' '+num(n)).join('、');
    const auditTags = [['overlap','同標的重疊'],['outside_range','開盤出區間'],['risk_reward','風報比不足'],
      ['size_or_geometry','預算或價位不符'],['no_next_session','無下一交易日'],['corporate_action_open','除權息或分割'],
      ['missing_open','缺次日行情'],['unavailable_open','開盤不可用'],['unfinished','期末未平倉'],['censored','持有期間資料中斷']];
    const exclusions = auditTags.filter(([k])=>audit[k]>0).map(([k,label])=>label+' '+num(audit[k])).join('、');
    return `<div class="bs-detail">
      ${table(['期間','筆數','勝率','平均報酬','獲利因子'],stages.map(([k,label])=>
        [label,num(r[k].n),pct(r[k].win_rate),colored(r[k].mean_ret),ratio(r[k])]),'各期扣除成本後表現')}
      <p>加壓維持相同成交樣本，只將單邊滑價由 0.05% 提高到 0.15%。</p>
      <details><summary>各期損益與最差一筆</summary>
        ${table(['期間','進場日','按日平均','每筆淨利','最差報酬'],stages.map(([k,label])=>
          [label,num(r[k].days),pct(r[k].day_weighted),num(r[k].mean_net),pct(r[k].worst_ret)]),'各期進場日數及淨損益')}
        <p>淨利以元計。按日平均先將同一天進場的報酬取平均，再對各進場日等權平均。</p>
      </details>
      <details><summary>全期樣本與出場原因</summary>
        <p>收盤訊號 ${num(audit.signals ?? (full.n===0?0:null))} 筆，完成 ${num(full.n)} 筆。獲利 ${num(full.wins)} 筆，虧損 ${num(full.losses)} 筆。</p>
        ${exclusions?'<p>排除原因包含'+exclusions+'。</p>':''}
        ${exitCounts?'<p>出場原因包含'+exitCounts+'。</p>':''}
        ${data([['報酬中位數',pct(full.median_ret)],['全期最差一筆',pct(full.worst_ret)]])}
        <b>限制同時只持有一筆</b>
        ${book.n ? data([['完成筆數',num(book.n)],['累計報酬',pct(book.return_on_million)],['平倉後最大回撤',pct(book.closed_dd_pct)],['每筆平均',pct(book.mean_ret)]]) :
          '<p>無已平倉樣本。</p>'}
        <p>以 100 萬元起算，每次用固定預算。同日依代碼排序，前一筆出場日過後才能再進場。回撤僅看平倉後資產，未計入持有期間的浮虧。</p>
      </details>
      ${yearly.length?`<details><summary>歷年成績</summary>${table(['進場年','筆數','勝率','平均報酬','獲利因子'],yearly,'依進場年彙整')}<p>首尾兩年只含研究期間的交易日。</p></details>`:''}
      ${examples?`<details><summary>最近的歷史模擬案例</summary><p>按進場日期由新到舊，價格以元計。僅供回顧，沒有實際委託。</p>
        <div class="bs-cases">${examples}</div></details>`:'<p>全期沒有可展示的平倉案例。</p>'}
    </div>`;
  }
  function group(d, etf) {
    const p=d.picks[etf?'etf':'stock'];
    return `<section class="bs-box bs-group">
      <h3>${etf?'00632R 反一買進':'個股放空'} · 7 組</h3>
      <p>下列數字取自保留測試，按策略代碼排列。點開可看十年全期、各年度及最近案例。</p>
      ${keys(etf?'E':'S').map(k=>{
        const r=d.results[k], t=r.test;
        const tag=k===p.key?(p.qualified_before_test?'事前選定':'前八年比較首位'):k.endsWith('6')?'僅作對照':'';
        const thin=t.n<p.minimums[2] || t.days<Math.floor(p.minimums[2]/2);
        return `<details class="bs-strategy">
          <summary><span class="bs-name">${k}　${esc(r.name)}</span>${tag?'<span class="bs-tag">'+tag+'</span>':''}
            ${thin?'<span class="bs-thin">樣本不足</span>':''}
            <span class="bs-scores">
              <span>已平倉<b>${num(t.n)} 筆</b></span><span>勝率<b>${pct(t.win_rate)}</b></span>
              <span>每筆平均<b class="${tone(t.mean_ret)}">${pct(t.mean_ret)}</b></span>
              <span>加壓平均<b class="${tone(r.stress_test.mean_ret)}">${pct(r.stress_test.mean_ret)}</b></span>
            </span>
          </summary>${details(r,etf)}
        </details>`;
      }).join('')}
    </section>`;
  }

  function explorations(d) {
    if (!d.explorations) return '';
    const parts = ['S','E'].map(prefix=>{
      const name = prefix==='S' ? '個股放空' : '00632R 反一買進';
      const rows = keys(prefix).slice(1,6).flatMap(k=>['fast','near'].map(v=>{
        const s=d.explorations[k]?.[v]?.full;
        return [k+' '+(v==='fast'?'兩日':'兩日近目標'),num(s?.n),pct(s?.win_rate),colored(s?.mean_ret)];
      }));
      return `<h3>${name}</h3>${table(['策略與變動','全期筆數','勝率','平均報酬'],rows,name+'事後敏感度測試')}`;
    }).join('');
    return `<details class="bs-box bs-method bs-explore">
      <summary>20 組事後敏感度測試 <span class="bs-tag">不得啟動</span></summary>
      <p class="bs-warn">使用同一段十年行情，並非獨立樣本。這些結果只用來看出場方式的影響，不參與選擇或啟動策略。</p>
      <p><b>兩日</b>　保留原進場條件、區間、停損和目標。含進場日計兩個交易日，未觸價就等下一個可交易日開盤退出。</p>
      <p><b>兩日近目標</b>　同樣持有兩日，另將個股回補目標改為訊號收盤價下方 2.5%，反一賣出目標改為上方 1.5%，再依報價級距調整。開盤淨風報比門檻放寬至 0.01。</p>
      <p>更早退出會影響後續進場機會，各組平倉筆數可能不同。即使勝率提高，也要核對扣成本後的平均報酬。</p>
      ${parts}
    </details>`;
  }

  function finding(d){
    const near=d.explorations?.S4?.near,f=near?.full;
    if(!f||!near.stress_full)return '';
    const odds=near.test;
    const original=d.results.S4.full;
    const z=1.96,n=f.n,p=f.wins/n;
    const shift=p+z*z/(2*n),span=z*Math.sqrt((p*(1-p)+z*z/(4*n))/n);
    const band=v=>pct(100*v/(1+z*z/n));
    return `<section class="bs-box">
      <div class="bs-row"><h3>爆量長上影，兩天內提早回補</h3><span class="bs-tag">事後研究，未啟用</span></div>
      <p>同一組 S4 訊號，原目標全期勝率 ${pct(original.win_rate)}，平均 ${pct(original.mean_ret)}。改用近目標後的結果如下。</p>
      ${data([['十年勝率',pct(f.win_rate)],['完成交易',num(f.wins)+' 勝 / '+num(f.n)+' 筆'],
        ['每筆平均',pct(f.mean_ret),tone(f.mean_ret)],['三倍滑價平均',pct(near.stress_full.mean_ret),tone(near.stress_full.mean_ret)],
        ['最差一筆',pct(f.worst_ret),'bs-loss'],['獲利因子',ratio(f)]])}
      <p class="bs-warn">最近兩年只有 ${odds.n} 筆。以獨立交易假設粗估，勝率的 95% 區間約 ${band(shift-span)}～${band(shift+span)}。未校正多組挑選的偏差，不能據此預期下一筆獲利。</p>
      <p>臺灣 50 收跌，個股距月線至少 +8%、20 日漲幅至少 15%，量比達 1.7，碰到前 5 日高點後收黑，最高價高出收盤至少 2.5%，收在當日振幅下方 35% 內。原 S4 五燈及開盤區間先通過，再測目標改為收盤下方 2.5%，停損沿用原高點上方。近目標放寬原本的 2 倍風報比，持滿兩天未觸價，下一個可交易開盤退出。</p>
      <details><summary>最近三筆兩日近目標模擬</summary><div class="bs-cases">${(near.examples||[]).slice().reverse().map(t=>sample(t,false)).join('')}</div></details>
      <p><a href="simulated.csv" download>下載全部逐筆模擬 CSV ↗</a>　篩選 S4near 可核對本組。fast 為兩日出場，near 另調近目標。各組重複測同一市場，勿合併損益。</p>
    </section>`;
  }
  function methodology(d) {
    const q=d.quality, [a,b,c]=d.cuts;
    const mins = p => p.minimums.map(v=>num(v)).join('／');
    return `<details class="bs-box bs-method">
      <summary>怎麼挑策略？樣本和成本怎麼算？</summary>
      <h3>前八年選定，最後兩年只驗收</h3>
      <p>訓練 ${day(a)} 至 ${day(before(b))}<br>驗證 ${day(b)} 至 ${day(before(c))}<br>保留測試 ${day(c)} 至 ${day(d.to_date)}</p>
      <p>每個方向比較 7 組。S6 和 E6 放寬淨風報比，只作對照。其餘各 6 組先比較前兩段的樣本量和獲利條件，優先考慮兩者都達標的組合。若條件相同，再比兩段中較低的勝率威爾遜 95% 信賴下限、平均報酬之和與總筆數。</p>
      <p>兩個方向各自排定順序後才看保留期。即使其他組在保留期較強，也不事後換組。若沒有策略同時通過訓練與驗證，仍列比較首位供檢討。</p>
      <h3>五項判定</h3>
      <p>訓練、驗證、保留測試的最低平倉筆數依序為個股 ${mins(d.picks.stock)}、反一 ${mins(d.picks.etf)}。不同進場日數至少為各門檻的一半，無條件捨去。</p>
      <p>訓練與驗證各自須達樣本門檻，且每筆報酬、每筆淨利、按進場日平均報酬都大於零。保留期除了樣本足夠，還要勝率達 55%、上述三項均為正、獲利因子至少 1.1，且加壓後三項仍為正。獲利因子為獲利總額除以虧損總額的絕對值，沒有虧損筆時不設倍數門檻。</p>
      <h3>模擬交易</h3>
      <p>收盤判斷，下一交易日開盤才模擬進場。跳空越過停損依開盤價計，同一日內無法判定停損和目標先後時先算停損。單一價日不模擬成交。每段只統計已平倉樣本，未平倉及資料中斷均排除。</p>
      <p>每筆獨立以 100 萬元、部位上限 20%、風險預算 0.25% 模擬。手續費每邊 0.1425%，最低 20 元，單邊滑價 0.05%。個股賣出稅 0.3%、年券費 6%，反一賣出稅 0.1%。</p>
      <h3>資料覆蓋與限制</h3>
      ${data([['納入個股',num(q.stocks,0,' 檔')],['至期末仍有資料',num(q.through_end,0,' 檔')],
        ['臺灣 50 交易日',num(q.sessions,0,' 天')],['反一交易日',num(q.etf_sessions,0,' 天')]])}
      <p>個股來自雅虎財經，臺灣 50 價格指數及 00632R 來自證交所。反一按自身日線回測，調整反分割，停牌期間無成交。</p>
      ${d.funnel?.old!=null ? `<p>以原五燈為例，通過大盤和流動性檢查的個股日線有 ${num(d.funnel.market)} 筆，經過空頭均線篩選剩 ${num(d.funnel.trend)} 筆，動能篩選後剩 ${num(d.funnel.dmi)} 筆。最後出現 ${num(d.funnel.old)} 次訊號，完成 ${num(d.results.S0.full.n)} 筆模擬交易。</p>`:''}
      <p>用 ${day(d.asof_pool)} 的股票清單回看過去，存在存活者偏誤。各檔歷史長短不同，未逐筆核實券源、停券、回補限制及歷史處置狀態。相同進場日的交易可能高度相關。多組比較仍可能碰巧勝出，歷史表現不保證未來獲利。</p>
    </details>`;
  }
  function render(d) {
    if (d?.version!==3 || !date(d.from_date) || !date(d.to_date) ||
        !Array.isArray(d.cuts) || d.cuts.length!==4 || !d.cuts.every(date) ||
        !d.quality || !d.picks || !d.results) return empty;
    for (const prefix of ['S','E']) {
      const p=d.picks[prefix==='S'?'stock':'etf'];
      if (!p?.checks || !keys(prefix).slice(0,6).includes(p.key) ||
          !Array.isArray(p.minimums) || p.minimums.length!==3 || !p.minimums.every(Number.isSafeInteger)) return empty;
      for (const k of keys(prefix)) {
        const r=d.results[k];
        if (!r || typeof r.name!=='string' || !stages.every(([s])=>Number.isSafeInteger(r[s]?.n)&&r[s].n>=0)) return empty;
      }
    }
    const {stock,etf}=d.picks;
    const verdict = [qualified(stock,d.results[stock.key])?'個股放空':'',qualified(etf,d.results[etf.key])?'反一買進':''].filter(Boolean);
    return `<div class="bs-study">
      <div class="bs-intro"><small>十年回測 · ${day(d.from_date)} 至 ${day(d.to_date)} · 歷史模擬</small>
        <h2>${verdict.length ? verdict.join('、')+'通過回測門檻' : '個股與反一都未通過回測門檻'}</h2>
        <p>先看前八年各自排名第一的策略。最後兩年從 ${day(d.cuts[2])} 開始，只做保留測試，不依結果重選。</p>
      </div>
      <div class="bs-picks">${pickCard(stock,d.results[stock.key],false)}${pickCard(etf,d.results[etf.key],true)}</div>
      <p class="bs-caution">平均報酬已扣成本，按每筆進場金額計算，不能相加當作帳戶報酬。以期末附近的股票清單回測有存活者偏誤，個股未核實歷史券源。</p>
      ${finding(d)}
      ${methodology(d)}
      <h2>14 組逐項比較</h2>
      ${group(d,false)}${group(d,true)}
      ${explorations(d)}
      <small>「—」代表沒有可計算的數值。加壓指單邊滑價提高到 0.15%。</small>
    </div>`;
  }
  return Object.freeze({render});
});
