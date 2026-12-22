(function(root) {
  'use strict';
  const engine=typeof module==='object'?require('./engine.js'):root.Bear;
  function tick(x,etf=false,up=true){
    const step=etf?(x<50?.01:.05):x<10?.01:x<50?.05:x<100?.1:x<500?.5:x<1000?1:5;
    return Number(((up?Math.ceil(x/step-1e-7):Math.floor(x/step+1e-7))*step).toFixed(2));
  }
  function interval(r) {
    const etf=!!r.etf,c=r.close;
    if(![c,r.stop,r.target].every(v=>Number.isFinite(v)&&v>0&&v<1e7))return null;
    const stop=tick(r.stop,etf,!etf),target=tick(r.target,etf,etf);
    const quote=entry=>{
      const z=engine.size({entry,stop,target,etf});
      return z?.lots>0&&z.rr>=2?z:null;
    };
    const unit=quote(c);
    if(!unit||(!etf&&(stop/c>1.04000001||stop/c<1.00999999)))return null;
    let lo=tick(c*.99,etf),hi=tick(c*1.01,etf,false);
    if(!etf){
      lo=Math.max(lo,tick(stop/1.04));
      hi=Math.min(hi,tick(stop/1.01,false,false));
    }
    while(lo<=hi&&!quote(lo))lo=tick(lo+.0001,etf);
    while(hi>=lo&&!quote(hi))hi=tick(hi-.0001,etf,false);
    if(hi<lo)return null;
    return {lo,hi,stop,target,rr:unit.rr,hold:etf?5:10};
  }
  const definitions={
    S1:['臺灣 50 在月線下','股價低於月線且月線低於季線，未急跌過遠','空方動能占優，ADX 至少 18','量比 0.4～1.3','近 8 日放量破底，反抽受阻再收黑'],
    S2:['臺灣 50 低於 5 日線與月線','股價低於季線，月線比 5 天前低，未急跌過遠','空方動能占優，ADX 至少 18','量比 0.5～1.5','反彈碰到月線下方 1% 以內或更高，收黑跌回月線下方 4% 內'],
    S3:['臺灣 50 收跌','收盤高於月線，月線高於季線','收盤在當日振幅下方 35% 內','量比至少 1.3','盤中碰前 20 日高點，收黑跌回前高下方 4% 內'],
    S4:['臺灣 50 收跌','高於月線至少 8%，20 日漲幅至少 15%','收盤在當日振幅下方 35% 內','量比至少 1.7','碰 5 日高點，最高價比收盤高至少 2.5%，收黑且跌幅小於 4.5%'],
    S5:['臺灣 50 低於 5 日線與月線','股價低於月線且月線低於季線，未急跌過遠','比指數弱逾 1 個百分點，空方動能占優且 ADX 至少 18','量比至少 1.5','收黑跌破前 20 日低點，距離低點不超過 2.5%'],
    E1:['臺灣 50 在月線下','今日由上往下跌破月線','指數當日跌幅小於 3%，在月線下方 7% 內','反一收漲並站上 5 日線'],
    E2:['臺灣 50 在月線下','今日收跌且從 5 日線上方或線上跌破','指數當日跌幅小於 3%，在月線下方 7% 內','反一站上 5 日線與月線'],
    E3:['臺灣 50 低於 5 日線與月線','跌破前 10 日收盤低點','指數當日跌幅小於 3%，在月線下方 7% 內','反一站上 5 日線與月線'],
    E4:['臺灣 50 在月線上','昨收距前高 1% 內或創高，今日跌逾 0.7%','指數當日跌幅小於 3%','反一收漲並站上 5 日線'],
    E5:['臺灣 50 在月線下','指數收跌且月線下彎','指數當日跌幅小於 3%，在月線下方 7% 內','反一收漲並站上 5 日線']
  };
  function original(r){
    const p=interval(r);
    const ready=!!(r.ready&&p&&r.score===5&&r.lights.every(l=>l.pass===true));
    const why=!p&&r.target?'套用報價級距後，預算、停損距離或淨風報比不合格。':'';
    return {...r,ready,plan:{...p,rule:r.etf?'E0':'S0',enabled:ready,preview:!!p&&!ready,why}};
  }
  function alternative(r,a,key,study){
    const etf=!!r.etf;
    if(!definitions[key]||key[0]!== (etf?'E':'S')||!Array.isArray(a?.flags)||
      a.flags.length!==5||a.flags.some(x=>typeof x!=='boolean')||!r.history)return null;
    const captions=etf?['大盤','型態','位置','反一','風報比']:['趨勢','強弱','量能','型態','風報比'];
    const [gate,...criteria]=definitions[key];
    const rules=etf?[gate,...criteria]:criteria;
    if(!etf&&Number.isFinite(a.vr))rules[2]+='，今天 '+a.vr.toFixed(2)+' 倍';
    rules.push('淨風報比至少 2，預算可容納一張，並通過流動性和價格檢查');
    const lights=a.flags.map((pass,i)=>({pass,detail:rules[i]}));
    const score=a.flags.filter(Boolean).length;
    const test=study?.picks?.[etf?'etf':'stock'];
    const eligible=test?.qualified===true&&test.key===key;
    const recalculated=a.plan&&interval({...r,...a.plan});
    const p=recalculated&&['lo','hi','stop','target'].every(k=>recalculated[k]===a.plan[k])?
      {...recalculated,hold:a.plan.hold}:null;
    const ready=!!(eligible&&p&&a.market&&score===5);
    const reason=[!eligible?'研究版，未通過獨立驗收':'',!a.market?'等'+gate:'',
       score<5?'還缺'+captions.filter((_,i)=>!a.flags[i]).join('、'):'',
       !p?'無符合部位或風報比的區間':''].filter(Boolean).join('。') || (etf?'等次日開盤驗價':'先核券源與放空限制');
    return {...r,...p,score,lights,captions,ready,reason,level:null,breakDate:null,liquid:true,
      stage:ready?'等次日驗價':'研究觀察',pattern:key+' '+(study?.results?.[key]?.name||'研究試算'),
      plan:{...p,enabled:ready,rule:key,watch:a.watch,preview:!!p&&!ready,why:reason}};
  }
  const api={tick,interval,original,alternative,definitions};
  if(typeof module==='object')module.exports=api;else root.BearPlans=api;
})(globalThis);
