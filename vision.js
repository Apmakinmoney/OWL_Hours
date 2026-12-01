/* Owl Hours 4.8 · Vision tab (creator only). Loaded on demand by index.html, never for clients or Inner Circle.
   Daily P&L in three separate buckets (REAL / PAPER / CREATOR) · today, this week, all-time
   Log-a-trade form (builds the Discord "log" command) · Creator vs ARCOS scorecard · Vision Room latest. */
(function(){
  "use strict";
  var H=window.OHV;if(!H)return;
  var mk=H.mkEl,get=function(u){return H.getJSON(u).catch(function(){return null})};
  if(!document.getElementById("visCss")){var st=document.createElement("style");st.id="visCss";st.textContent=
    ".visCard{border:1px solid var(--line);border-radius:14px;padding:12px 14px;margin:12px 0;background:rgba(255,255,255,.02)}"+
    ".visCard h3{margin:0 0 8px;font-size:15px}.visT{width:100%;border-collapse:collapse;font-size:13px}"+
    ".visT th{font-size:11px;opacity:.7;text-align:right;font-weight:600;padding:4px 2px}.visT th:first-child,.visT td:first-child{text-align:left}"+
    ".visT td{text-align:right;padding:6px 2px;border-top:1px solid var(--line);font-variant-numeric:tabular-nums}.visT td small{display:block;opacity:.6;font-size:10px;white-space:normal;line-height:1.25}"+
    ".vUp{color:#5fd39a}.vDn{color:#ff7b7b}.visF{display:grid;grid-template-columns:1fr 1fr;gap:6px}.visF input{width:100%;box-sizing:border-box;background:transparent;color:inherit;border:1px solid var(--line);border-radius:8px;padding:8px;font:inherit;font-size:14px}"+
    ".visF .w2{grid-column:1/3}.visOut{margin-top:8px}.visNote{font-size:11.5px;opacity:.65;margin:8px 0 0}";
    document.head.appendChild(st)}
  function today(){return new Date().toLocaleDateString("en-CA",{timeZone:"America/Chicago"})}
  function weekStart(){var d=new Date(today()+"T12:00:00"),w=(d.getDay()+6)%7;d.setDate(d.getDate()-w);return d.toISOString().slice(0,10)}
  function num(v){return typeof v==="number"&&isFinite(v)?v:null}
  function money(v){if(v==null)return "—";var s=Math.abs(v)>=1000?Math.round(Math.abs(v)).toLocaleString():Math.abs(v).toFixed(2);return (v>0?"+$":v<0?"−$":"$")+s}
  function cell(v,sub){var td=mk("td",v==null?null:(v>0?"vUp":v<0?"vDn":null),money(v));if(sub)td.appendChild(mk("small",null,sub));return td}
  function dayOf(s){return String(s||"").slice(0,10)}
  function tradePnl(t){var p=num(t.pnl);if(p!=null)return p;if(num(t.entry)!=null&&num(t.exit)!=null)return (t.exit-t.entry)*(t.qty||1)*100;return null}
  function tradePct(t){var p=num(t.pnl_pct);if(p!=null)return p;if(num(t.entry)&&num(t.exit)!=null)return (t.exit/t.entry-1)*100;return null}
  function sums(rows,dateKey){var T=today(),W=weekStart(),o={d:0,w:0,a:0,n:0};rows.forEach(function(r){var p=tradePnl(r);if(p==null)return;var d=dayOf(r[dateKey]);o.a+=p;o.n++;if(d>=W)o.w+=p;if(d===T)o.d+=p});return o}
  function stats(rows){var c=rows.filter(function(r){return tradePnl(r)!=null}),w=c.filter(function(r){return tradePnl(r)>0}).length,pc=c.map(tradePct).filter(function(x){return x!=null});
    return {n:c.length,w:w,l:c.length-w,wr:c.length?Math.round(100*w/c.length):null,avg:pc.length?pc.reduce(function(a,b){return a+b},0)/pc.length:null}}
  function pct(v){return v==null?"—":(v>0?"+":"")+v.toFixed(1)+"%"}

  window.paintVision=async function(){
    var pane=document.querySelector('.pane[data-pane="vision"]');if(!pane)return;
    var sec=document.getElementById("visSec");if(!sec){sec=mk("section");sec.id="visSec";pane.appendChild(sec)}
    sec.textContent="";sec.appendChild(mk("p","sub","Loading…"));
    var R=await Promise.all(["arcos/account.json","arcos/virtual.json","arcos/virtual_explore.json","arcos/ceo_trades.json","arcos/pnl_history.json","arcos/creator_playbook.json","hq/vision/latest.json","arcos/watchbook.json"].map(get));
    var acct=R[0]||{},strict=R[1]||{},expl=R[2]||{},ceo=R[3]||{},hist=(R[4]&&R[4].days)||[],play=R[5]||{},vis=R[6],wb=R[7]||{};
    sec.textContent="";var T=today(),W=weekStart();

    /* 1. Daily P&L, three buckets */
    var c1=mk("div","visCard");c1.appendChild(mk("h3",null,"P&L · "+T));
    var tb=mk("table","visT"),hr=mk("tr");["","Today","Week","All-time"].forEach(function(h){hr.appendChild(mk("th",null,h))});tb.appendChild(hr);
    // REAL (••7123): today from account.json, week/all-time from the nightly history
    var rd=dayOf(acct.asOf)===T?num(acct.dayPnl):null,rw=0,ra=0,seen=false;
    hist.forEach(function(h){var v=num(h.real_day);if(v==null)return;ra+=v;if(h.date>=W)rw+=v;if(h.date===T)seen=true});
    if(rd!=null&&!seen){rw+=rd;ra+=rd}
    var tr=mk("tr");tr.appendChild(mk("td",null,"REAL ••7123"));tr.appendChild(cell(rd,acct.mode==="PAPER"?"paper mode":null));tr.appendChild(cell(hist.length||rd!=null?rw:null));tr.appendChild(cell(hist.length||rd!=null?ra:null,hist.length?"since "+hist[0].date.slice(5):"tracking starts tonight"));tb.appendChild(tr);
    // PAPER (active) = strict + explore; today/week = closed trades, all-time = value vs start (incl. open)
    var closed=(strict.closed||[]).concat(expl.closed||[]),ps=sums(closed,"closed");
    var pa=null;if(num(strict.value)!=null)pa=(strict.value-(strict.start||500))+(num(expl.value)!=null?expl.value-(expl.start||500):0);
    tr=mk("tr");tr.appendChild(mk("td",null,"PAPER (active)"));tr.appendChild(cell(ps.d));tr.appendChild(cell(ps.w));tr.appendChild(cell(pa,"strict "+money(num(strict.value)!=null?strict.value-(strict.start||500):null)+" · explore "+money(num(expl.value)!=null?expl.value-(expl.start||500):null)));tb.appendChild(tr);
    // CREATOR = your logged trades
    var ct=ceo.trades||[],cs=sums(ct,"date");
    tr=mk("tr");tr.appendChild(mk("td",null,"CREATOR (you)"));tr.appendChild(cell(cs.d));tr.appendChild(cell(cs.w));tr.appendChild(cell(cs.a,cs.n+" logged"));tb.appendChild(tr);
    c1.appendChild(tb);
    var ws=(wb.summary&&wb.summary.text)||null;if(ws)c1.appendChild(mk("p","visNote","Watchlist: "+ws));
    c1.appendChild(mk("p","visNote","Buckets never mix. Paper today/week = closed trades; all-time includes open trades at the bid. Week starts Monday."));
    sec.appendChild(c1);

    /* 2. Log a trade */
    var c2=mk("div","visCard");c2.appendChild(mk("h3",null,"Log a trade"));
    var f=mk("div","visF"),I={};
    [["sym","Symbol (SPCX)"],["exp","Expiry (MM/DD)"],["k","Strike + C/P (135C)"],["q","Contracts"],["in","Entry price"],["out","Exit price (blank if open)"],["why","Why: setup, flow, level","w2"]].forEach(function(x){var i=mk("input",x[2]||null);i.placeholder=x[1];i.autocomplete="off";if(x[0]==="q")i.value="1";if(x[0]==="exp"){var d=new Date(T+"T12:00:00");i.value=("0"+(d.getMonth()+1)).slice(-2)+"/"+("0"+d.getDate()).slice(-2)}if(/^(q|in|out)$/.test(x[0]))i.inputMode="decimal";I[x[0]]=i;f.appendChild(i)});
    c2.appendChild(f);var gb=mk("button","small","Make command");gb.type="button";c2.appendChild(gb);var out=mk("div","visOut");c2.appendChild(out);
    gb.addEventListener("click",function(){var v={};Object.keys(I).forEach(function(k){v[k]=I[k].value.trim()});
      if(!v.sym||!v.k||!v.in){out.textContent="Need symbol, strike and entry.";return}
      var cmd="log "+v.sym.toUpperCase()+" "+v.exp+" "+v.k.toUpperCase()+" x"+(v.q||"1")+" in "+v.in+(v.out?" out "+v.out:"")+(v.why?" why: "+v.why:"");
      out.textContent="";var code=mk("code",null,cmd);code.style.cssText="display:block;font-size:12px;word-break:break-all;margin:6px 0";out.appendChild(code);
      var cb=mk("button","small","Copy");cb.type="button";cb.addEventListener("click",function(){H.copy(cmd,cb)});out.appendChild(cb);
      out.appendChild(mk("p","visNote","Paste in #arcos-trading. ARCOS files it at the next run and adds the flow and level context."))});
    sec.appendChild(c2);

    /* 3. Creator vs ARCOS scorecard */
    var c3=mk("div","visCard");c3.appendChild(mk("h3",null,"Creator vs ARCOS"));
    var st3=mk("table","visT");hr=mk("tr");["","Trades","W/L","Win %","Avg"].forEach(function(h){hr.appendChild(mk("th",null,h))});st3.appendChild(hr);
    [["You",stats(ct)],["ARCOS strict",stats(strict.closed||[])],["ARCOS explore",stats(expl.closed||[])]].forEach(function(x){var s=x[1],r=mk("tr");r.appendChild(mk("td",null,x[0]));r.appendChild(mk("td",null,String(s.n)));r.appendChild(mk("td",null,s.w+"/"+s.l));r.appendChild(mk("td",null,s.wr==null?"—":s.wr+"%"));r.appendChild(mk("td",s.avg>0?"vUp":s.avg<0?"vDn":null,pct(s.avg)));st3.appendChild(r)});
    c3.appendChild(st3);
    var all=(strict.open||[]).concat(strict.closed||[],expl.open||[],expl.closed||[]),m={};
    all.forEach(function(t){var c=t.creator_match;if(c&&!/^none$/i.test(c))m[c]=(m[c]||0)+1});
    var mk3=Object.keys(m);c3.appendChild(mk("p","rcL",mk3.length?"ARCOS matched your setups: "+mk3.map(function(k){return k+" ×"+m[k]}).join(", "):"No ARCOS trade has matched one of your setups yet."));
    c3.appendChild(mk("p","visNote","Your playbook: "+((play.setups||[]).length)+" setups distilled by the Quant lab. Avg = average return per trade. Creator-only; never shown to Inner Circle."));
    sec.appendChild(c3);

    /* 4. Vision Room */
    var c4=mk("div","visCard");c4.appendChild(mk("h3",null,"The Architect"));
    c4.appendChild(mk("p","rcL",vis&&vis.title?vis.date+" · "+vis.kind+": "+vis.title+(vis.summary?" — "+vis.summary:""):"First memo Wednesday 6 AM."));
    c4.appendChild(mk("p","visNote","Sun 7 PM + Wed 6 AM in #vision-room. Answer with “pick 1A 2B”."));
    sec.appendChild(c4);

    /* 5. Creator controls (moved here from the old pop-up) */
    var c5=mk("div","visCard crBox");c5.appendChild(mk("h3",null,"Controls"));
    function row(label,cmd,note){var r=mk("div","crRow");r.appendChild(mk("b",null,label));if(note)r.appendChild(mk("small",null,note));r.appendChild(mk("code",null,cmd));var b=mk("button","small","Copy");b.type="button";b.addEventListener("click",function(){H.copy(cmd,b)});r.appendChild(b);return r}
    var vc=mk("p","sub","Inner Circle visits: …");c5.appendChild(vc);
    fetch("https://api.counterapi.dev/v1/owlhours-hq/inner-visits").then(function(r){return r.json()}).then(function(d){vc.textContent="Inner Circle app opens: "+(d.count!=null?d.count:"0")}).catch(function(){vc.textContent="Visit counter unavailable."});
    c5.appendChild(mk("h3",null,"Change the Inner Circle code"));
    var ni=mk("input","ownIn");ni.type="password";ni.placeholder="New Inner Circle code";var nb=mk("button","small","Make command");nb.type="button";var no=mk("div");
    nb.addEventListener("click",async function(){var c=ni.value.trim().toUpperCase();if(c.length<6){no.textContent="Use at least 6 characters.";return}var h=await H.sha(c);no.textContent="";no.appendChild(row("Paste this in #ceo-desk","inner hash "+h,"Only the scrambled code goes to Discord. Live in ~10 min; old-code users drop to Client view."))});
    var nr=mk("div","presets");nr.appendChild(ni);nr.appendChild(nb);c5.appendChild(nr);c5.appendChild(no);
    var CT=H.ctl()||{};c5.appendChild(mk("h3",null,"Trading"));
    c5.appendChild(mk("p","sub","ARCOS is "+(CT.trading_paused?"PAUSED":"running")+". Pause = no new entries; open trades keep their exits."));
    c5.appendChild(row("Pause","pause trading"));c5.appendChild(row("Resume","resume trading"));
    var more=mk("button","linkBtn","…");more.type="button";more.setAttribute("aria-label","More");var hid=mk("div");hid.hidden=true;
    hid.appendChild(row("Full shutdown","shutdown all","Site offline for all but you, robots stopped. Nothing deleted."));hid.appendChild(row("Bring it back","restore all"));
    more.addEventListener("click",function(){hid.hidden=!hid.hidden});c5.appendChild(more);c5.appendChild(hid);
    sec.appendChild(c5);
  };
  window.paintVision();
})();
