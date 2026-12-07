/* Owl Hours 5.1.5: COT positioning card (research only). Lazy-loaded by index.html on the Macro tab for owner/engineering.
   Reads arcos-cot/data/cot_latest.json (CFTC Commitments of Traders, weekly). Uses window.OHC. Not a trade signal. */
(function(){"use strict";
  var O=window.OHC,mkEl=O.mkEl,getJSON=O.getJSON,openSheet=O.openSheet;
  var BIG={"Disaggregated":["Managed Money","Funds"],"Traders in Financial Futures":["Asset Manager","Big investors"]};
  if(!document.getElementById("cotCss")){var st=document.createElement("style");st.id="cotCss";st.textContent=".cotGrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px;margin:10px 0}.cotCell{display:flex;flex-direction:column;gap:5px;text-align:left;padding:12px;border:1px solid var(--line);border-radius:12px;background:var(--panel);color:var(--fg);font:inherit}.cotCell small{font-size:12px;color:var(--muted)}.cotTop{display:flex;justify-content:space-between;gap:8px;align-items:baseline}.cotLean{font-size:12px;font-weight:600}.cotLean.up{color:var(--up)}.cotLean.dn{color:var(--down)}.cotLean.dim{color:var(--muted)}.cotBar{height:6px;border-radius:3px;background:rgba(127,140,180,.2);overflow:hidden}.cotBar i{display:block;height:100%;background:var(--brass);border-radius:3px}.cotTbl{width:100%;border-collapse:collapse;font-size:12.5px;margin:8px 0}.cotTbl th,.cotTbl td{padding:4px 6px;border-bottom:1px solid var(--line);text-align:right}.cotTbl th:first-child,.cotTbl td:first-child{text-align:left}.cotTbl .pos{color:var(--up)}.cotTbl .neg{color:var(--down)}";document.head.appendChild(st)}
  var ORDER=["ES","NQ","DX","GC","SI","CL"];
  function n(v){return v==null?"—":Math.round(v).toLocaleString()}
  function sg(v){return v==null?"—":(v>0?"+":v<0?"−":"")+Math.abs(Math.round(v)).toLocaleString()}
  function lean(d){return d==="bullish"?["Leaning up","up"]:d==="bearish"?["Leaning down","dn"]:["No clear lean","dim"]}
  function idxWord(i){return i==null?"":i>=80?"near a 3-year high":i<=20?"near a 3-year low":"middle of its 3-year range"}
  function bar(i){var b=mkEl("div","cotBar"),f=mkEl("i");f.style.width=Math.max(2,Math.min(100,i||0))+"%";b.appendChild(f);return b}
  function sheet(m,code){var bx=mkEl("div"),s=m.signal||{},fam=m.family,L=m.latest||{};
    bx.appendChild(mkEl("p","rcL",m.name+" · CFTC report "+(s.cot_report_date||"—")+" (published "+String(s.cot_published_at||"").slice(0,10)+")."));
    bx.appendChild(mkEl("p","rcL","Lean: "+lean(s.direction)[0]+" · "+(s.classification||"")+" · evidence "+(s.evidence_score==null?"—":s.evidence_score)+"/100."));
    var t=mkEl("table","cotTbl"),hr=mkEl("tr");["Group","Net","Week","3-yr index"].forEach(function(h){hr.appendChild(mkEl("th",null,h))});t.appendChild(hr);
    Object.keys(L).forEach(function(k){var r=L[k],tr=mkEl("tr");tr.appendChild(mkEl("td",null,k));tr.appendChild(mkEl("td",r.net>=0?"pos":"neg",sg(r.net)));tr.appendChild(mkEl("td",r.weekly_change>=0?"pos":"neg",sg(r.weekly_change)));tr.appendChild(mkEl("td",null,r.cot_index==null?"—":r.cot_index.toFixed(0)));t.appendChild(tr)});
    bx.appendChild(t);
    (s.components||[]).forEach(function(c){bx.appendChild(mkEl("p","rcL","• "+c))});
    (s.conflicting_evidence||[]).filter(function(c){return c&&c!=="none"}).forEach(function(c){bx.appendChild(mkEl("p","rcL","Against: "+c))});
    if(s.invalidation&&s.invalidation!=="n/a")bx.appendChild(mkEl("p","rcL","Wrong if: "+s.invalidation));
    bx.appendChild(mkEl("small",null,"Price: "+(s.price_source||"weekly close")+". Research only, not a recommendation."));
    openSheet(m.name+" positioning",bx)}
  function paint(host,d){host.textContent="";
    host.appendChild(mkEl("h3",null,"Who’s positioned where (COT)"));
    host.appendChild(mkEl("p","sub","Weekly CFTC futures positioning. The bar shows where big money sits vs the last 3 years. Research only · not a trade signal."));
    var g=mkEl("div","cotGrid"),M=(d&&d.markets)||{};
    ORDER.concat(Object.keys(M).filter(function(k){return ORDER.indexOf(k)<0})).forEach(function(code){var m=M[code];if(!m)return;
      var s=m.signal||{},big=BIG[m.family]||["Managed Money","Funds"],r=(m.latest||{})[big[0]]||{},ln=lean(s.direction);
      var c=mkEl("button","cotCell");c.type="button";
      var top=mkEl("div","cotTop");top.appendChild(mkEl("b",null,m.name));top.appendChild(mkEl("span","cotLean "+ln[1],ln[0]));c.appendChild(top);
      c.appendChild(mkEl("small",null,big[1]+" net "+sg(r.net)+" ("+sg(r.weekly_change)+" this week)"));
      c.appendChild(bar(r.cot_index));c.appendChild(mkEl("small","dim",idxWord(r.cot_index)));
      if(m.verification&&m.verification.status!=="VERIFIED")c.appendChild(mkEl("small","dn","Data not verified"));
      c.addEventListener("click",function(){sheet(m,code)});g.appendChild(c)});
    host.appendChild(g);
    var rd=null;Object.keys(M).some(function(k){rd=M[k].signal&&M[k].signal.cot_report_date;return rd});
    host.appendChild(mkEl("small","dim","Report date "+(rd||"—")+" · refreshed "+(d&&d.asOf?new Date(d.asOf).toLocaleString():"—")+" · tap a market for the detail."));
  }
  O.load=function(host){host.textContent="";host.appendChild(mkEl("p","sub","Loading positioning…"));
    return getJSON("arcos-cot/data/cot_latest.json").then(function(d){paint(host,d)}).catch(function(){host.textContent="";host.appendChild(mkEl("p","sub","COT data isn’t available right now."))})};
})();
