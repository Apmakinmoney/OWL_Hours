/* Owl Hours 5.1.20: Results + Reports on the Record tab (CEO Dec 10 2026). Lazy-loaded by index.html.
   Today's result card (paper books only) + every report, tap to read it in full.
   Public sees paper results and market reports; REAL ••7123 and CREATOR lines show only to the creator. */
(function(){"use strict";
  var O=window.OHR,mkEl=O.mkEl,getJSON=O.getJSON,openSheet=O.openSheet,creator=O.isCreator;
  if(!document.getElementById("rptCss")){var st=document.createElement("style");st.id="rptCss";st.textContent=
    ".rptSec{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:12px 14px;margin:0 0 14px}"+
    ".rptSec h3{font:700 11px var(--sans);letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin:0 0 8px}"+
    ".rptKpi{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:0 0 10px}"+
    ".rptKpi div{background:rgba(255,255,255,.04);border:1px solid var(--line);border-radius:12px;padding:8px}"+
    ".rptKpi b{display:block;font-size:18px}.rptKpi small{color:var(--muted);font-size:11px}"+
    ".rptL{margin:4px 0;font-size:13px;line-height:1.4}.rptL.mut{color:var(--muted)}"+
    ".rptRow{display:flex;justify-content:space-between;align-items:center;width:100%;text-align:left;background:none;border:0;border-top:1px solid var(--line);padding:10px 0;color:inherit;font:inherit;cursor:pointer}"+
    ".rptRow small{color:var(--muted)}.rptPre{white-space:pre-wrap;font:13px/1.5 var(--mono,ui-monospace,monospace);margin:0}"+
    ".rptTake{margin:10px 0 0;padding:10px;border-radius:12px;background:rgba(255,210,122,.08);border:1px solid #ffd27a44;font-size:13px;white-space:pre-wrap}"+
    ".pos{color:#4fd1a5}.neg{color:#ff5e7a}";document.head.appendChild(st)}

  function clean(t){if(creator())return t||"";
    return (t||"").split("\n").filter(function(l){return !/^\s*(REAL|CREATOR)\b|••\d{4}/.test(l)}).join("\n")}
  function money(v){v=+v||0;return (v>=0?"+$":"−$")+Math.abs(v).toLocaleString(undefined,{maximumFractionDigits:0})}
  function cls(v){return (+v||0)>=0?"pos":"neg"}

  function openReport(r){
    var bx=mkEl("div");bx.appendChild(mkEl("p","rptL mut","Loading…"));
    openSheet(r.name+" · "+r.date,bx);
    getJSON("hq/reports/"+r.file).then(function(d){bx.textContent="";
      bx.appendChild(mkEl("pre","rptPre",clean(d.text)||"(empty)"));
      if(d.ai_take)bx.appendChild(mkEl("div","rptTake","🧠 "+clean(d.ai_take)));
      bx.appendChild(mkEl("p","rptL mut",(creator()?"":"Paper results and market data only. ")+"Educational, not advice."))
    }).catch(function(){bx.textContent="";bx.appendChild(mkEl("p","rptL mut","Couldn't load this report."))})}

  function resultCard(box,date){
    var dayP=getJSON("arcos/robot/"+date+".json"),bookP=getJSON("arcos/virtual_robot.json"),scP=getJSON("arcos/virtual_scalp.json");
    Promise.all([dayP.catch(function(){return null}),bookP.catch(function(){return null}),scP.catch(function(){return null})]).then(function(r){
      var lg=r[0]||{},bk=r[1]||{},sc=r[2]||{},d=lg.day||{},sig=lg.signals||[],st=bk.stats||{};
      box.textContent="";box.appendChild(mkEl("h3",null,"📊 Today's results · "+date));
      var th=(lg.messages||[]).filter(function(m){return /^ARCOS thesis today/.test(m)}).pop();
      box.appendChild(mkEl("p","rptL","Regime "+(lg.regime||"—")+(th?" · "+th.replace("ARCOS thesis today: ","thesis "):"")));
      var closed=(bk.closed||[]).filter(function(x){return (x.closed||"").indexOf(date)===0});
      var dpnl=closed.reduce(function(a,x){return a+(x.pnl||0)},0),scd=(sc.days||{})[date]||{};
      var k=mkEl("div","rptKpi");
      [[sig.length,"setups seen"],[(d.entries||0)+" / "+(d.data_entries||0),"trades: strict / data"],[money(dpnl+(scd.pnl||0)),"paper P&L today"]].forEach(function(x,i){
        var c=mkEl("div");var b=mkEl("b",i===2?cls(dpnl+(scd.pnl||0)):null,String(x[0]));c.appendChild(b);c.appendChild(mkEl("small",null,x[1]));k.appendChild(c)});
      box.appendChild(k);
      closed.forEach(function(x){box.appendChild(mkEl("p","rptL",(x.mode==="data"?"🧪 ":"✅ ")+x.security+" · "+(x.pnl_pct>0?"+":"")+x.pnl_pct+"% · "+x.exit_reason+(x.failed&&x.failed.length?" · failed: "+x.failed.join("; "):"")))});
      if(scd.trades)box.appendChild(mkEl("p","rptL","Scalp: "+scd.trades+" trade(s), "+money(scd.pnl)+" · book $"+Math.round(sc.value||0)));
      var top={};sig.forEach(function(s){(s.why_not||[]).forEach(function(w){var q=/^volume/.test(w)?"low volume":w.split(" (")[0];top[q]=(top[q]||0)+1})});
      var tl=Object.keys(top).sort(function(a,b){return top[b]-top[a]}).slice(0,5);
      if(tl.length)box.appendChild(mkEl("p","rptL mut","Top blockers: "+tl.map(function(q){return q+" "+top[q]}).join(" · ")));
      var ft=st.by_failed_test||{},fk=Object.keys(ft);
      if(fk.length){box.appendChild(mkEl("p","rptL","Data mode scorecard (all days):"));
        fk.sort(function(a,b){return ft[b].trades-ft[a].trades}).slice(0,6).forEach(function(q){var f=ft[q];
          box.appendChild(mkEl("p","rptL mut","· failed "+q+": "+f.trades+" trades, "+f.wins+" wins, "+money(f.pnl)))})}
      /* 5.1.23 (CEO Dec 14): this week's win-rate goal. 70% on the rules that go live (strict); all books shown too. */
      var dd=new Date(date+"T12:00:00"),mon=new Date(dd);mon.setDate(dd.getDate()-((dd.getDay()+6)%7));var ms=mon.toISOString().slice(0,10);
      var wk=(bk.closed||[]).filter(function(x){return (x.closed||"").slice(0,10)>=ms}),sk=(sc.closed||[]).filter(function(x){return (x.closed||"").slice(0,10)>=ms});
      var sw=wk.filter(function(x){return (x.mode||"strict")==="strict"}),w=function(a){return a.filter(function(x){return (x.pnl||0)>0}).length};
      var all=wk.concat(sk),rate=sw.length?Math.round(100*w(sw)/sw.length):null;
      var gl=mkEl("p","rptL","🎯 Week goal 70% (strict, live rules): "+(rate==null?"no strict trades yet":w(sw)+"/"+sw.length+" = "+rate+"% "+(rate>=70?"✅ on track":"⚠️ below goal"))+
        " · all books "+w(all)+"/"+all.length+(all.length?" ("+Math.round(100*w(all)/all.length)+"%)":""));box.appendChild(gl);
      var bm=st.by_mode||{};box.appendChild(mkEl("p","rptL mut","Robot book all-time: "+(st.trades||0)+" trades, win "+(st.win_rate||0)+"%, "+money(st.pnl)+
        (bm.strict?" · strict "+bm.strict.trades+"/"+money(bm.strict.pnl):"")+(bm.data?" · data "+bm.data.trades+"/"+money(bm.data.pnl):"")+" · est. fills, paper only."))
    })}

  function load(sec){
    sec.textContent="";var rc=mkEl("div","rptSec");rc.appendChild(mkEl("p","rptL mut","Loading today's results…"));sec.appendChild(rc);
    var lst=mkEl("div","rptSec");lst.appendChild(mkEl("h3",null,"📄 Reports · tap to read"));sec.appendChild(lst);
    getJSON("hq/reports/index.json").then(function(ix){var rows=ix.reports||[];
      var rd=rows.filter(function(r){return r.mode==="robotday"})[0];
      resultCard(rc,rd?rd.date:new Date().toISOString().slice(0,10));
      var shown=0,seen={};rows.forEach(function(r){var latest=!seen[r.mode];seen[r.mode]=1;
        if(shown>=14)return;if(!latest&&shown>=6)return;shown++;
        var b=mkEl("button","rptRow");b.type="button";b.appendChild(mkEl("span",null,r.name));b.appendChild(mkEl("small",null,r.date+" ›"));
        b.addEventListener("click",function(){openReport(r)});lst.appendChild(b)});
      if(!rows.length)lst.appendChild(mkEl("p","rptL mut","No reports yet."))
    }).catch(function(){rc.textContent="";rc.appendChild(mkEl("p","rptL mut","Results load after the first robot day."));lst.appendChild(mkEl("p","rptL mut","Reports list not available yet."))})}
  O.load=load})();
