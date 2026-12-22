/* The public report contains research signals only. No broker or portfolio API. */
(function(root) {
  'use strict';
  const engine = typeof module === 'object' ? require('./engine.js') : root.Bear;
  const valid = n => Number.isFinite(n) && n > 0;
  const mean = a => a.reduce((x,y) => x+y,0)/a.length;
  const fix = n => +n.toFixed(2);
  const avg = (a,n) => mean(a.slice(-n));
  const dateOK = d => typeof d === 'string' && /^\d{4}-\d\d-\d\d$/.test(d) &&
    Number.isFinite(Date.parse(d)) && new Date(d).toISOString().slice(0,10) === d;
  const sequential = (bars,d) => Array.isArray(bars) && bars.at(-1)?.date === d &&
    bars.every((b,i) => b && dateOK(b.date) && valid(b.close) && (!i || b.date>bars[i-1].date));
  const fmt = n => n.toLocaleString('zh-TW',{maximumFractionDigits:2});
  function tradeWindow(date, now = new Date()) {
    // Same-day evening only. Never promote yesterday's signal on holidays.
    const tw = new Date(now.getTime()+28800000);
    return dateOK(date) && date === tw.toISOString().slice(0,10) &&
      tw.getUTCDay() > 0 && tw.getUTCDay() < 6 && tw.getUTCHours()*60+tw.getUTCMinutes() >= 815;
  }
  function market(tw50, date) {
    if (!sequential(tw50,date) || tw50.length < 21) return {ready:false,weak:false};
    const x = tw50.map(b=>b.close);
    const close=x.at(-1), ma5=avg(x,5), ma20=avg(x,20), prev=avg(x.slice(0,-1),20);
    return {ready:true, weak:close<ma5 && ma5<ma20 && ma20<prev,
      close, ma5:fix(ma5),ma20:fix(ma20),prev:fix(prev),change:fix((close/x.at(-2)-1)*100)};
  }
  function inverse(tw50,etf,date) {
    const m=market(tw50,date);
    if (!m.ready || tw50.length<26 || !sequential(etf,date) || etf.length<26 ||
        !etf.slice(-26).every((b,i)=> b.date===tw50.at(i-26).date &&
          [b.open,b.low,b.high,b.volume].every(valid) && b.low<=Math.min(b.open,b.close) &&
          b.high>=Math.max(b.open,b.close))) return null;
    const x=tw50.map(b=>b.close), c=etf.map(b=>b.close), t=x.length-1;
    let j=null,level=null;
    for(let k=t-2;k>=t-5;k--) {
      const base=Math.min(...x.slice(k-20,k));
      if(x[k]<base) {j=k;level=base;break;}
    }
    const cur=etf.at(-1), close=cur.close, a5=avg(c,5), a20=avg(c,20);
    const rebound=j!==null && Math.max(...x.slice(j+1,t))>=x[j]*1.006 &&
       Math.max(...x.slice(j+1))<level && x[t]<x[t-1];
    const near=j!==null && x[t]>=level*.97 && x[t]<level && x[t]/x[t-1]>.97;
    const strong=close>a5 && close>a20 && cur.high>cur.low &&
      mean(etf.slice(-21,-1).map(b=>b.close*b.volume))>=3e7;
    const stop=Math.floor(close*.975*100+1e-8)/100;
    const target=Math.ceil(close*1.075*100-1e-8)/100;
    const plan=engine.size({etf:true,entry:close,stop,target});
    const lights=[
      [m.weak,'臺灣 50 收盤低於 5 日線，5 日線低於下彎的月線'],
      [rebound, j===null?'前 2～5 日未破前 20 日收盤低點':'破位後反彈至少 0.6%，未站回支撐且今天再跌'],
      [near,level?'指數距 '+fmt(level)+' 不超過 3%，當日跌幅小於 3%':'缺有效破位基準'],
      [strong,'反一收 '+fmt(close)+'，需在 5 日線 '+fmt(a5)+'、月線 '+fmt(a20)+' 之上並通過流動性門檻'],
      [!!plan?.lots && plan.rr>=2,'淨風報比 '+(plan?plan.rr.toFixed(2):'未核')+'，需達 2 且至少容納一張']
    ].map(([pass,detail])=>({pass,detail}));
    const score=lights.filter(l=>l.pass).length;
    return {code:'00632R',name:'元大台灣50反1',market:'ETF',etf:true,close,
      changePct:fix((close/c.at(-2)-1)*100),level,breakDate:j===null?null:tw50[j].date,
      pattern:'臺灣 50 破底反彈',stage:score===5?'等次日驗價':'等待條件',score,lights,
      stop,target,rr:plan?.rr??null,liquid:strong,ready:score===5,history:true,
      trace:trace(etf),reason:score===5?'次日開盤偏差須在 1% 內，重算淨風報比至少 2':'反一條件未齊'};
  }
  // The public chart is a relative trend, never an execution price feed.
  function trace(bars) {
    if(!bars?.length) return [];
    return bars.slice(-60).map(b=>fix(100*(b.close/bars.at(-1).close-1)));
  }
  function build(src,quotes={},risk={}) {
    const meta=src?.meta, date=meta?.officialDataDate;
    if(!dateOK(date) || meta.strategyAsOfDate!==date || meta.freshnessStatus!=='COMPLETE' ||
       meta.strategySystem!=='apo-five-lights-1.0' || !Array.isArray(src.stocks) ||
       !src.stocks.length || src.stocks.length!==meta.totalAnalyzed) throw Error('台股快照不完整');
    const aligned = quotes?.date===date;
    const {bars={},tw50=[],etf=[]}=aligned?quotes:{};
    const m=market(tw50,date);
    const rmeta=risk?.meta;
    const normal=new Set(rmeta?.strategyDataDate===date && rmeta.evaluatedDate===date &&
      rmeta.sourceHealth?.TWSE===true && rmeta.sourceHealth?.TPEX===true ? risk.normalCodes : []);
    const keys=new Set();
    const rows=src.stocks.map(s=>{
      const {code,name,market,close,changePct}=s;
      if(!/^\d{4}$/.test(code) || keys.has(code) || s.date!==date || s.strategyAsOfDate!==date ||
          s.officialDataDate!==date || s.dataFresh!==true || s.priceVerified!==true ||
          !valid(close)) throw Error('成分資料日期或代號不一致');
      keys.add(code);
      const hist=bars[code];
      const metrics=hist && quotes.indicators?.[code];
      const a=engine.analyze(metrics?{...s,...metrics}:s,hist);
      const history=a.lights[2].pass!==null;
      const plan=a.target && engine.size({entry:close,stop:a.stop,target:a.target});
      let reason = !a.liquid ? '流動性不足' : !history ? '缺完整日 K' :
        !m.ready ? '臺灣 50 待核' : !m.weak ? '大盤未確認空方' :
        !normal.has(code) ? '處置或風險狀態待核' : a.score<5 ? '五燈未齊' :
        !plan?.lots ? '預設額度不足一張' : '';
      return {code,name,market,close,changePct,...a,history,ready:!reason,
        reason:reason||'待查券源、費率、停券及最後回補日',
        trace:history && (a.score>=2||a.breakDate) ? trace(hist):[]};
    });
    rows.sort((a,b)=> Number(b.ready)-Number(a.ready)||Number(b.liquid)-Number(a.liquid)||
      b.score-a.score||Number(b.history)-Number(a.history)||Number(!!b.breakDate)-Number(!!a.breakDate)||
      (b.rr||0)-(a.rr||0)||a.code.localeCompare(b.code));
    return {version:2,date,market:m,etf:inverse(tw50,etf,date),rows,
      stats:{total:rows.length,liquid:rows.filter(a=>a.liquid).length,
        checked:rows.filter(a=>a.history).length,normal:normal.size}};
  }
  const api={market,inverse,build,tradeWindow};
  if(typeof module==='object') module.exports=api; else root.BearModel=api;
})(globalThis);
