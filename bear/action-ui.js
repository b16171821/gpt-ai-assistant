/* Read-only view. Never derive a tradable range from a close or a chart level. */
(function (root, factory) {
  'use strict';
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.BearAction = factory();
})(globalThis, function () {
  'use strict';
  const examples = Object.freeze({
    short: Object.freeze({etf:false, entry:49, lo:48.95, hi:49.05, stop:50.30, target:45}),
    etf: Object.freeze({etf:true, entry:12, lo:11.96, hi:12.04, stop:11.70, target:12.90})
  });
  const escape = s => typeof s !== 'string' ? '' : s.trim().replace(/[&<>"']/g, c => ({
    '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
  })[c]);
  const positive = n => Number.isFinite(n) && n >= 0.01 && Number.isSafeInteger(Math.round(n*100));
  const price = n => n.toLocaleString('zh-TW', {minimumFractionDigits:2, maximumFractionDigits:2});
  const inverse = row => row.etf === true || row.code === '00632R';
  const rule = row => typeof row.plan?.rule === 'string' ? row.plan.rule.match(/^[SE][0-6]\b/)?.[0] : null;

  // The data can arrive from cache, so reject a malformed quote before formatting it.
  function quoted(n, etf) {
    if (!positive(n) || Math.abs(n*100-Math.round(n*100))>1e-6) return false;
    const tick = etf ? (n<50?1:5) : (n<10?1:n<50?5:n<100?10:n<500?50:n<1000?100:500);
    return Math.round(n*100) % tick === 0;
  }

  function validPlan(row) {
    const p = row.plan;
    if (!p || !positive(row.close) || ![p.lo,p.hi,p.stop,p.target].every(n=>quoted(n,inverse(row))) ||
        p.lo > p.hi || !Number.isFinite(p.rr) || p.rr < 2) return false;
    return inverse(row) ? p.stop < p.lo && p.hi < p.target : p.target < p.lo && p.hi < p.stop;
  }

  // Prices recalled from a verified, dated plan never change its trading status.
  function labels(etf) {
    return etf ? {entry:'參考買入價',target:'目標賣出價',stop:'停損賣出價',zone:'買入區間'} :
      {entry:'參考放空價',target:'目標買回價',stop:'停損買回價',zone:'放空區間'};
  }

  function priceReference(row,{date,verified,current,now=Date.now()}={}) {
    if(verified!==true || row?.history!==true || !row.plan || row.stage==='收復失效' ||
       !/^\d{4}-\d\d-\d\d$/.test(date) || !Number.isFinite(Date.parse(date)) ||
       new Date(date).toISOString().slice(0,10)!==date) return null;
    const today=new Date(now+8*3600000).toISOString().slice(0,10);
    if(date>today || (date===today && current!==true)) return null;
    const past=date<today, p=row.plan, etf=inverse(row), entry=p.entry??row.close;
    if(p.preview!==true && p.enabled!==true) return null;
    if(![row.close,p.lo,p.hi,entry,p.target,p.stop].every(v=>quoted(v,etf)) ||
       p.lo>entry || entry>p.hi || !Number.isFinite(p.rr) ||
       !(etf?p.stop<entry&&entry<p.target:p.target<entry&&entry<p.stop)) return null;
    if(row.rank) {
      if(p.preview!==true || p.enabled!==false || !row.rank.key || row.rank.key!==p.rule ||
         !Number.isFinite(p.entry) || row.rank.side!==(etf?'etf':'stock')) return null;
    } else if(!validPlan(row)) return null;
    const hold=Number.isSafeInteger(p.hold)&&p.hold>=0?p.hold:null;
    const exit=hold===null?'':hold===0?'未觸價則當日收盤退出。':
      `進場算第 1 天。${hold} 個交易日未觸價，下一個可交易日開盤${etf?'賣出':'買回'}。`;
    const names=labels(etf);
    const range=price(p.lo)+'～'+price(p.hi);
    const status=past?'歷史試算，僅供回顧':row.rank||row.ready!==true?'參考試算，未啟動':'模擬候選，待驗價';
    const summary=`${date} 收盤｜${status}。${names.entry} ${price(entry)} 元，${names.zone} ${range} 元，${names.target} ${price(p.target)} 元，${names.stop} ${price(p.stop)} 元。`;
    const method=row.rank?'僅用下一交易日開盤價，超出區間就取消，區間內重算目標與停損。':'次日開盤超出區間就取消。';
    return {date,past,entry,etf,names,range,status,summary,method,exit,rr:p.rr,stop:p.stop,target:p.target};
  }

  const percent=n=>Number.isFinite(n)?(n>0?'+':'')+n.toFixed(2)+'%':'—';
  function changeText(n){
    return `<span class="${n>0?'ref-plus':n<0?'ref-minus':'ref-even'}">${percent(n)}</span>`;
  }
  function edgeSummary(ref,rows){
    if(!ref||!rows)return '';
    return rows.map(x=>`${x.label} ${price(x.entry)} 元｜${ref.names.target} ${price(x.target)}（${percent(x.gain)}），${ref.names.stop} ${price(x.stop)}（${percent(x.loss)}）${x.lots?'':'，僅按一張估算'}`).join('\n')
      +'\n達標與停損均以進場金額估算，已扣預設成本。'+(ref.etf?'':'券費以年息 6%、10 天估算。');
  }
  function edgeTable(ref,rows){
    if(!ref||!rows)return '';
    const {names,range}=ref;
    const anyZero=rows.some(r=>!r.lots);
    const zero=anyZero?(rows.every(r=>!r.lots)?'預算不足一張，僅按一張估算。':'標 * 的價位僅按一張估算，超過預設預算。'):'';
    const partial=anyZero&&!rows.every(r=>!r.lots);
    return `<div class="price-grid">
      <div class="ref-range"><span>${names.zone}</span><b>${range} 元</b></div>
      <table class="price-grid-table" aria-label="${names.zone}及預估淨報酬">
        <thead><tr><th scope="col">${names.entry}</th><th scope="col">${names.target}</th><th scope="col">${names.stop}</th></tr></thead>
        <tbody>${rows.map(x=>`<tr data-edge="${x.key}">
          <th scope="row"><b>${price(x.entry)}</b><span>${x.label}${partial&&!x.lots?' *':''}</span></th>
          <td><b>${price(x.target)}</b>${changeText(x.gain)}</td>
          <td><b>${price(x.stop)}</b>${changeText(x.loss)}</td>
        </tr>`).join('')}</tbody>
      </table>
      <small>％ 為達標或停損時的預估淨報酬，已扣成本。${zero}</small>
      <details class="ref-more"><summary>查看未扣成本的報酬</summary>
        ${rows.map(x=>`<p>${x.label} ${price(x.entry)} 元　達標 ${percent(x.grossGain)}　停損 ${percent(x.grossLoss)}</p>`).join('')}
        <p>分母為進場金額。預估淨報酬已扣手續費、稅與滑價。${ref.etf?'':'券費以年息 6%、10 天估算。'}實際成交仍可能有落差。</p>
      </details>
    </div>`;
  }

  function pricePanel(ref,row,table) {
    if(!ref)return '';
    const {date,past,entry,etf,names,range,method,exit,stop,target,rr}=ref;
    const field=(label,n,style)=>`<div class="${style}"><dt>${label}</dt><dd>${price(n)}</dd></div>`;
    const explanation=etf?'先買反一，漲到目標或跌到停損時賣出。':'先賣出，跌到目標或漲到停損時買回。';
    const reason=row.rank?escape(row.reason):'';
    const risk=row.rank&&row.plan.lots===0&&positive(row.plan.oneLotLoss)?
      `<p class="ref-risk">預設可模擬 0 張。每張停損估損約 ${Math.round(row.plan.oneLotLoss).toLocaleString('zh-TW')} 元，${row.plan.oneLotLoss>2500?'超過預設風險上限 2,500 元。':'超過預設部位上限。'}</p>`:'';
    return `<div class="price-reference ${past?'ref-history':'ba-preview'}">
      <div class="ref-date"><b>${past?'歷史試算 · 僅供回顧':'參考試算 · 未啟動'}</b><span>${date} 收盤</span></div>
      ${table||`<dl class="ref-numbers">
        ${field(names.entry,entry,'ref-entry')}
        ${field(names.target,target,'ref-target')}
        ${field(names.stop,stop,'ref-stop')}
      </dl>
      <div class="ref-range"><span>${names.zone}</span><b>${range} 元</b></div>`}
      <p>${explanation}</p>
      ${past?'<p class="ref-alert">這是當時的假設價格，不代表今日行情或實際成交。</p>':''}
      ${reason?`<p>${reason}。</p>`:''}${risk}
      <details class="ref-more"><summary>怎麼算？何時退出？</summary>
      <p>${method}${exit}</p><p>淨風報比 ${price(rr)}。${etf?'以 00632R 自身價格計算。':'未核實券源與回補限制。'}</p></details></div>`;
  }


  function prices(p, etf, entry=p.entry) {
    const range = price(p.lo) + (p.lo === p.hi ? '' : '～' + price(p.hi));
    const buyback = etf ? '賣出' : '買回';
    return `<dl class="ba-prices">
      ${quoted(entry,etf)?`<div class="ba-entry"><dt>${labels(etf).entry}</dt><dd>${price(entry)}<small> 元</small></dd></div>`:''}
      <div class="ba-entry"><dt>${etf ? '反一買入區' : '放空賣出區'}</dt><dd>${range}<small> 元</small></dd></div>
      <div class="ba-loss"><dt>停損${buyback}價</dt><dd>${price(p.stop)}</dd></div>
      <div class="ba-win"><dt>${labels(etf).target} · ${etf ? '達標賣出' : '達標回補'}</dt><dd>${price(p.target)}</dd></div>
    </dl>`;
  }

  function nextStep(row) {
    if (!positive(row.close)) return '先確認收盤價與交易日期。';
    if (row.stage === '收復失效') return '已收復原支撐，取消這次空方計畫。等下一次放量跌破。';
    if (rule(row) && !['S0','E0'].includes(rule(row))) {
      const reason = escape(row.reason);
      return reason || '等這組型態的五燈與大盤條件通過，再核對下一交易日開盤價。';
    }
    if (inverse(row)) {
      const lights = row.lights || [];
      if (lights[0]?.pass !== true) return '等臺灣 50 收低於 5 日線，且 5 日線低於下彎的月線。';
      if (lights[1]?.pass !== true) return '等指數跌破前 20 日收盤低點，反彈未站回再轉跌。';
      if (lights[2]?.pass !== true) return '指數需在原支撐下方 3% 內，且當日跌幅小於 3%，急跌不追。';
      if (lights[3]?.pass !== true) return '等反一站上 5 日線及月線，再核對成交量與成交金額。';
      return '確認反一開盤價、交易成本及風險預算，再評估區間。';
    }
    switch (row.stage) {
      case '單一價': return '當日高低同價，等恢復正常交易後再檢查。';
      case '日線不足': return '補齊開高低收與成交量，才判斷破位和反抽。';
      case '初破不追': return '第一天跌破先不追空，等反彈碰壓後縮量轉弱。';
      case '過遠不追': return '收盤已離原支撐超過 3%，不追空。';
      case '等待反抽': return '等反彈高點碰到原支撐的 99%，收盤仍站不回去。';
      case '等待轉弱': return '等收盤低於開盤和前一日收盤，並確認反彈量縮。';
      case '反抽失敗': return '確認大盤、券源和成本，淨風報比滿 2 才評估。';
      default: return '等放量跌破箱底或 M 頭頸線，再看反彈能否站回。';
    }
  }

  function reference(row) {
    const code = rule(row);
    const etf = inverse(row);
    const alt = code && !['S0','E0'].includes(code);
    const level = alt || !positive(row.level) ? row.plan?.watch : row.level;
    if (!positive(level)) return '';
    const labels = {S1:'原支撐',S2:'月線',S3:'前 20 日高點',S4:'前 5 日高點',S5:'前 20 日低點'};
    const label = etf ? (alt ? '臺灣 50 月線' : '臺灣 50 支撐') :
      labels[code] || (positive(row.level) ? '原支撐' : '觀察關卡');
    return `<small class="ba-level">${label} ${price(level)} ${etf ? '點' : '元'}</small>`;
  }

  function render(row, active, table) {
    if (!row || typeof row !== 'object') return '';
    const p = row.plan;
    const etf = inverse(row);
    const expired = row.stage === '收復失效';
    const current = active === true;
    const usable = current && !expired && validPlan(row) && p.enabled === true &&
      row.ready === true && row.score === 5 &&
      Array.isArray(row.lights) && row.lights.length === 5 && row.lights.every(l => l?.pass === true);
    if (!usable) {
      if (current && !expired && p?.preview === true && validPlan(row)) {
        const why = escape(p.why) || escape(row.reason) || '候選條件尚未通過。';
        return `<div class="ba-preview">
          <div class="ba-head"><b>假設試算｜未啟動</b>${reference(row)}</div>
          <p>${why}</p>
          ${table||prices(p,etf,row.close)}
          <small>僅供推演 · 以收盤價試算淨風報比 ${price(p.rr)}</small>
          <p>次日開盤超出區間就取消。${Number.isSafeInteger(p.hold)?p.hold+" 個交易日未觸價，下一個可交易日開盤退出。":""}</p>
        </div>`;
      }
      const title = !current ? '歷史回顧' : expired ? '型態失效' : '僅觀察';
      const why = escape(p?.why);
      const note = !current ? '尚無可核實的完整價位，請等收盤資料更新。' :
        expired || !positive(row.close) ? nextStep(row) : why ||
        (p?.enabled === true && !validPlan(row) ? '價位或淨風報比未通過核對，暫不列出區間。' : nextStep(row));
      return `<div class="ba-note"><div class="ba-head"><b>${title}</b>${reference(row)}</div><p>${note}</p></div>`;
    }
    const hold = Number.isSafeInteger(p.hold) && p.hold > 0 ?
      `<p>進場日算第 1 天。若 ${p.hold} 個交易日都沒觸價，下一個可交易日開盤${etf?'賣出':'回補'}。</p>` : '';
    return `<div class="ba-plan">
      <div class="ba-head"><b>次日開盤核價 · 模擬候選</b>${reference(row)}</div>
      ${table||prices(p,etf,row.close)}
      <small>以收盤價試算淨風報比 ${price(p.rr)}</small>
      <p>${etf ? '只看 00632R 本身的開盤價。' : '先查券源、費率、停券與最後回補日。'}開盤超出區間就取消，${etf ? '不追買' : '不追空'}。</p>
      ${hold}
    </div>`;
  }

  function lesson(key) {
    const p = examples[key], etf = p.etf;
    const label = etf ? '00632R' : '個股';
    return `<div class="ba-example">
      <h3>${etf ? '00632R · 先買入，再賣出' : '個股 · 先賣出，再買回'}</h3>
      ${prices(p,etf,p.entry)}
      <p>${etf ? '假設買在 12.00 元，漲到 12.90 元賣出。若先跌到 11.70 元，停損賣出。' :
        '假設空在 49.00 元，跌到 45.00 元買回。若先漲到 50.30 元，停損回補。'}</p>
      <button type="button" data-demo="${key}">帶入${label}試算 · ${price(p.entry)} 元</button>
    </div>`;
  }

  function overview(report, active) {
    const current = report && active === true;
    return `<details class="ba-guide">
      <summary>看懂進出價 <span>個股放空／買進反一</span></summary>
      <div class="ba-head"><b>模擬教學，非今日標的</b>${current ? '' : '<small>目前暫停判讀</small>'}</div>
      <p>只核對下一個交易日的開盤價。開在區間外就跳過，區間內仍要扣除成本，確認淨風報比至少 2。</p>
      <div class="ba-lessons">${lesson('short')}${lesson('etf')}</div>
      <small>個股須另查券源及回補限制。跳空或鎖住漲跌停時，實際損失可能超過試算。</small>
    </details>`;
  }
  return Object.freeze({render,overview,examples,labels,priceReference,pricePanel,edgeTable,edgeSummary,changeText});
});
