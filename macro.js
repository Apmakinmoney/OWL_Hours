/* Owl Hours 5.1.14: Macro page with more pop. Hero tiles, section tabs, colored calendar cards, icon headers.
   Lazy-loaded by index.html the first time the Macro tab opens. Uses window.OHM. Display only: no new data sources. */
(function(){"use strict";
  var O=window.OHM,mkEl=O.mkEl,getJSON=O.getJSON,pane=document.querySelector('.pane[data-pane="macro"]');if(!pane)return;
  var css=[
  /* hero tiles */
  ".macHero{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:4px 0 14px}",
  "@media(min-width:700px){.macHero{grid-template-columns:repeat(4,minmax(0,1fr))}}",
  ".mhT{position:relative;overflow:hidden;border-radius:18px;padding:14px 14px 12px;color:#fff;min-height:118px;display:flex;flex-direction:column;gap:2px;box-shadow:0 10px 24px -14px rgba(0,0,0,.8)}",
  ".mhT:after{content:'';position:absolute;right:-30px;top:-30px;width:110px;height:110px;border-radius:50%;background:rgba(255,255,255,.12)}",
  ".mhT .ic{font-size:22px;line-height:1}.mhT small{font:600 11.5px var(--sans);opacity:.9;letter-spacing:.04em;text-transform:uppercase}",
  ".mhT b{font:700 30px/1.05 var(--serif)}.mhT i{font-style:normal;font-size:12.5px;opacity:.92}",
  ".mhT.c1{background:linear-gradient(135deg,#ff8a5b,#c2432f)}.mhT.c2{background:linear-gradient(135deg,#4fd1a5,#1f7a63)}",
  ".mhT.c3{background:linear-gradient(135deg,#5b8cff,#3a3fb8)}.mhT.c4{background:linear-gradient(135deg,#ffd27a,#c08a1e);color:#1b1406}",
  /* section tabs */
  ".macTabs{position:sticky;top:0;z-index:15;display:flex;gap:6px;overflow-x:auto;padding:8px 0 10px;margin:0 0 6px;background:var(--bg);scrollbar-width:none}",
  ".macTabs::-webkit-scrollbar{display:none}",
  ".macTabs button{flex:none;border:1px solid var(--line);background:var(--panel);color:var(--fg);border-radius:999px;padding:7px 13px;font:600 13px var(--sans);min-height:0}",
  ".macTabs button[aria-pressed='true']{background:var(--brass);border-color:var(--brass);color:#1b1406}",
  ["cal","deals","metals","rates","cot"].map(function(k){return ".pane[data-msec='"+k+"'] > [data-msec-of]:not([data-msec-of='"+k+"']),.pane[data-msec='"+k+"'] > :not([data-msec-of]):not(.paneHead):not(.macHero):not(.macTabs){display:none!important}"}).join("\n"),
  /* icon + gradient headers */
  ".pane[data-pane='macro'] h3[data-ic]{display:flex;align-items:center;gap:10px;padding-bottom:6px;border-bottom:2px solid;border-image:linear-gradient(90deg,var(--hc,#e0b25b),transparent) 1}",
  ".pane[data-pane='macro'] h3[data-ic]:before{content:attr(data-ic);display:inline-flex;align-items:center;justify-content:center;width:34px;height:34px;border-radius:11px;font-size:18px;background:color-mix(in srgb,var(--hc,#e0b25b) 22%,transparent)}",
  /* calendar cards */
  ".pane[data-pane='macro'] .calDay{border:0;padding:0;margin:0 0 10px;display:block}",
  ".pane[data-pane='macro'] .calDate{display:flex;align-items:baseline;gap:8px;font:700 13px var(--sans);margin:0 0 6px}",
  ".pane[data-pane='macro'] .calDate .cdn{font:700 11px var(--sans);padding:2px 8px;border-radius:999px;background:var(--brass);color:#1b1406}",
  ".pane[data-pane='macro'] .calDate .cdn.later{background:rgba(127,140,180,.18);color:var(--muted)}",
  ".pane[data-pane='macro'] .calItem{--kc:#5b8cff;margin:0 0 6px;padding:10px 12px;border-radius:14px;background:linear-gradient(90deg,color-mix(in srgb,var(--kc) 20%,var(--panel)),var(--panel) 70%);border:1px solid color-mix(in srgb,var(--kc) 40%,var(--line));border-left:5px solid var(--kc)}",
  ".pane[data-pane='macro'] .k-fed{--kc:#e0b25b}.pane[data-pane='macro'] .k-cpi,.pane[data-pane='macro'] .k-pce,.pane[data-pane='macro'] .k-ppi{--kc:#ff7b66}",
  ".pane[data-pane='macro'] .k-jobs{--kc:#4fd1a5}.pane[data-pane='macro'] .k-gdp,.pane[data-pane='macro'] .k-retail{--kc:#7fd6ff}.pane[data-pane='macro'] .k-earnings{--kc:#a58bff}"
  ].join("\n");
  if(!document.getElementById("macCss")){var st=document.createElement("style");st.id="macCss";st.textContent=css;document.head.appendChild(st)}

  var MAP=[["calSec","cal","📅","#ff7b66"],["dealSec","deals","🤝","#a58bff"],["metalsCard","metals","🥇","#e0b25b"],["cryptoStrip","metals",null,null],["macroCards","rates","📈","#5b8cff"],["cotSec","cot","🧭","#4fd1a5"]];
  function tagSections(){tagSections2();var cs=document.getElementById("calSec");if(cs){var pt=cs.querySelector(".prTiles");if(pt&&pt.style.display!=="none"){pt.style.display="none";var hh=pt.previousElementSibling;if(hh&&hh.tagName==="H3")hh.style.display="none";var ms=pt.nextElementSibling;if(ms&&ms.classList.contains("mshort"))ms.style.display="none"}}}
  function tagSections2(){MAP.forEach(function(m){var n=document.getElementById(m[0]);if(!n)return;n.setAttribute("data-msec-of",m[1]);
    if(m[2])n.querySelectorAll("h3").forEach(function(h){h.setAttribute("data-ic",m[2]);h.style.setProperty("--hc",m[3])})})}

  function tabs(){if(document.getElementById("macTabs"))return;var t=mkEl("div","macTabs");t.id="macTabs";
    var T=[["all","All"],["cal","📅 Calendar"],["deals","🤝 Deals"],["metals","🥇 Metals"],["rates","📈 Rates"]];if(O.isOwner())T.push(["cot","🧭 COT"]);
    var cur=pane.getAttribute("data-msec")||"all";
    T.forEach(function(x){var b=mkEl("button",null,x[1]);b.type="button";b.dataset.k=x[0];b.setAttribute("aria-pressed",String(cur===x[0]));
      b.addEventListener("click",function(){pane.setAttribute("data-msec",x[0]);t.querySelectorAll("button").forEach(function(y){y.setAttribute("aria-pressed",String(y.dataset.k===x[0]))});O.buzz(5);
        var top=t.getBoundingClientRect().top+window.scrollY-8;if(window.scrollY>top)window.scrollTo(0,top)});t.appendChild(b)});
    var hero=document.getElementById("macHero");pane.insertBefore(t,hero?hero.nextSibling:pane.querySelector(".paneHead")?pane.querySelector(".paneHead").nextSibling:pane.firstChild)}

  function fmtLv(v,d){return v==null?"—":(+v).toFixed(d)}
  function hero(cal,lat){var h=document.getElementById("macHero");if(!h){h=mkEl("div","macHero");h.id="macHero";var ph=pane.querySelector(".paneHead");pane.insertBefore(h,ph?ph.nextSibling:pane.firstChild)}
    h.textContent="";var P=(cal&&cal.prints)||{},M=(lat&&lat.macro)||{};
    function tile(c,ic,lbl,val,note){var d=mkEl("div","mhT "+c);d.appendChild(mkEl("span","ic",ic));d.appendChild(mkEl("small",null,lbl));d.appendChild(mkEl("b",null,val));if(note)d.appendChild(mkEl("i",null,note));h.appendChild(d)}
    var cpi=P.cpi,pay=P.payrolls,y10=M.y10,vix=M.vix;
    tile("c1","🛒","Inflation (CPI)",cpi?cpi.value+"%":"—",cpi?(cpi.value>3?"Above the Fed’s comfort zone":"Near the Fed’s goal"):"");
    tile("c2","💼","Jobs last month",pay?((pay.value>=0?"+":"−")+Math.abs(pay.value)+"k"):"—",P.unrate?"Unemployment "+P.unrate.value+"%":"");
    tile("c3","🏦","10-year yield",y10?fmtLv(y10.level,2)+"%":"—",y10?(y10.dir>0?"▲ Rising":y10.dir<0?"▼ Falling":"Steady"):"");
    tile("c4","🌡️","Fear gauge (VIX)",vix?fmtLv(vix.level,1):"—",vix?(vix.level<15?"Calm":vix.level<22?"Normal":vix.level<30?"Choppy":"Bumpy"):"")}

  O.paint=function(){tagSections();if(!document.getElementById("macHero")){hero(null,null);Promise.all([getJSON("calendar.json").catch(function(){return null}),getJSON("latest.json").catch(function(){return null})]).then(function(r){hero(r[0],r[1])})}tabs()};
  new MutationObserver(function(){tagSections()}).observe(pane,{childList:true,subtree:true});
  O.paint();
})();
