(function(root){
  'use strict';
  const node=typeof module==='object'&&module.exports;
  const {tick}=node?require('./plans.js'):root.BearPlans;
  const {size}=node?require('./engine.js'):root.Bear;
  function quote(r){
    if(!r)return '';
    if(r.code==='00632R')return 'https://tw.stock.yahoo.com/quote/00632R.TW';
    if(!/^\d{4}$/.test(r.code)||!['上市','上櫃'].includes(r.market))return '';
    return 'https://tw.stock.yahoo.com/quote/'+r.code+(r.market==='上櫃'?'.TWO':'.TW');
  }
  function price(policy,c,etf,at){
    if(!Number.isFinite(c)||c<=0||!Array.isArray(policy)||policy.length!==6)return null;
    const [,a,b,r,g,h]=policy;
    if(![a,b,r,g,h].every(Number.isFinite)||a>b||a< -10||b>10||r<=0||g<=0||h<0||h>20||!Number.isInteger(h))return null;
    const lo=tick(c*(1+a/100),etf),hi=tick(c*(1+b/100),etf,false);
    if(lo>hi)return null;
    const entry=at??Math.max(lo,Math.min(c,hi));
    if(!Number.isFinite(entry)||entry<=0)return null;
    const sign=etf?1:-1;
    const stop=tick(entry*(1-sign*r/100),etf,!etf),target=tick(entry*(1+sign*g/100),etf,etf);
    const p=size({etf,entry,stop,target});
    if(!p)return null;
    return {lo,hi,entry,stop,target,rr:p.rr,hold:h,lots:p.lots,oneLotLoss:p.oneLotLoss,policy,enabled:false,preview:true};
  }
  function pool(d,side){
    return Object.values(d?.results||{}).filter(r=>r.side===side&&/^[AB]\d\d-[1-7]$/.test(r.key)
      &&r.labels?.length===5&&r.full).sort((a,b)=>(b.full.win_rate??-1)-(a.full.win_rate??-1)
      ||b.full.n-a.full.n||a.key.localeCompare(b.key));
  }
  const dense=r=>r.full.n>=100&&r.full.days>=60;
  // ETF defaults must not promote a negative expectancy or a lucky small sample.
  // Research-only even when all historical gates pass.
  function inverseEligible(r){
    return r?.side==='etf'&&r.qualified===true&&dense(r)&&
      ['full','train','validation','test','oot'].every(k=>{
        const m=r[k];
        return m&&m.n>0&&m.mean_ret>0&&m.stress>0&&m.pf>=1.1&&m.book_ret>0;
      });
  }
  function match(r,bits,choices,auto){
    if(!r?.history||!bits)return null;
    let picked=null,best=-1,mask=0;
    for(const q of choices){
      const n=bits[q.key.split('-')[0]];
      if(!Number.isInteger(n)||n<0||n>31||auto&&!(r.etf?inverseEligible(q):dense(q))||q.side!==(r.etf?'etf':'stock'))continue;
      const count=n.toString(2).replaceAll('0','').length;
      if(count>best){best=count;picked=q;mask=n;}
      if(best===5)break;
    }
    if(!picked)return null;
    const q=picked,p=price(q.policy,r.close,!!r.etf);
    const lights=q.labels.map((detail,i)=>({pass:!!(mask&(1<<i)),detail}));
    const state=!q.qualified?'未達穩定獲利門檻':'仍待新期間驗證';
    const reason=[best!==5?'型態未齊':'型態成立',state,
      !p?'無可用區間':p.rr<2?'淨風報比低於 2':''].filter(Boolean).join('，');
    return {...r,pattern:q.key+' '+q.name+' · '+q.policy[0],level:null,breakDate:null,liquid:true,
      captions:['第一燈','第二燈','第三燈','第四燈','第五燈'],score:best,lights,ready:false,
      stage:'研究觀察',reason,rank:q,plan:{...p,rule:q.key,why:reason}};
  }
  // Returns on entry notional. With no affordable lot we show the explicitly
  // labelled theoretical one-lot ratio, never an invented position.
  function outcome(input, sized=size(input)){
    if(!sized)return null;
    const {entry,target,stop,etf}=input;
    const divisor=sized.lots?sized.amount:entry*1000;
    const sign=etf?1:-1;
    if(![entry,target,stop,divisor].every(n=>Number.isFinite(n)&&n>0))return null;
    const gain=100*(sized.lots?sized.gain:sized.oneLotGain)/divisor;
    const loss=-100*(sized.lots?sized.loss:sized.oneLotLoss)/divisor;
    if(![gain,loss].every(Number.isFinite))return null;
    return {entry,target,stop,lots:sized.lots,gain,loss,
      grossGain:100*sign*(target-entry)/entry,grossLoss:100*sign*(stop-entry)/entry};
  }
  function edges(ref,row){
    if(!ref||row?.history!==true||!row.plan)return null;
    const {lo,hi,policy}=row.plan,etf=ref.etf;
    const rows=[];
    for(const [key,label,entry] of [['lo','最低價',lo],['mid','參考價',ref.entry],['hi','最高價',hi]]){
      if(!Number.isFinite(entry)||entry<=0||entry<lo||entry>hi||tick(entry,etf)!==entry)return null;
      const plan=row.rank?price(policy,row.close,etf,entry):row.plan;
      if(!plan||plan.lo!==lo||plan.hi!==hi)return null;
      if(key==='mid'&&(plan.target!==ref.target||plan.stop!==ref.stop))return null;
      const stat=outcome({entry,etf,target:plan.target,stop:plan.stop});
      if(!stat)return null;
      rows.push({key,label,...stat});
    }
    return rows;
  }
  const api={price,quote,pool,match,dense,inverseEligible,outcome,edges};
  if(node)module.exports=api;else root.BearLeader=api;
})(globalThis);
