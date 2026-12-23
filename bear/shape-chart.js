/* A renderer for frozen bars and recorded executions. It never infers a fill. */
(function (root) {
  'use strict';
  const reasons = Object.freeze({
    target:'達標', stop:'停損', time:'到期', gap_stop:'跳空停損',
    gap_target:'跳空達標，按目標價計', locked_exit:'解除鎖定後出場'
  });
  const pos = x => Number.isFinite(x) && x > 0 && x < 1e7;
  const date = x => typeof x === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(x)
    && Number.isFinite(Date.parse(x)) && new Date(x).toISOString().slice(0,10) === x;
  const money = x => x.toFixed(2);
  const md = d => d.slice(5).replace('-','/');
  const px = x => Number(x.toFixed(2));
  const ink = '#eaf5ff', dim = '#aec4d9', bg = '#091723', buy = '#7ecbff', sell = '#ffd180';
  const up = '#ff8080', down = '#49d9aa', neutral = '#acc2ce';
  const text = (x,y,label,color=ink,size=16,anchor='middle',weight=600) =>
    `<text x="${x}" y="${y}" fill="${color}" font-size="${size}" font-weight="${weight}" text-anchor="${anchor}">${label}</text>`;
  const box = (x,y,w,h,color,r=5) =>
    `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${color}"/>`;
  const line = (x,y,X,Y,color,extra='') =>
    `<path d="M${x} ${y}L${X} ${Y}" fill="none" stroke="${color}" ${extra}/>`;

  function render(bars,t,etf) {
    if (!Array.isArray(bars) || !bars.length || bars.length>120 || !t || typeof etf!=='boolean'
        || !date(t.signal_date) || !pos(t.entry)) return '';
    for (let i=0;i<bars.length;i++) {
      const b=bars[i];
      if (!Array.isArray(b) || b.length!==5 || !date(b[0]) || !b.slice(1).every(pos)
          || (i && b[0]<=bars[i-1][0]) || b[3]>Math.min(b[1],b[4]) || b[2]<Math.max(b[1],b[4])) return '';
    }
    const n=bars.length, sig=bars.findIndex(b=>b[0]===t.signal_date), last=bars[n-1][0];
    const historical=[t.entry_date,t.exit_date,t.exit,t.ret,t.reason].some(v=>v!=null);
    const planned=t.target!=null || t.stop!=null;
    const range=t.hi!=null || t.lo!=null;
    if (sig<0 || (t.level!=null && !pos(t.level))) return '';
    if (planned && !(pos(t.target) && pos(t.stop) && (etf ?
          t.stop<t.entry && t.entry<t.target : t.target<t.entry && t.entry<t.stop))) return '';
    if (range && !(pos(t.lo) && pos(t.hi) && t.lo<=t.entry+.0001 && t.entry<=t.hi+.0001)) return '';
    if (historical) {
      if (!date(t.entry_date) || !date(t.exit_date) || t.exit_date!==last ||
          bars[sig+1]?.[0]!==t.entry_date || !pos(t.exit) || !planned ||
          !Number.isFinite(t.ret) || Math.abs(t.ret)>1e5 || typeof t.reason!=='string' ||
          !Object.hasOwn(reasons,t.reason) || Math.abs(bars[sig+1][1]-t.entry)>.00501) return '';
      const exitBar=bars[n-1];
      const gap=t.reason==='gap_target';
      if (!gap && (t.exit<exitBar[3]-.00501 || t.exit>exitBar[2]+.00501)) return '';
      // With ex-dates the true exit can be on a new share or cash basis.
      if (t.actions!==true) {
        const expected=gap || t.reason==='target'?t.target:t.reason==='stop'?t.stop:exitBar[1];
        if (Math.abs(expected-t.exit)>.00501) return '';
        if (gap && (etf?exitBar[1]<t.target-.00501:exitBar[1]>t.target+.00501)) return '';
      }
    } else if (t.signal_date!==last) return '';
    const caption=historical?'歷史模擬・已出場':planned?'收盤試算・未成交':'收盤日 K';
    const ret=historical?(t.ret>0?'+':'')+t.ret.toFixed(2)+'%':'';
    const first=etf?'買入':'放空賣出', second=etf?'賣出':'買回';
    const top=historical?76:52, bottom=top+208, end=bottom+(historical?70:37);
    const fullHeight=end+(historical?71:range?33:0);
    const levels=[];
    if (t.level!=null) levels.push([t.level,etf?'支撐':'頸線／壓力','#cab6ff']);
    if (planned) levels.push([t.target,'目標',down],[t.stop,'停損',up]);
    if (!historical) levels.push([t.entry,planned?(etf?'參考買入':'參考放空'):'收盤',etf?buy:sell]);
    levels.sort((a,b)=>b[0]-a[0]);
    const values=levels.map(v=>v[0]);
    if (historical) values.push(t.entry,t.exit);
    const high=Math.max(...values,...bars.map(b=>b[2])), low=Math.min(...values,...bars.map(b=>b[3]));
    const span=Math.max(high-low,high*.0001), band=bottom-top;
    const pitch=280/n, width=px(Math.min(14,Math.max(1.5,pitch*.66)));
    const X=i=>px(8+(i+.5)*pitch), Y=p=>px(top+8+(high-p)/span*(band-16));
    const alt=`${caption}，訊號日 ${t.signal_date}，${historical?
      `${t.entry_date} ${first} ${money(t.entry)}，${t.exit_date} ${second} ${money(t.exit)}，淨報酬 ${ret}`:
      `${planned?'參考價':'收盤價'} ${money(t.entry)}`}`;
    let body=box(0,0,390,fullHeight,bg,12)+text(10,25,caption,ink,16,'start',700);
    body+=text(378,25,historical?'淨報酬 '+ret:t.signal_date,
      historical?(t.ret>=0?down:up):dim,16,'end',700);
    for (let i=0;i<5;i++) body+=line(8,top+i*band/4,288,top+i*band/4,'#213447');
    if (historical) body+=`<rect x="${px(X(sig)+pitch/2)}" y="${top}" width="${px(pitch*(n-sig-1))}" height="${band}" fill="#71aee8" opacity=".09"/>`;
    // Keep exact price lines in place. Move only their labels to avoid overlap.
    const ys=levels.map(([v])=>Y(v));
    for(let i=0;i<ys.length;i++) ys[i]=Math.max(ys[i],i?ys[i-1]+43:top+16);
    for(let i=ys.length-1;i>=0;i--) ys[i]=Math.min(ys[i],i+1<ys.length?ys[i+1]-43:bottom-16);
    levels.forEach(([v,name,color],i)=>{
      const y=Y(v), label=px(ys[i]);
      body+=line(8,y,288,y,color,'stroke-width="1.25" stroke-dasharray="5 4" opacity=".8"')
        +line(288,y,301,label,color)+text(344,label-3,name,color,14,'middle',500)
        +text(344,label+14,money(v),color,money(v).length>8?13:16,'middle',700);
    });
    bars.forEach(([day,o,h,l,c],i)=>{
      const x=X(i), y=Y(Math.max(o,c)), color=c>o?up:c<o?down:neutral;
      body+=`<g data-bar="${day}"><title>${day} 開 ${money(o)} 高 ${money(h)} 低 ${money(l)} 收 ${money(c)}</title>`
        +line(x,Y(h),x,Y(l),color,'stroke-width="1.25"')
        +box(px(x-width/2),y,width,px(Math.max(1.4,Math.abs(Y(o)-Y(c)))),color,0)+'</g>';
    });
    if (historical) {
      // Two separate lanes retain legibility even for two fills on the same bar.
      const entryAbove=t.entry===t.exit?!etf:t.entry>t.exit;
      const mark=(idx,p,above,label,color,key)=>{
        const x=X(idx), y=Y(p), cy=above?top-23:bottom+23;
        const tx=Math.min(221,Math.max(76,x)), side=above?1:-1;
        const lineStart=cy+side*14, tip=px(y-side*4), base=px(tip-side*9);
        const arrow=`<path d="M${x} ${tip}l-5 ${-side*9}h10Z" fill="${color}" stroke="${bg}" stroke-width=".7"/>`;
        return `<g data-point="${key}">`+line(x,lineStart,x,base,bg,'stroke-width="3.5"')
          +line(x,lineStart,x,base,color,'stroke-width="1.8"')+arrow
          +`<circle cx="${x}" cy="${y}" r="3.5" fill="${color}" stroke="${bg}" stroke-width="1.3"/>`
          +box(px(tx-72),cy-14,144,28,color,7)+text(tx,cy+5,label+' '+money(p),bg,15,'middle',750)+'</g>';
      };
      body+=mark(sig+1,t.entry,entryAbove,first,etf?buy:sell,'entry')
        +mark(n-1,t.exit,!entryAbove,second,etf?sell:buy,'exit');
    }
    body+=text(9,end-10,md(bars[0][0]),dim,14,'start',500);
    if(n>=8) body+=text(147,end-10,md(bars[Math.floor(n/2)][0]),dim,14,'middle',500);
    if(n>1) body+=text(288,end-10,md(last),dim,14,'end',500);
    body+=text(328,end-10,'紅漲',up,14)+text(368,end-10,'綠跌',down,14);
    if (historical) {
      // Keep both dates, exact prices and net outcome in a standalone SVG.
      body+=line(10,end+1,380,end+1,'#274159');
      const foot=(y,d,name,p,color)=>text(10,y,d,dim,16,'start',500)
        +text(128,y,name,color,16,'start')+text(376,y,money(p)+' 元',color,18,'end',700);
      body+=foot(end+27,t.entry_date,first,t.entry,etf?buy:sell)
        +foot(end+56,t.exit_date,second,t.exit,etf?sell:buy);
    } else if(range) {
      body+=text(10,end+19,(etf?'買入':'放空')+'區間',dim,16,'start')
        +text(378,end+19,money(t.lo)+'～'+money(t.hi)+' 元',ink,17,'end');
    }
    const svg=`<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="${alt}" viewBox="0 0 390 ${fullHeight}" style="display:block;width:100%;height:auto" font-family="system-ui, Noto Sans TC, sans-serif"><title>${alt}</title>${body}</svg>`;
    const details=historical?
      `${t.signal_date} 收盤確認 · ${reasons[t.reason]}`+(t.actions===true?'。期間有除權息或分割，目標和停損以訊號日為準。':''):
      planned?'僅標示參考價，尚未成交。':'未標記交易。';
    return `<figure class="shape-chart" style="max-width:560px;margin:12px auto 8px">${svg}<figcaption style="font-size:14px;line-height:1.75;padding:6px 2px 0;overflow-wrap:anywhere">${details}</figcaption></figure>`;
  }
  const api=Object.freeze({render});
  if(typeof module==='object' && module.exports) module.exports=api;
  else root.BearChart=api;
})(globalThis);
