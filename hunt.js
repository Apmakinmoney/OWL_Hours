/* Owl Hours 5.3: THE HUNT (CEO Dec 16 2026). The Playbook + the Radar in one tab, lazy-loaded.
   1. The Play: what the cycle says should happen now (phase, weather, who should lead, what comes next, history).
   2. The Radar: live checks against the Play (on script, off script, next-phase early signs, mood extremes, near a phase change).
   3. The Script Meter: how closely the market is following the playbook right now.
   Alerts: new Radar hits light a dot on the tab and the Owl says them once. Educational, not advice. */
(function(){"use strict";
  var O=window.OHH,mkEl=O.mkEl,getJSON=O.getJSON;
  if(!document.getElementById("huntCss")){var st=document.createElement("style");st.id="huntCss";st.textContent=
    ".hSec{background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:14px;margin:0 0 14px;color:var(--fg)}"+
    ".hSec h3{font:700 11px var(--sans);letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin:0 0 10px}"+
    ".hPlay{display:flex;gap:12px;align-items:center}.hPh{font:650 26px/1.1 var(--serif)}.hSub{color:var(--muted);font-size:13.5px;margin-top:3px}"+
    ".hBadge{flex:0 0 auto;width:64px;height:64px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:30px;background:radial-gradient(circle,rgba(224,178,91,.22),transparent 70%)}"+
    ".hChips{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 2px}.hChip{padding:5px 10px;border-radius:999px;font:600 12.5px var(--sans);border:1px solid var(--line)}"+
    ".hChip.lead{background:rgba(79,209,165,.14);color:var(--up);border-color:transparent}.hChip.lag{background:rgba(255,123,102,.12);color:var(--down);border-color:transparent}"+
    ".hLbl{font:700 12px var(--sans);color:var(--muted);margin:10px 0 2px}.hTxt{font-size:14px;line-height:1.45;margin:4px 0}"+
    ".hMeter{position:relative;height:16px;border-radius:999px;background:linear-gradient(90deg,#e85a70,#e0b25b 50%,#2fbf8a);margin:12px 0 6px}"+
    ".hMeter i{position:absolute;top:-5px;width:6px;height:26px;border-radius:4px;background:var(--fg);box-shadow:0 0 0 3px var(--panel);transform:translateX(-50%)}"+
    ".hBig{font:650 34px var(--serif)}.hBig small{font:600 14px var(--sans);color:var(--muted);margin-left:8px}"+
    ".hHit{display:flex;gap:10px;align-items:flex-start;padding:10px 0;border-top:1px solid var(--line)}.hHit:first-of-type{border-top:0}"+
    ".hHit .ic{font-size:20px;line-height:1.2}.hHit b{display:block;font-size:14.5px}.hHit span{color:var(--muted);font-size:13px;line-height:1.4}"+
    ".hHit.new b:after{content:'NEW';margin-left:6px;padding:1px 6px;border-radius:6px;font:800 9.5px var(--sans);background:#ffd27a;color:#1a1300;vertical-align:middle}"+
    ".hNote{color:var(--muted);font-size:12px;margin:8px 0 0}";document.head.appendChild(st)}

  var NEXT={"Contraction":"Recovery","Recovery":"Expansion","Expansion":"Late cycle","Late cycle":"Contraction"};
  var OPP={"Recovery":"Late cycle","Expansion":"Contraction","Late cycle":"Recovery","Contraction":"Expansion"};
  var ICON={"Recovery":"\ud83c\udf05","Expansion":"\u2600\ufe0f","Late cycle":"\ud83c\udf07","Contraction":"\ud83c\udf19"};
  function sectorsIn(ph){return O.SECTORS.filter(function(s){return O.phaseOf(s.a)===ph})}
  function short(s){var t=s.n.split(" /")[0].replace("Consumer ","").replace("Precious metals and miners","Gold miners");return t.charAt(0).toUpperCase()+t.slice(1)}

  function radar(st,bt){
    var R=(st.rot&&st.rot.sectors)||{},ph=st.phase,nx=NEXT[ph],lead=sectorsIn(ph),opp=sectorsIn(OPP[ph]),nxt=sectorsIn(nx);
    var hits=[],seen=0,ok=0;
    function rs(s){var r=R[s.id];return r&&typeof r.rs5==="number"?r:null}
    var on=[],off=[];lead.forEach(function(s){var r=rs(s);if(!r)return;seen++;if(r.rs5>0){ok++;on.push({s:s,r:r})}else off.push({s:s,r:r})});
    opp.forEach(function(s){var r=rs(s);if(!r)return;seen++;if(r.rs5<0)ok++});
    var meter=seen?Math.round(100*ok/seen):null;
    on.sort(function(a,b){return b.r.rs5-a.r.rs5}).slice(0,3).forEach(function(x){hits.push({k:"on-"+x.s.id,ic:"\u2705",t:short(x.s)+" is leading, on script",d:"Beating the S&P 500 by "+x.r.rs5.toFixed(1)+"% over 5 days"+(x.r.money>0?", with money flowing in.":".")})});
    off.sort(function(a,b){return a.r.rs5-b.r.rs5}).slice(0,2).forEach(function(x){hits.push({k:"off-"+x.s.id,ic:"\u26a0\ufe0f",t:short(x.s)+" should lead but is lagging",d:"Behind the S&P 500 by "+Math.abs(x.r.rs5).toFixed(1)+"% over 5 days. If more leaders slip, the read may be wrong."})});
    nxt.forEach(function(s){var r=rs(s);if(r&&r.rs5>0&&typeof r.rs1==="number"&&r.rs1>0)hits.push({k:"nx-"+s.id,ic:"\ud83d\udd2d",t:"Early sign of "+O.HOUR[nx]+": "+short(s)+" is waking up",d:"A next-phase sector is beating the S&P 500 today and over 5 days. Rotations often start like this before the needle moves."})});
    var fg=st.fg;if(fg&&typeof fg.score==="number"){if(fg.score<=20)hits.push({k:"fg-low",ic:"\ud83d\udea8",t:"Extreme fear: "+fg.score,d:"The Fear & Greed score is at a 1-year low zone. Fear extremes have often come near bounces, but not always right away."});
      else if(fg.score>=80)hits.push({k:"fg-high",ic:"\ud83d\udea8",t:"Extreme greed: "+fg.score,d:"Greed extremes have often come before pullbacks or chop."})}
    if(typeof st.angle==="number"){var to=(Math.floor(st.angle/90)+1)*90,gap=to-st.angle;if(gap<=10)hits.push({k:"edge-"+nx,ic:"\ud83e\udded",t:"Close to "+O.HOUR[nx]+" ("+nx.toLowerCase()+")",d:"The needle is "+Math.round(gap)+"\u00b0 from the next phase. A phase change can come with the next few closes."})}
    return {hits:hits,meter:meter,lead:lead,lag:opp,nx:nx}
  }

  function paint(sec,st,bt){
    sec.textContent="";var R=radar(st,bt),ph=st.phase,w=O.wx(st.clarity);
    /* 1. the play */
    var p=mkEl("div","hSec");p.appendChild(mkEl("h3",null,"\ud83c\udfaf The Play"));
    var top=mkEl("div","hPlay");top.appendChild(mkEl("div","hBadge",ICON[ph]||"\ud83e\udd89"));var tt=mkEl("div");
    tt.appendChild(mkEl("div","hPh",O.HOUR[ph]+" \u00b7 "+ph));tt.appendChild(mkEl("div","hSub",w.i+" "+w.word+" \u00b7 "+w.say));top.appendChild(tt);p.appendChild(top);
    p.appendChild(mkEl("div","hLbl","Who should lead now"));var c1=mkEl("div","hChips");R.lead.forEach(function(s){c1.appendChild(mkEl("span","hChip lead",short(s)))});p.appendChild(c1);
    p.appendChild(mkEl("div","hLbl","Who usually lags"));var c2=mkEl("div","hChips");R.lag.forEach(function(s){c2.appendChild(mkEl("span","hChip lag",short(s)))});p.appendChild(c2);
    var hs=bt&&(bt.phaseStudy||[]).filter(function(x){return x.phase===ph})[0],tot=bt&&(bt.phaseStudy||[]).reduce(function(a,x){return a+(x.months||0)},0);
    p.appendChild(mkEl("div","hLbl","What usually comes next"));
    p.appendChild(mkEl("p","hTxt","After "+O.HOUR[ph]+" the cycle usually turns to "+O.HOUR[R.nx]+" ("+R.nx.toLowerCase()+")."+(hs?" In our 2017\u20132026 backtest, the S&P 500 rose the month after a "+O.HOUR[ph]+" month "+Math.round(hs.spyUp)+"% of the time, averaging "+(hs.spyNext>0?"+":"")+hs.spyNext.toFixed(2)+"%. The market spent "+hs.months+" of "+tot+" months here.":"")));
    sec.appendChild(p);
    /* 2. script meter */
    var m=mkEl("div","hSec");m.appendChild(mkEl("h3",null,"\ud83d\udcdc Script Meter"));
    if(R.meter==null)m.appendChild(mkEl("p","hTxt","Waiting for today's sector data."));else{
      var big=mkEl("div","hBig",R.meter+"%");big.appendChild(mkEl("small",null,R.meter>=65?"on script":R.meter>=40?"partly on script":"off script"));m.appendChild(big);
      var bar=mkEl("div","hMeter"),pin=mkEl("i");pin.style.left=R.meter+"%";bar.appendChild(pin);m.appendChild(bar);
      m.appendChild(mkEl("p","hTxt",R.meter>=65?"The market is following the "+O.HOUR[ph]+" playbook. The leaders are leading and the laggards are lagging, so the Play is trustworthy right now.":
        R.meter>=40?"The market is only partly following the playbook. Lean on it lightly and watch the Radar for which way it breaks.":
        "The market is off script. The sectors that should lead aren't. Be careful: either the read is about to change or the market is choppy."))}
    m.appendChild(mkEl("p","hNote","How it's scored: the share of this phase's leaders beating the S&P 500 over 5 days, plus the share of the opposite phase's sectors lagging it."));
    sec.appendChild(m);
    /* 3. radar */
    var r=mkEl("div","hSec");r.appendChild(mkEl("h3",null,"\ud83d\udce1 Radar \u00b7 live"));
    var seenK={};try{seenK=JSON.parse(localStorage.getItem("oh_hunt_seen")||"{}")}catch(e){}
    var day=new Date().toISOString().slice(0,10);
    if(!R.hits.length)r.appendChild(mkEl("p","hTxt","Quiet. Nothing on the Radar right now."));
    R.hits.forEach(function(h){var row=mkEl("div","hHit"+(seenK[h.k]!==day?" new":""));row.appendChild(mkEl("div","ic",h.ic));var t=mkEl("div");t.appendChild(mkEl("b",null,h.t));t.appendChild(mkEl("span",null,h.d));row.appendChild(t);r.appendChild(row)});
    r.appendChild(mkEl("p","hNote","Checks the Play against live sector moves and money flow, updated about every 30 minutes. Educational, not advice."));
    sec.appendChild(r);
    var nk={};R.hits.forEach(function(h){nk[h.k]=day});try{localStorage.setItem("oh_hunt_seen",JSON.stringify(nk))}catch(e){}
    O.setDot(false);
  }

  function state(){return Promise.all([getJSON("rotation.json").catch(function(){return null}),getJSON("backtest.json").catch(function(){return null})]).then(function(a){
    var s=O.state();s.rot=a[0];return [s,a[1]]})}
  O.load=function(sec){sec.textContent="";sec.appendChild(mkEl("p","hTxt","Loading The Hunt\u2026"));state().then(function(x){paint(sec,x[0],x[1])})};
  /* background check: light the tab dot + one Owl line for new Radar hits */
  O.check=function(){state().then(function(x){var R=radar(x[0],x[1]),seenK={};try{seenK=JSON.parse(localStorage.getItem("oh_hunt_seen")||"{}")}catch(e){}
    var day=new Date().toISOString().slice(0,10),fresh=R.hits.filter(function(h){return seenK[h.k]!==day});
    if(fresh.length){O.setDot(true);var said=localStorage.getItem("oh_hunt_said");if(said!==day+fresh[0].k){O.say("\ud83c\udfaf The Hunt: "+fresh[0].t+".");try{localStorage.setItem("oh_hunt_said",day+fresh[0].k)}catch(e){}}}})};
})();
