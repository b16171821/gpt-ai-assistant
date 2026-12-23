/* Pure display of the simulated results. Sorting and paging do not change the evaluation. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory();
  else root.BearRank=factory();
})(globalThis,function(){
  'use strict';
  const pageSize=12;
  const sides={stock:'個股放空',etf:'買進反一'};
  const periods={full:'全十年',oot:'後六年',test:'最近兩年'};
  const orderBy={win:'勝率',ret:'平均淨報酬',n:'交易筆數'};
  const windows={full:[2017,2026],oot:[2021,2026],test:[2025,2026]};
  const exits={close:'當日收盤退出',stop:'停損',target:'達標',gap_stop:'跳空停損',gap_target:'跳空達標',
    time:'時間到期',locked_exit:'鎖價後退出'};
  const escape=s=>typeof s==='string'?s.replace(/[&<>"']/g,c=>({
    '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
  })[c]):'';
  const formats=[0,1,2].map(n=>new Intl.NumberFormat('zh-TW',{minimumFractionDigits:n,maximumFractionDigits:n}));
  const number=(v,places=0)=>Number.isFinite(v)?formats[places].format(v):'—';
  const pct=v=>Number.isFinite(v)?number(v,2)+'%':'—';
  const count=v=>Number.isSafeInteger(v)&&v>=0;
  const hasTrades=m=>count(m?.n)&&m.n>0;
  const val=(m,k)=>hasTrades(m)&&Number.isFinite(m[k])?m[k]:null;
  const win=m=>{const v=val(m,'win_rate');return v!==null&&v>=0&&v<=100?v:null};
  const tone=v=>!Number.isFinite(v)||v===0?'':v>0?'br-pos':'br-neg';
  const colored=v=>`<span class="${tone(v)}">${pct(v)}</span>`;
  const factor=m=>val(m,'pf')!==null?number(m.pf,2):hasTrades(m)&&m.wins===m.n?'全勝':'—';
  const ratio=(a,b)=>count(a)&&count(b)&&b>0&&b>=a?number(a)+' / '+number(b):'—';
  function periodInfo(period){
    const [from,to]=windows[period],years=to-from+1;
    return {from,to,years,required:years*10,minDays:years*6,range:(from-1)+'/12/23 至 '+to+'/12/22'};
  }
  const frequent=(m,info)=>hasTrades(m)&&m.n>=info.required&&count(m.days)&&m.days>=info.minDays;
  const score=(m,order)=>order==='win'?win(m):order==='n'?(hasTrades(m)?m.n:null):val(m,'mean_ret');
  function ordered(results,side,period,order){
    const prefix=side==='etf'?'B':'A';
    const choices=[];
    for(const [key,r] of Object.entries(results||{})){
      if(!/^[AB]\d{2}-[A-Za-z0-9]+$/.test(key)||key[0]!==prefix||r?.side!==side||r.key!==key)continue;
      const m=r[period];
      choices.push({key,r,m,value:score(m,order)});
    }
    return choices.sort((a,b)=>{
      if((a.value===null)!==(b.value===null))return a.value===null?1:-1;
      return b.value-a.value||(hasTrades(b.m)?b.m.n:0)-(hasTrades(a.m)?a.m.n:0)||a.key.localeCompare(b.key);
    });
  }
  function controls(name,label,values,selected){
    return `<div class="br-choice" role="group" aria-label="${label}">${Object.entries(values).map(([v,text])=>
      `<button type="button" data-rank-${name}="${v}" aria-pressed="${selected===v}">${text}${selected===v&&name==='order'?' ↓':''}</button>`).join('')}</div>`;
  }
  const date=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)?s.replace(/-/g,'/'):'—';
  function example(t,etf){
    if(!t||date(t.entry_date)==='—'||date(t.exit_date)==='—')return '';
    const symbol=t.symbol,valid=typeof symbol==='string'&&/^(?:\d{4}\.TWO?|00632R\.TW)$/.test(symbol);
    const name=valid?symbol.split('.')[0]:'代號待核';
    const link=valid?`<a href="https://tw.stock.yahoo.com/quote/${encodeURIComponent(symbol)}" target="_blank" rel="noopener noreferrer" aria-label="查看 ${name} 股價，開啟 Yahoo 股市">查看股價 ↗</a>`:'';
    const exit=Object.hasOwn(exits,t.reason)?exits[t.reason]:'出場';
    const range=t.lo>0&&t.hi>=t.lo&&Number.isFinite(t.lo)&&Number.isFinite(t.hi)?
      number(t.lo,2)+(t.hi>t.lo?'～'+number(t.hi,2):''):'—';
    return `<div class="br-example">
      <div class="br-row"><b>${name}　${colored(t.ret)}</b>${link}</div>
      <div>${date(t.signal_date)}　收盤訊號</div>
      <div>${etf?'買入':'放空'}區間　${range}</div>
      <div>停損 ${number(t.stop,2)}　目標 ${number(t.target,2)}</div>
      <div>${date(t.entry_date)}　${etf?'買入':'賣空'} ${number(t.entry,2)}</div>
      <div>${date(t.exit_date)}　${etf?'賣出':'回補'} ${number(t.exit,2)}</div>
      <div>${exit}　淨損益 ${number(t.net)} 元</div></div>`;
  }
  function table(entries,name){
    return `<table class="br-table" aria-label="${name}"><thead><tr>${['期間','筆數','勝率','每筆淨報酬','三倍滑價'].map(s=>`<th scope="col">${s}</th>`).join('')}</tr></thead><tbody>
      ${entries.map(([label,m])=>`<tr><th scope="row">${label}</th><td>${number(m?.n)}</td><td>${pct(win(m))}</td><td>${colored(val(m,'mean_ret'))}</td><td>${colored(val(m,'stress'))}</td></tr>`).join('')}
    </tbody></table>`;
  }
  const field=(label,value)=>`<span class="br-stat">${label}<strong>${value}</strong></span>`;
  function detail({key,r,m},reasons){
    const etf=r.side==='etf',labels=Array.isArray(r.labels)?r.labels.filter(v=>typeof v==='string'):[];
    const samples=Array.isArray(r.examples)?r.examples.slice(-3).reverse().map(t=>example(t,etf)).join(''):'';
    const yearly=Object.entries(r.annual||{}).filter(([y])=>/^\d{4}$/.test(y)).sort(([a],[b])=>a.localeCompare(b));
    return `<div class="br-detail">
      ${reasons.length?`<p class="br-alert">未達研究門檻　${reasons.join('、')}</p>`:''}
      <b>五燈條件</b>
      ${labels.length===5?`<ol>${labels.map(l=>`<li>${escape(l)}</li>`).join('')}</ol>`:'<p>條件說明待核對。</p>'}
      <p>${escape(r.exit_label)}</p>
      <h4>所選期間的風險</h4>
      <div class="br-stats">
        ${field('最差一筆',colored(val(m,'worst_ret')))}
        ${field('每筆淨損益',hasTrades(m)&&Number.isFinite(m.mean_net)?number(m.mean_net)+' 元':'—')}
        ${field('進場日等權',colored(val(m,'day_weighted')))}
        ${field('單一持倉筆數',number(m?.book_n))}
        ${field('單一持倉報酬',m?.book_n>0?colored(m.book_ret):'—')}
        ${field('平倉後回撤',m?.book_n>0?pct(m.dd):'—')}
      </div>
      <p>進場日等權會先平均同一天進場的交易。單一持倉每次只保留一筆，同日優先選代號在前者。回撤只看已平倉損益，未涵蓋盤中浮虧。</p>
      <h4>各期間成績</h4>
      ${table([['訓練',r.train],['驗證',r.validation],['最近兩年',r.test],['後六年',r.oot],['全十年',r.full]],key+' 各期間報酬')}
      ${yearly.length?`<details><summary>歷年紀錄</summary><p>按進場日歸屬年度，自前一年 12 月 23 日算到當年 12 月 22 日。</p>${table(yearly,key+' 歷年報酬')}</details>`:''}
      ${samples?`<details><summary>全期最近的模擬交易</summary><p>以當時股價試算。Yahoo 股市連結顯示目前行情。</p><div class="br-cases">${samples}</div></details>`:''}
    </div>`;
  }
  // Short names in the list. The full, exact criteria stay inside each row.
  const conditions={R1:'六成在月線下',R2:'月線下占比上升',R3:'指數漲、多數跌',R4:'多日跌多漲少'};
  const shortNames={'空頭旗形下破':'反彈後破底','急漲爆量長上影':'急漲爆量回落',
    '基準・跌破月線':'跌破月線','基準・反一不限型態':'反一對照','反一開盤對照':'反一開盤',
    '指數收跌對照':'指數收跌','大盤撐住個股破底':'大盤穩、個股破底','短線過熱降溫':'急漲後降溫'};
  const exitsShort={'兩日近目標':'2 日','三日均衡':'3 日','四日均衡':'4 日','五日波段':'5 日','八日波段':'8 日',
    '開低至少 1% 當日反彈':'開低 1% 當日賣','開低至少 2% 短線反彈':'開低 2% 持 2 日',
    '開高至少 1% 延續':'開高 1% 持 1 日','不限開盤方向當日退出':'當日賣出'};
  function brief(r){
    const env=Object.hasOwn(conditions,r.regime)?conditions[r.regime]:'';
    const full=typeof r.name==='string'?r.name:'';
    const raw=env?full.split('・'+({
      R1:'至少六成',R2:'月線下',R3:'臺灣 50',R4:'近五日'
    })[r.regime])[0]:full;
    const name=Object.hasOwn(shortNames,raw)?shortNames[raw]:raw;
    const policy=r.policy?.[0];
    const exit=Object.hasOwn(exitsShort,policy)?exitsShort[policy]:policy;
    return [escape(name),[env,escape(exit)].filter(Boolean).join(' · ')];
  }
  function card(item,i,info){
    const {key,r,m,value}=item;
    const reasons=Array.isArray(r.reasons)?r.reasons.map(escape).filter(Boolean):[];
    const n=hasTrades(m),thin=!frequent(m,info),rate=win(m);
    const [name,sub]=brief(r);
    const note=thin?(n?'樣本少':m?.n===0?'無已平倉交易':'樣本待核'):'';
    const net=val(m,'mean_ret');
    const verdict=net===null?'尚無可比較的報酬':net>0?'平均每筆賺':net<0?'平均每筆虧':'平均損益持平';
    return `<details class="br-strategy" data-rank-id="${key}">
      <summary>
        <span class="br-head">
          <span class="br-index">${value===null?'—':i+1}</span>
          <span class="br-name"><strong>${name||key}</strong><span>${sub}</span></span>
          <span class="br-count">${number(m?.n)}${note?`<small>${note}</small>`:''}</span>
          <span class="br-score"><span class="br-rate"><strong>${pct(rate)}</strong></span><span class="br-net ${tone(net)}" aria-label="平均每筆淨報酬">${net>0?'+':''}${pct(net)}</span></span>
          <span class="br-chevron" aria-hidden="true"></span>
        </span>
      </summary>
      <div class="br-outcome">
        <b>${verdict} ${net===null||net===0?'':`<span class="${tone(net)}">${pct(Math.abs(net))}</span>`}（已扣成本）</b>
        <p>${escape(r.name)} · ${escape(r.policy?.[0])}　${key}</p>
        ${r.regime?'<small>事後加測，僅供回顧</small>':`<button type="button" data-rank-rule="${key}">${r.side==='etf'?'查看反一':'查看個股名單'} ↗</button>`}
        <details class="br-deeper"><summary>規則與回測明細</summary>
        <div class="br-stats">
          ${field('平倉筆數',number(m?.n))}
          ${field('獲利筆數',number(m?.wins))}
          ${field('不同進場日',number(m?.days))}
          ${field('每筆淨報酬',colored(net))}
          ${field('獲利因子',factor(m))}
          ${field('獲利年數',ratio(m?.years,m?.total_years))}
          ${field('有交易月份',number(m?.months))}
          ${field('三倍滑價後',colored(val(m,'stress')))}
        </div>
        ${thin&&n?'<p>頻率不足，交易筆數或進場日太少。</p>':''}
        ${r.selected===true?'<p>曾逐年入選</p>':''}
        ${detail(item,reasons)}
        </details>
      </div>
    </details>`;
  }
  function pages(page,total){
    return total>1?`<div class="br-pages">
      <button type="button" data-rank-page="${page-1}" ${page===1?'disabled':''}>上一頁</button>
      <span>第 ${page} / ${total} 頁</span>
      <button type="button" data-rank-page="${page+1}" ${page===total?'disabled':''}>下一頁</button></div>`:'';
  }
  function render(d,side='stock',period='full',order='win',limit=false,page=1){
    if(d?.version!==4||!d.results||typeof d.results!=='object'||Array.isArray(d.results))
      return '<div class="empty">策略排名資料尚未核實，暫停顯示。</div>';
    if(!Object.hasOwn(sides,side))side='stock';
    if(!Object.hasOwn(periods,period))period='full';
    if(!Object.hasOwn(orderBy,order))order='win';
    const info=periodInfo(period),filter=limit===true||limit==='1'||limit===1;
    const all=ordered(d.results,side,period,order);
    const high=all.filter(x=>frequent(x.m,info));
    const list=filter?high:all;
    const total=Math.max(1,Math.ceil(list.length/pageSize));
    page=Number.isSafeInteger(+page)?Math.min(total,Math.max(1,+page)):1;
    const offset=(page-1)*pageSize;
    const subtitle=all.length?`共 ${all.length} 組，${high.length} 組達到頻率要求`:'此方向暫無策略資料';
    const noRows=filter&&all.length?'沒有策略達到這個期間的頻率要求，可切回全部策略。':'尚無可核對的回測紀錄。';
    return `<section class="br-rank" aria-label="回測策略排名">
      <div class="br-switch">
        ${controls('side','交易方向',sides,side)}
        <button type="button" data-rank-tools="toggle" aria-expanded="false" aria-controls="rankTools">篩選</button>
      </div>
      <div class="br-controls" id="rankTools" hidden>
        <div id="scopeSlot"></div>
        <div class="br-top">
          ${controls('period','比較期間',periods,period)}
          ${controls('order','排名方式',orderBy,order)}
        </div>
        <div class="br-row br-filter">
          <button type="button" data-rank-frequent="${filter?'0':'1'}" aria-pressed="${filter}">${filter?'✓ 僅看頻率達標':'僅看頻率達標'}</button>
          <span>至少 ${info.required} 筆，分布在 ${info.minDays} 個不同進場日</span>
        </div>
        <div class="br-status" role="status">${sides[side]} · ${periods[period]} · ${orderBy[order]}由高到低　${subtitle}</div>

        <details class="br-help">
          <summary>排名與穩定性怎麼看</summary>
          <p>同分時筆數多的在前，缺資料留在最後。獲利因子比較獲利總額與虧損總額。獲利年數按年度淨損益金額計算。月份數依實際進場的曆月統計，可看出交易是否集中在少數月份。三倍滑價欄顯示提高滑價假設後的每筆平均淨報酬。</p>
          <p>訓練為前六年，驗證為接下來兩年。後六年自 2020 年 12 月 23 日起，與訓練重疊兩年，也包含最近兩年。分期只計算區間內發訊號並平倉的交易，筆數和損益不能相加。</p>
          <p>股票池有存活者偏誤，個股未逐筆驗證歷史券源。各組資格按整體研究門檻判定，切換排序不會改變資格。「曾逐年入選」表示至少有一年曾按前四年結果選到此組。</p>
        </details>
        <p class="br-note">${info.range}。歷史結果仍需新資料驗證。</p>
      </div>
      <div class="br-list-label" role="status">
        <span>名次</span><span>${period==='full'?'十年':periods[period]}策略${filter?' · 已篩選':''}</span>
        <span>筆數${order==='n'?' ↓':''}</span><span>勝率${order==='win'?' ↓':''}<small>每筆淨報酬${order==='ret'?' ↓':''}</small></span><span></span>
      </div>
      ${order==='ret'?'<p>目前按平均淨報酬由高到低排列</p>':''}
      ${list.length?list.slice(offset,offset+pageSize).map((r,i)=>card(r,offset+i,info)).join(''):`<div class="empty">${noRows}</div>`}
      ${pages(page,total)}
    </section>`;
  }
  return Object.freeze({render});
});
