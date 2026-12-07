/* Owl Hours 5.1.0: HQ office (Sims room, HQ rooms, change cards, office chat).
   Lazy-loaded by index.html the first time the office is opened (owner/engineering only). Uses window.OHO. */
(function(){"use strict";
  var O=window.OHO,$=O.$,mkEl=O.mkEl,el=O.el,openSheet=O.openSheet,agoTxt=O.agoTxt,getJSON=O.getJSON,etNow=O.etNow,
      BOTS=O.BOTS,officeData=O.officeData,REPO=O.REPO,wlGet=O.wlGet,lsGet=O.lsGet,buzz=O.buzz,reduce=O.reduce;
  var paintOffice,loadOffice;
  /* Sims-style bot office: one room, little people moving around */
  var officeAnim=null;
  paintOffice=function(){
    var b=$("officeSec");if(!b)return;b.textContent="";
    b.appendChild(mkEl("h3",null,"Bot office"));
    b.appendChild(mkEl("p","sub","Your robots at work. Diamond over each head: green = on shift, amber = late or reporting a problem, grey = off shift. Tap anyone."));
    var W=360,H=250,svg=el("svg",{viewBox:"0 0 "+W+" "+H,"class":"room"});
    // floor + walls
    var defs=el("defs",{},svg),pat=el("pattern",{id:"tiles",width:24,height:24,patternUnits:"userSpaceOnUse"},defs);el("rect",{width:24,height:24,fill:"#16224a"},pat);el("path",{d:"M0 0H24V24",fill:"none",stroke:"#1e2d5c","stroke-width":1},pat);
    el("rect",{x:0,y:0,width:W,height:H,rx:14,fill:"url(#tiles)"},svg);
    el("rect",{x:0,y:0,width:W,height:34,rx:14,fill:"#0b1430"},svg);el("rect",{x:0,y:26,width:W,height:8,fill:"#0b1430"},svg);
    [[30,8],[150,8],[270,8]].forEach(function(w){el("rect",{x:w[0],y:w[1],width:60,height:16,rx:3,fill:"#223566",stroke:"#2f3d6e"},svg);el("rect",{x:w[0]+3,y:w[1]+3,width:54,height:10,rx:2,fill:"#0a1022"},svg)});
    var ticker=el("text",{x:8,y:21,fill:"#7fd6ff","font-size":"8","font-family":"ui-monospace,monospace","class":"wallTick"},svg);ticker.textContent="OWL HOURS HQ · SPY · QQQ · XLK · GLD · BTC · OWL HOURS HQ";
    // props
    function prop(x,y,kind){var g=el("g",{transform:"translate("+x+","+y+")"},svg);
      if(kind==="plant"){el("rect",{x:-5,y:2,width:10,height:9,rx:2,fill:"#6b4a2b"},g);el("circle",{cx:0,cy:-3,r:8,fill:"#2c8c73"},g);el("circle",{cx:-5,cy:-7,r:5,fill:"#3fb98f"},g)}
      if(kind==="coffee"){el("rect",{x:-10,y:-14,width:20,height:24,rx:3,fill:"#3a4772"},g);el("rect",{x:-6,y:-8,width:12,height:6,rx:1,fill:"#e0b25b"},g);var st=el("path",{d:"M-2 -18 q2 -4 0 -8",stroke:"#c9d3f0","stroke-width":1.2,fill:"none","class":"steam"},g)}
      if(kind==="couch"){el("rect",{x:-28,y:-8,width:56,height:16,rx:6,fill:"#5b3fb0"},g);el("rect",{x:-28,y:-14,width:56,height:8,rx:4,fill:"#7a5fd0"},g)}
      if(kind==="board"){el("rect",{x:-26,y:-18,width:52,height:30,rx:3,fill:"#e8ecf8"},g);el("path",{d:"M-20 4 L-10 -6 L0 0 L10 -12 L20 -8",stroke:"#2c8c73","stroke-width":2,fill:"none"},g)}
      if(kind==="server"){el("rect",{x:-10,y:-22,width:20,height:34,rx:2,fill:"#0a1022",stroke:"#2f3d6e"},g);[0,1,2,3].forEach(function(k){el("circle",{cx:-4,cy:-16+k*8,r:1.6,fill:k%2?"#3dffb0":"#7fd6ff","class":"blink b"+k},g)})}
      return g}
    prop(22,232,"plant");prop(340,64,"plant");prop(336,226,"coffee");prop(180,226,"couch");prop(46,62,"board");prop(300,58,"server");
    // desks: 4 columns x 2 rows
    var DESK=[[60,110],[140,110],[220,110],[300,110],[60,175],[140,175],[220,175],[300,175]];
    DESK.forEach(function(d){el("rect",{x:d[0]-20,y:d[1]-4,width:40,height:12,rx:3,fill:"#2a3566",stroke:"#3a4772"},svg);el("rect",{x:d[0]-7,y:d[1]-15,width:14,height:10,rx:1.5,fill:"#0a1022",stroke:"#5b8cff","stroke-width":.8,"class":"mon"},svg)});
    var SPOTS={coffee:[322,222],couch:[180,214],board:[46,92],server:[284,78],window:[180,44]};
    var people=[],t=etNow();
    BOTS.forEach(function(bt,i){
      var d=officeData[bt.id],as=d&&(d.asOf||d.date),age=as?(Date.now()-new Date(as).getTime())/60000:1e9,onShift=bt.hours(t);
      var warn=d&&d.warnings&&d.warnings.length,late=age>bt.due&&(onShift||bt.id!=="quotes");
      var state=!d||late||warn?"late":onShift?"working":"asleep";
      var home=[DESK[i][0],DESK[i][1]+16];
      var g=el("g",{"class":"pp "+state,role:"button",tabindex:"0"},svg);
      var inner=el("g",{"class":"ppi"},g);
      el("ellipse",{cx:0,cy:9,rx:6,ry:2,fill:"#000","fill-opacity":".3"},inner);
      el("rect",{x:-3,y:1,width:2.4,height:7,rx:1,fill:"#1d2650","class":"lg l"},inner);el("rect",{x:.6,y:1,width:2.4,height:7,rx:1,fill:"#1d2650","class":"lg r"},inner);
      el("rect",{x:-5,y:-8,width:10,height:11,rx:3.5,fill:bt.col},inner);
      el("circle",{cx:0,cy:-12,r:4.6,fill:"#f2d3b3"},inner);
      el("path",{d:"M-4.6 -13 Q0 -19 4.6 -13 Q2 -15 -4.6 -13Z",fill:["#2b1d14","#6b4a2b","#1d1d1d","#c08040","#3a2a5a","#b03a52","#1d2650","#e0b25b"][i%8]},inner);
      var gem=el("path",{d:"M0 -27 L3.5 -22 L0 -17 L-3.5 -22Z",fill:state==="working"?"#3dffb0":state==="late"?"#e0b25b":"#8d9ac0","class":"gem"},g);
      if(state==="asleep"){var z=el("text",{x:5,y:-16,fill:"#e8ecf8","font-size":"7","font-weight":"700","class":"zz"},g);z.textContent="z"}
      var lab=el("text",{x:0,y:20,"text-anchor":"middle",fill:"#c9d3f0","font-size":"7.5","font-weight":"600","font-family":"DM Sans,system-ui,sans-serif"},g);lab.textContent=bt.n;
      var start=state==="asleep"?SPOTS[["couch","coffee","window"][i%3]].slice():home.slice();
      var p={g:g,bt:bt,state:state,x:start[0]+(i%3)*6-6,y:start[1],tx:null,ty:null,wait:Math.random()*60,home:home};
      g.setAttribute("transform","translate("+p.x+","+p.y+") scale(1.3)");
      g.addEventListener("click",function(){var bx=mkEl("div");bx.appendChild(mkEl("p","lsText",bt.n+" · "+bt.role));bx.appendChild(mkEl("p","rcL","Works "+bt.every+". Writes "+bt.f+"."));
        bx.appendChild(mkEl("p","rcL",state==="working"?"On shift now.":state==="asleep"?"Off shift, taking a break.":"Needs a look: late, or reported a problem."));
        bx.appendChild(mkEl("p","rcL","Last report: "+(as?new Date(as).toLocaleString():"none")+". Did: "+(d?bt.did(d):"nothing yet")+"."));
        if(d&&d.warnings&&d.warnings.length)bx.appendChild(mkEl("p","rcL","Problems: "+d.warnings.slice(0,6).join("; ")));
        var a=mkEl("a","btnLink","Open its runs on GitHub");a.href="https://github.com/"+REPO+"/actions";a.target="_blank";a.rel="noopener";bx.appendChild(a);openSheet(bt.n+"’s report",bx)});
      people.push(p)});
    b.appendChild(svg);
    // roster
    var ros=mkEl("div","roster");
    people.forEach(function(p){var d=officeData[p.bt.id],as=d&&(d.asOf||d.date),r=mkEl("div","rRow");r.appendChild(mkEl("i","lamp "+p.state));
      var tx=mkEl("div");tx.appendChild(mkEl("b",null,p.bt.n+" · "+p.bt.role));tx.appendChild(mkEl("small",null,(d?p.bt.did(d):"No report yet")+" · "+agoTxt(as)));r.appendChild(tx);ros.appendChild(r)});
    b.appendChild(ros);
    // movement
    if(officeAnim)clearInterval(officeAnim);
    if(reduce)return;
    officeAnim=setInterval(function(){
      if(!svg.isConnected){clearInterval(officeAnim);return}
      if(!svg.getBoundingClientRect().height)return;
      people.forEach(function(p){
        if(p.wait>0){p.wait--;p.g.classList.remove("walk");return}
        if(p.tx==null){
          var spot;
          if(p.state==="working"){spot=Math.random()<0.75?p.home:SPOTS[["coffee","board","server"][Math.floor(Math.random()*3)]]}
          else if(p.state==="late"){spot=[p.home[0]+(Math.random()*40-20),p.home[1]+(Math.random()*10)]}
          else spot=SPOTS[["couch","coffee","window","couch"][Math.floor(Math.random()*4)]];
          p.tx=spot[0]+(Math.random()*12-6);p.ty=spot[1]+(Math.random()*6-3);
        }
        var dx=p.tx-p.x,dy=p.ty-p.y,dist=Math.hypot(dx,dy),sp=p.state==="late"?1.4:p.state==="working"?1.1:0.6;
        if(dist<sp){p.x=p.tx;p.y=p.ty;p.tx=null;p.g.classList.remove("walk");
          var atDesk=Math.hypot(p.x-p.home[0],p.y-p.home[1])<10;p.g.classList.toggle("typing",p.state==="working"&&atDesk);
          p.wait=p.state==="working"&&atDesk?80+Math.random()*120:p.state==="asleep"?120+Math.random()*200:30+Math.random()*60}
        else{p.x+=dx/dist*sp;p.y+=dy/dist*sp;p.g.classList.add("walk");p.g.classList.remove("typing");p.g.querySelector(".ppi").setAttribute("transform",dx<0?"scale(-1,1)":"")}
        p.g.setAttribute("transform","translate("+p.x.toFixed(1)+","+p.y.toFixed(1)+") scale(1.3)");
      });
    },50);
  };

  /* ================= 3.97: Owl Hours HQ — rooms, departments, engineering, office chat ================= */
  var SKIN=["#5c3a21","#8d5524","#f1c27d","#a0673f","#ffdbac","#c68642","#7a4a2a","#e0ac69","#f6d7b8","#6b4423"];
  var HAIR=["#1d1d1d","#2b1d14","#6b4a2b","#1d1d1d","#c08040","#3a2a1a","#e0b25b","#1d1d1d","#8a5a2b","#b03a52"];
  var HQ={office:null,changes:null,people:[],timer:null,room:0};
  var CEO_EMAIL="thearchitectceo@gmail.com";
  function hqHash(s){var h=0;for(var i=0;i<s.length;i++)h=(h*31+s.charCodeAt(i))|0;return Math.abs(h)}
  var ROOMS=[
    {id:"floor",n:"Open floor",cap:"Everyone at once. Swipe for each room, or tap a room name."},
    {id:"exec",n:"Exec suite",cap:"You run the company. Morgan, your Chief of Staff, writes the one evening report. Wren writes your morning read."},
    {id:"trade",n:"Trading floor",cap:"Prices, crypto and paper money robots."},
    {id:"csuite",n:"C-suite & board",cap:"Ravi (CTO), Kenji (security) and 2 advisors. They weigh in at the Friday exec meeting. You outrank everyone."},
    {id:"invest",n:"Investment office",cap:"Grant (CIO) runs strategy and the Sunday memo. Nia (CFO) tracks the money."},
    {id:"arcos",n:"ARCOS floor",cap:"Adam runs ARCOS 2.0: Nathan (investments), Rafael (trading), Soren (quant), Hana (risk), Vivian (broker-dealer ops). Sal challenges every trade."},
    {id:"quant",n:"Quant lab",cap:"Iris and 4 quants: the Mon/Wed/Fri 3:25 pm engine, backtests, the signal library and Owl clock upgrades."},
    {id:"research",n:"Research lab",cap:"Robots that score the sectors, keep the calendar and run the backtest."},
    {id:"web",n:"Web & data",cap:"The company-research robot."},
    {id:"compliance",n:"Compliance",cap:"Diane (CCO) checks every trade in the evening report and can veto any ARCOS trade."},
    {id:"growth",n:"Product",cap:"Maya owns the app roadmap."},
    {id:"eng",n:"Engineering",cap:"Atlas leads 4 engineers and 3 coders (Tess runs the robot tests). Every change comes to you as a request first."}];
  function hqBot(id){return BOTS.filter(function(b){return b.id===id})[0]}
  var DEPT={
    cos:{n:"Morgan",role:"Chief of Staff",col:"#ff5e7a",every:"7:00 am and 4:30 pm CT, weekdays",job:"Rolls up every robot into your report and flags what needs your eyes. Answers your office chat."},
    watch:{n:"Jules",role:"Watchlist desk",col:"#4fd1a5",every:"with each report",job:"Your names: biggest movers, 52-week highs and lows, earnings this week, top headline."},
    metals:{n:"Sterling",role:"Metals desk",col:"#c9d3f0",every:"with each report",job:"Gold, silver, platinum and palladium: price, 20-day move, and trend vs the 50/200-day averages."},
    risk:{n:"Ray",role:"Risk lead",col:"#ff8a5b",every:"with each report and every desk run",job:"Leads Bea, Sofia and Malik. Watches the paper and real portfolios for drawdowns and can veto any trade that breaks a rule."},
    site:{n:"Webb",role:"Website director",col:"#5b8cff",every:"with each report",job:"Loads the live site and its data files, and checks the site shows the newest data."},
    qa:{n:"Ada",role:"Data QA inspector",col:"#a58bff",every:"with each report",job:"Catches missing prices, missing sector trends, missing company detail and new robot warnings."},
    hr:{n:"Harper",role:"HR director",col:"#ffd166",every:"Saturdays",weekly:true,job:"Grades every robot on its last 7 days of runs from GitHub: success rate and failures."},
    innovation:{n:"Nova",role:"Innovation director",col:"#7fd6ff",every:"Saturdays",weekly:true,job:"Reads the backtest and proposes the next test to run."}};
  var ENG=[{n:"Kai",area:"app",role:"App screens"},{n:"Mina",area:"robots",role:"Data robots"},{n:"Theo",area:"charts",role:"Charts & visuals"},{n:"Omar",area:"infra",role:"Speed, safety, tests & workflows"}];
  var CODERS=[["Zoe"],["Leo"],[],["Tess"]];
  function hqStaff(){
    var S=[{n:"You",role:"CEO & Founder",room:"exec",kind:"ceo",col:"#e0b25b"},{dept:"cos",room:"exec"},{bot:"read",room:"exec"},
      {bot:"quotes",room:"trade"},{bot:"crypto",room:"trade"},{bot:"paper",room:"trade"},

      {n:"Grant",role:"CIO",room:"invest",kind:"desk",exec:true,hrs:"cio",col:"#e0b25b",every:"8:45 and 11:45 am desk runs, Sunday 6:37 pm memo",job:"Chief Investment Officer. Vets every trade before it reaches you and writes the Sunday investment memo."},
      {n:"Nia",role:"CFO",room:"invest",kind:"desk",exec:true,hrs:"cfo",col:"#4fd1a5",every:"Sunday 6:37 pm",job:"Chief Financial Officer. Real vs paper P&L, realized gains and tax lots, app costs, and the revenue plan."},
      {bot:"daily",room:"research"},{bot:"cal",room:"research"},{bot:"bt",room:"research"},
      {bot:"co",room:"web"},
      {n:"Ravi",role:"CTO",room:"csuite",kind:"desk",hrs:"fri",col:"#3dffb0",every:"Friday exec meeting",job:"Over Atlas and engineering: architecture, the 4.0 lean app, security with Kenji.",exec:true},
      {n:"Kenji",role:"Chief Information Security Officer",room:"csuite",kind:"desk",hrs:"fri",col:"#a58bff",every:"Friday exec meeting",job:"Keeps keys, secrets and accounts safe; reviews every new connection.",exec:true},
      {n:"Harold",role:"Board · ex-hedge-fund PM",room:"csuite",kind:"desk",hrs:"fri",col:"#c9d3f0",every:"Friday exec meeting",job:"Advisory board. Pressure-tests strategy and risk. Advises only; the CEO decides.",exec:true},
      {n:"Amara",role:"Board · former regulator",room:"csuite",kind:"desk",hrs:"fri",col:"#c9d3f0",every:"Friday exec meeting",job:"Advisory board. Regulatory and compliance perspective.",exec:true},
      {n:"Adam",role:"President of ARCOS",room:"arcos",kind:"desk",hrs:"arcos",col:"#e0b25b",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Runs the whole ARCOS project. Signs off on the chain of command; reports only to you.",exec:true},
      {n:"Nathan",role:"Head Portfolio Manager",room:"arcos",kind:"desk",hrs:"arcos",col:"#e0b25b",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Builds ARCOS trade ideas. Leads Elena, Tomas, Andre and Zara.",exec:true},
      {n:"Elena",role:"Fundamental analyst",room:"arcos",kind:"desk",hrs:"arcos",col:"#5b8cff",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Earnings, valuation and catalysts for every ARCOS idea."},
      {n:"Tomas",role:"Technical analyst",room:"arcos",kind:"desk",hrs:"arcos",col:"#5b8cff",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"VWAP, opening range, prior-day levels, 20/50-day trends."},
      {n:"Andre",role:"Futures & macro reader",room:"arcos",kind:"desk",hrs:"arcos",col:"#5b8cff",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Reads ES, NQ and GC futures for direction (analysis only)."},
      {n:"Zara",role:"Macro strategist",room:"arcos",kind:"desk",hrs:"arcos",col:"#5b8cff",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Rates, Fed and dollar context for ARCOS trades."},
      {n:"Rafael",role:"Head of Trading",room:"arcos",kind:"desk",hrs:"arcos",col:"#ff8a5b",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Owns execution. Leads Luis, Viktor and Mei.",exec:true},
      {n:"Luis",role:"Execution trader",room:"arcos",kind:"desk",hrs:"arcos",col:"#ff8a5b",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Places orders: limit at mid, walk-ups, take-profits; runs the 12:50 close-out."},
      {n:"Viktor",role:"Options strategist",room:"arcos",kind:"desk",hrs:"arcos",col:"#ff8a5b",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Picks strikes and expiries: delta 0.30–0.40 for 0DTE, 0.40–0.60 for swings."},
      {n:"Mei",role:"Volatility analyst",room:"arcos",kind:"desk",hrs:"arcos",col:"#ff8a5b",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Implied volatility and option pricing checks."},
      {n:"Soren",role:"Head of Quant & Systematic",room:"arcos",kind:"desk",hrs:"arcos",col:"#3dffb0",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Systematic research for ARCOS. Leads Sanjay, Ines and Jonah.",exec:true},
      {n:"Sanjay",role:"Quant",room:"arcos",kind:"desk",hrs:"arcos",col:"#3dffb0",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Signal math and rule backtests."},
      {n:"Ines",role:"Machine-learning researcher",room:"arcos",kind:"desk",hrs:"arcos",col:"#3dffb0",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Pattern research on intraday SPY/QQQ."},
      {n:"Jonah",role:"Portfolio analytics",room:"arcos",kind:"desk",hrs:"arcos",col:"#3dffb0",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Risk analytics and exposure, BlackRock-consultant style."},
      {n:"Hana",role:"Chief Risk Officer, ARCOS",room:"arcos",kind:"desk",hrs:"arcos",col:"#ff5e7a",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Can veto any ARCOS trade. Watches the daily −50% stop and kill switch.",exec:true},
      {n:"Ola",role:"Risk analyst",room:"arcos",kind:"desk",hrs:"arcos",col:"#ff5e7a",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Checks limits, open positions and day-trade counts."},
      {n:"Vivian",role:"Head of Broker-Dealer & Operations",room:"arcos",kind:"desk",hrs:"arcos",col:"#a58bff",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Records, settlement and client services. Leads Owen, Kofi and Bianca.",exec:true},
      {n:"Owen",role:"Trade records & journal",room:"arcos",kind:"desk",hrs:"arcos",col:"#a58bff",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Logs every trade: entry, exit, why, result."},
      {n:"Kofi",role:"Settlement & operations",room:"arcos",kind:"desk",hrs:"arcos",col:"#a58bff",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Confirms fills, cash and settlement."},
      {n:"Bianca",role:"Prime & client services",room:"arcos",kind:"desk",hrs:"arcos",col:"#a58bff",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Account setup, transfers and the future client side."},
      {n:"Sal",role:"Veteran advisor · 30-year floor trader",room:"arcos",kind:"desk",hrs:"arcos",col:"#e0b25b",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Challenges every trade. Two objections and it doesn't happen.",exec:true},
      {n:"Iris",role:"Head Quant",room:"quant",kind:"desk",hrs:"quant",col:"#3dffb0",every:"3:25 pm weekdays",job:"Runs the daily 3:25 pm research note and the 0DTE backtest.",exec:true},
      {n:"Felix",role:"Quant researcher",room:"quant",kind:"desk",hrs:"quant",col:"#3dffb0",every:"3:25 pm weekdays",job:"0DTE SPY/QQQ pattern research."},
      {n:"Noor",role:"Quant researcher",room:"quant",kind:"desk",hrs:"quant",col:"#3dffb0",every:"3:25 pm weekdays",job:"Signal library: momentum, mean-reversion, volatility."},
      {n:"Pavel",role:"Quant researcher",room:"quant",kind:"desk",hrs:"quant",col:"#3dffb0",every:"3:25 pm weekdays",job:"Backtests every ARCOS rule on past data."},
      {n:"Tara",role:"Quant researcher",room:"quant",kind:"desk",hrs:"quant",col:"#3dffb0",every:"3:25 pm weekdays",job:"Owl clock model upgrades."},
      {n:"Diane",role:"Chief Compliance Officer",room:"compliance",kind:"desk",hrs:"arcos",col:"#c9d3f0",every:"8:45 · 11:45 · 12:50 ARCOS runs",job:"Reports to you. Can veto trades: restricted list (HOOD), wash sales, order size.",exec:true},
      {n:"Maya",role:"Head of Product",room:"growth",kind:"desk",hrs:"fri",col:"#ff9bd0",every:"Friday exec meeting",job:"The app roadmap: what ships next and why.",exec:true},
      {n:"Atlas",role:"Lead engineer",room:"eng",kind:"eng",area:"all",col:"#3dffb0",job:"Plans every change, splits it across the team, and sends you the approval request: what, why, which files."}];
    ENG.forEach(function(e,i){S.push({n:e.n,role:"Engineer · "+e.role,room:"eng",kind:"eng",area:e.area,col:"#5b8cff",lead:true,job:"Owns "+e.role.toLowerCase()+". Reports to Atlas."+(CODERS[i].length?" Coder: "+CODERS[i].join(" and ")+".":"")});
      CODERS[i].forEach(function(c){S.push({n:c,role:"Coder · "+e.role,room:"eng",kind:"eng",area:e.area,col:"#8d9ac0",boss:e.n,job:"Writes and tests code for "+e.n+"’s "+e.role.toLowerCase()+" work."})})});
    return S.map(function(s){
      if(s.bot){var b=hqBot(s.bot);return {n:b.n,role:b.role,room:s.room,kind:"bot",bt:b,col:b.col,every:b.every,job:"Writes "+b.f+"."}}
      if(s.dept){var d=DEPT[s.dept];return {n:d.n,role:d.role,room:s.room,kind:"dept",key:s.dept,col:d.col,every:d.every,job:d.job,weekly:d.weekly}}
      return s})}
  function ctNow(){var t=etNow();return {dow:t.dow,mins:t.mins-60}}
  function hqSec(k){var o=HQ.office;if(!o)return null;if(k==="cos")return o.cos;return o[k]||null}
  function pendingChanges(){return ((HQ.changes&&HQ.changes.changes)||[]).filter(function(c){return c.status==="pending"})}
  function stateOf(p){
    var t=ctNow();
    if(p.kind==="ceo")return "ceo";
    if(p.kind==="hold")return "asleep";
    if(p.kind==="bot"){var d=officeData[p.bt.id],as=d&&(d.asOf||d.date),age=as?(Date.now()-new Date(as).getTime())/60000:1e9,on=p.bt.hours(etNow());
      var warn=d&&d.warnings&&d.warnings.length,late=age>p.bt.due&&(on||p.bt.id!=="quotes");return !d||late||warn?"late":on?"working":"asleep"}
    if(p.kind==="dept"){var s=hqSec(p.key);if(!s)return "asleep";var age=(Date.now()-new Date(s.asOf).getTime())/3600000,wk=t.dow===0||t.dow===6||(t.dow===1&&t.mins<1050);
      if(age>(p.weekly?24*8:20+(wk?72:0)))return "late";
      if(s.ok===false||(s.needs&&s.needs.length)||(s.warn&&s.warn.length))return "late";
      if(p.weekly)return t.dow===6&&t.mins>=600&&t.mins<720?"working":"asleep";
      return t.dow>0&&t.dow<6&&t.mins>=390&&t.mins<=1050?"working":"asleep"}
    if(p.kind==="desk"){var wd=t.dow>0&&t.dow<6,m=t.mins,on=p.hrs==="am"?wd&&m>=455&&m<=735:p.hrs==="desk"?wd&&m>=520&&m<=735:p.hrs==="cio"?(wd&&m>=520&&m<=735)||(t.dow===0&&m>=1100&&m<=1160):p.hrs==="cfo"?t.dow===0&&m>=1100&&m<=1160:p.hrs==="arcos"?wd&&m>=520&&m<=790:p.hrs==="quant"?wd&&m>=900&&m<=965:p.hrs==="fri"?t.dow===5&&m>=1020&&m<=1075:false;
      return on?"working":wd&&m>=420&&m<=1050?"idle":"asleep"}
    if(p.kind==="eng"){var pc=pendingChanges();if(!pc.length)return "idle";if(p.area==="all")return "working";
      return pc.some(function(c){return (c.areas||[]).indexOf(p.area)>=0})?"working":"idle"}
    return "idle"}
  var GEM={ceo:"#e0b25b",working:"#3dffb0",late:"#e0b25b",asleep:"#8d9ac0",idle:"#7fd6ff"};
  function personSvg(parent,p,i,state){
    var g=el("g",{"class":"pp "+state,role:"button",tabindex:"0"},parent),inner=el("g",{"class":"ppi"},g),h=hqHash(p.n);
    el("ellipse",{cx:0,cy:9,rx:6,ry:2,fill:"#000","fill-opacity":".3"},inner);
    el("rect",{x:-3,y:1,width:2.4,height:7,rx:1,fill:"#1d2650","class":"lg l"},inner);el("rect",{x:.6,y:1,width:2.4,height:7,rx:1,fill:"#1d2650","class":"lg r"},inner);
    el("rect",{x:-3.4,y:7,width:3,height:1.8,rx:.8,fill:"#0a0f20"},inner);el("rect",{x:.5,y:7,width:3,height:1.8,rx:.8,fill:"#0a0f20"},inner);
    var suit=p.kind==="ceo"||p.exec,skin=SKIN[h%SKIN.length];
    el("rect",{x:-7,y:-7,width:2.2,height:8,rx:1.1,fill:suit?"#151a2e":p.col,"class":"arm l"},inner);el("rect",{x:4.8,y:-7,width:2.2,height:8,rx:1.1,fill:suit?"#151a2e":p.col,"class":"arm r"},inner);
    el("circle",{cx:-5.9,cy:1.6,r:1.1,fill:skin},inner);el("circle",{cx:5.9,cy:1.6,r:1.1,fill:skin},inner);
    el("rect",{x:-5,y:-8,width:10,height:11,rx:3.5,fill:suit?"#151a2e":p.col},inner);
    if(suit){el("path",{d:"M-2.2 -8 L2.2 -8 L0 -3Z",fill:"#e8ecf8"},inner);el("path",{d:"M-.8 -7 L.8 -7 L1.2 -1 L0 1 L-1.2 -1Z",fill:p.kind==="ceo"?"#e0b25b":p.col},inner)}
    else el("path",{d:"M-2 -8 L0 -5.6 L2 -8",stroke:"#0a1022","stroke-opacity":".35","stroke-width":.8,fill:"none"},inner);
    el("circle",{cx:0,cy:-12,r:4.6,fill:skin},inner);
    var ey=el("g",{"class":"eyes"},inner);el("circle",{cx:-1.6,cy:-11.8,r:.65,fill:"#0a0f20"},ey);el("circle",{cx:1.6,cy:-11.8,r:.65,fill:"#0a0f20"},ey);
    if(state==="working"||state==="ceo")el("path",{d:"M-1.3 -9.9 Q0 -8.9 1.3 -9.9",stroke:"#5a2a1a","stroke-width":.5,fill:"none"},inner);
    var hair=HAIR[(h>>3)%HAIR.length];
    if(h%3===0)el("path",{d:"M-4.8 -12 Q-5.4 -18.5 0 -18 Q5.4 -18.5 4.8 -12 Q3 -16 -4.8 -12Z",fill:hair},inner);
    else if(h%3===1){el("path",{d:"M-4.6 -13 Q0 -19 4.6 -13 Q2 -15 -4.6 -13Z",fill:hair},inner);el("rect",{x:-5.2,y:-14,width:2,height:7,rx:1,fill:hair},inner);el("rect",{x:3.2,y:-14,width:2,height:7,rx:1,fill:hair},inner)}
    else el("path",{d:"M-4.6 -13 Q0 -18 4.6 -13 Q2 -15.4 -4.6 -13Z",fill:hair},inner);
    if(p.kind==="ceo")el("path",{d:"M-4.5 -16 L-4.5 -21 L-2.2 -18.4 L0 -22 L2.2 -18.4 L4.5 -21 L4.5 -16Z",fill:"#e0b25b",stroke:"#fff3c4","stroke-width":".5","class":"crown"},g);
    if(p.key==="cos")el("path",{d:"M-5 -13 Q0 -20 5 -13 M5 -13 L6 -10",stroke:"#e8ecf8","stroke-width":".9",fill:"none"},inner);
    if(p.kind!=="ceo")el("path",{d:"M0 -27 L3.5 -22 L0 -17 L-3.5 -22Z",fill:GEM[state],"class":"gem"},g);
    if(state==="asleep"){var z=el("text",{x:5,y:-16,fill:"#e8ecf8","font-size":"7","font-weight":"700","class":"zz"},g);z.textContent="z"}
    var lab=el("text",{x:0,y:20,"text-anchor":"middle",fill:p.kind==="ceo"?"#e0b25b":"#c9d3f0","font-size":"7.5","font-weight":p.kind==="ceo"?"800":"600","font-family":"DM Sans,system-ui,sans-serif"},g);lab.textContent=p.kind==="ceo"?"CEO":p.n;
    return g}
  function hqProp(svg,x,y,kind){var g=el("g",{transform:"translate("+x+","+y+")"},svg);
    if(kind==="plant"){el("rect",{x:-5,y:2,width:10,height:9,rx:2,fill:"#6b4a2b"},g);el("circle",{cx:0,cy:-3,r:8,fill:"#2c8c73"},g);el("circle",{cx:-5,cy:-7,r:5,fill:"#3fb98f"},g)}
    if(kind==="coffee"){el("rect",{x:-10,y:-14,width:20,height:24,rx:3,fill:"#3a4772"},g);el("rect",{x:-6,y:-8,width:12,height:6,rx:1,fill:"#e0b25b"},g);el("path",{d:"M-2 -18 q2 -4 0 -8",stroke:"#c9d3f0","stroke-width":1.2,fill:"none","class":"steam"},g)}
    if(kind==="couch"){el("rect",{x:-28,y:-8,width:56,height:16,rx:6,fill:"#5b3fb0"},g);el("rect",{x:-28,y:-14,width:56,height:8,rx:4,fill:"#7a5fd0"},g)}
    if(kind==="board"){el("rect",{x:-26,y:-18,width:52,height:30,rx:3,fill:"#e8ecf8"},g);el("path",{d:"M-20 4 L-10 -6 L0 0 L10 -12 L20 -8",stroke:"#2c8c73","stroke-width":2,fill:"none"},g)}
    if(kind==="sprint"){el("rect",{x:-30,y:-18,width:60,height:30,rx:3,fill:"#e8ecf8"},g);[["#ffd166",-24],["#4fd1a5",-8],["#ff9bd0",8]].forEach(function(c){[0,1,2].forEach(function(k){el("rect",{x:c[1],y:-13+k*8,width:13,height:6,rx:1,fill:c[0]},g)})});var t=el("text",{x:0,y:16,"text-anchor":"middle",fill:"#8d9ac0","font-size":"5"},g);t.textContent="TO DO · DOING · DONE"}
    if(kind==="server"){el("rect",{x:-10,y:-22,width:20,height:34,rx:2,fill:"#0a1022",stroke:"#2f3d6e"},g);[0,1,2,3].forEach(function(k){el("circle",{cx:-4,cy:-16+k*8,r:1.6,fill:k%2?"#3dffb0":"#7fd6ff","class":"blink b"+k},g)})}
    if(kind==="trophy"){el("rect",{x:-22,y:-2,width:44,height:5,rx:1,fill:"#3a4772"},g);el("path",{d:"M-6 -2 L6 -2 L4 -12 L-4 -12Z",fill:"#e0b25b"},g);el("rect",{x:-14,y:-9,width:5,height:7,fill:"#5b8cff"},g);el("rect",{x:10,y:-10,width:5,height:8,fill:"#ff5e7a"},g)}
    if(kind==="wallscreen"){el("rect",{x:-30,y:-20,width:60,height:34,rx:3,fill:"#0a1022",stroke:"#e0b25b","stroke-opacity":".6"},g);el("circle",{cx:-14,cy:-3,r:10,fill:"none",stroke:"#7fd6ff","stroke-width":1.2},g);el("line",{x1:-14,y1:-3,x2:-8,y2:3,stroke:"#e0b25b","stroke-width":1.4,"class":"needleSpin"},g);el("polyline",{points:"2,6 8,0 13,3 19,-8 26,-5",fill:"none",stroke:"#3dffb0","stroke-width":1.2,"class":"monLn"},g)}
    if(kind==="rug"){el("ellipse",{cx:0,cy:0,rx:60,ry:18,fill:"#3a2a5a","fill-opacity":".55",stroke:"#e0b25b","stroke-opacity":".35"},g)}
    return g}
  function walls(svg,W,H,title){
    var defs=el("defs",{},svg),pid="tl"+Math.random().toString(36).slice(2,7),pat=el("pattern",{id:pid,width:24,height:24,patternUnits:"userSpaceOnUse"},defs);el("rect",{width:24,height:24,fill:"#16224a"},pat);el("path",{d:"M0 0H24V24",fill:"none",stroke:"#1e2d5c","stroke-width":1},pat);
    el("rect",{x:0,y:0,width:W,height:H,rx:14,fill:"url(#"+pid+")"},svg);el("rect",{x:0,y:0,width:W,height:34,rx:14,fill:"#0b1430"},svg);el("rect",{x:0,y:26,width:W,height:8,fill:"#0b1430"},svg);
    var t=el("text",{x:12,y:22,fill:"#e0b25b","font-size":"9","font-weight":"800","letter-spacing":"1.5","font-family":"DM Sans,system-ui,sans-serif"},svg);t.textContent=title.toUpperCase()}
  function hqDesk(svg,x,y,col,big){var w=big?64:34;el("rect",{x:x-5.5,y:y+8,width:11,height:8,rx:2.5,fill:"#2a1f4a",stroke:"#3a2a5a"},svg);el("rect",{x:x-w/2,y:y-4,width:w,height:big?14:11,rx:3,fill:big?"#4a3420":"#2a3566",stroke:big?"#e0b25b":"#3a4772","stroke-opacity":big?".6":"1"},svg);
    el("rect",{x:x-7,y:y-15,width:14,height:10,rx:1.5,fill:"#0a1022",stroke:col||"#5b8cff","stroke-width":.8,"class":"mon"},svg);el("polyline",{points:(x-5)+","+(y-8)+" "+(x-2)+","+(y-11)+" "+(x+1)+","+(y-9)+" "+(x+5)+","+(y-13),fill:"none",stroke:col||"#3dffb0","stroke-width":.8,"class":"monLn"},svg);if(big)el("rect",{x:x+10,y:y-13,width:12,height:8,rx:1.5,fill:"#0a1022",stroke:"#e0b25b","stroke-width":.8,"class":"mon"},svg)}
  function hqGrid(n,x0,x1,y0,y1,mc){var cols=Math.max(1,Math.min(mc||4,Math.ceil(Math.sqrt(n*1.6)))),rows=Math.ceil(n/cols),out=[];
    for(var i=0;i<n;i++){var r=Math.floor(i/cols),c=i%cols,inRow=Math.min(cols,n-r*cols);out.push([x0+(x1-x0)*(c+.5)/inRow,y0+(y1-y0)*(r+.5)/rows])}return out}
  function drawRoom(room,members,openSheetFn){
    var W=360,nM=members.length,H=room.id==="floor"?1380:room.id==="eng"?280:nM>8?110+Math.ceil(nM/6)*58:230,svg=el("svg",{viewBox:"0 0 "+W+" "+H,"class":"room hqRoom"}),list=[];
    walls(svg,W,H,room.id==="floor"?"Owl Hours HQ · open floor":room.n);
    var spots=[[W-30,H-30],[40,H-40],[W/2,48]],sc=1.3,homes=[];
    if(room.id==="floor"){
      sc=0.95;var zones=ROOMS.slice(1),ZB={exec:[0,38,180,150],invest:[180,38,180,150],csuite:[0,188,180,150],trade:[180,188,180,150],research:[0,338,180,150],web:[180,338,180,150],people:[0,488,180,150],growth:[180,488,180,150],quant:[0,638,180,150],compliance:[180,638,180,150],planning:[0,788,360,150],arcos:[0,938,360,230],eng:[0,1168,360,206]};
      zones.forEach(function(z,k){var B=ZB[z.id],zx=B[0],zy=B[1],zw=B[2],zh=B[3];el("rect",{x:zx+4,y:zy+4,width:zw-8,height:zh-8,rx:10,fill:"#0e1736","fill-opacity":".55",stroke:"#2f3d6e","stroke-dasharray":"3 3"},svg);
        var zt=el("text",{x:zx+12,y:zy+18,fill:"#7fd6ff","font-size":"7.5","font-weight":"700","letter-spacing":"1"},svg);zt.textContent=z.n.toUpperCase();
        var mem=members.filter(function(p){return p.room===z.id}),pos=hqGrid(mem.length,zx+12,zx+zw-12,zy+30,zy+zh-14,(z.id==="eng"||z.id==="arcos"||z.id==="planning")?8:4);
        mem.forEach(function(p,j){hqDesk(svg,pos[j][0],pos[j][1]-6,p.col,p.kind==="ceo");homes.push({p:p,h:[pos[j][0],pos[j][1]+10],zone:[zx+14,zy+24,zx+zw-14,zy+zh-12]})})});
      
    }else if(room.id==="exec"){
      hqProp(svg,180,140,"rug");hqProp(svg,300,70,"trophy");hqProp(svg,40,205,"plant");hqProp(svg,300,200,"couch");hqProp(svg,336,206,"plant");
      [[130,8],[205,8],[280,8]].forEach(function(w){el("rect",{x:w[0],y:w[1],width:64,height:16,rx:3,fill:"#223566",stroke:"#2f3d6e"},svg);[0,1,2,3,4].forEach(function(k){el("rect",{x:w[0]+6+k*13,y:w[1]+16-(4+((k*7+w[0])%9)),width:7,height:4+((k*7+w[0])%9),fill:"#0a1022"},svg)})});
      var ex=[[180,92],[70,150],[290,150],[180,190]];members.forEach(function(p,j){hqDesk(svg,ex[j][0],ex[j][1],p.col,p.kind==="ceo");homes.push({p:p,h:[ex[j][0],ex[j][1]+16]})});
      spots=[[300,186],[300,90],[180,140],[60,120]];
    }else if(room.id==="eng"){
      hqProp(svg,60,62,"sprint");hqProp(svg,320,64,"server");hqProp(svg,338,264,"coffee");hqProp(svg,18,266,"plant");
      var lead=members.filter(function(p){return p.area==="all"})[0],engs=members.filter(function(p){return p.lead}),cods=members.filter(function(p){return p.boss});
      hqDesk(svg,180,74,lead.col,true);homes.push({p:lead,h:[180,90]});
      engs.forEach(function(e,k){var x=36+k*72;hqDesk(svg,x,140,e.col);homes.push({p:e,h:[x,156]});
        el("path",{d:"M180 92 L"+x+" 128",stroke:"#3dffb0","stroke-opacity":".12","stroke-dasharray":"2 3"},svg);
        cods.filter(function(c){return c.boss===e.n}).forEach(function(c,m){var cx=x+(m?17:-17);hqDesk(svg,cx,210,c.col);homes.push({p:c,h:[cx,226]});el("path",{d:"M"+x+" 158 L"+cx+" 198",stroke:"#5b8cff","stroke-opacity":".14","stroke-dasharray":"2 3"},svg)})});
      sc=1.1;spots=[[330,250],[60,92],[300,90],[180,250]];
    }else{
      var P={csuite:["plant","plant","wallscreen"],arcos:["coffee","server","wallscreen"],quant:["server","server","board"],compliance:["plant","plant","board"],planning:["plant","coffee","board"],growth:["couch","plant","board"],invest:["plant","plant","wallscreen"],trade:["coffee","plant","board"],research:["board","server","plant"],web:["server","server","plant"],people:["couch","plant","board"]}[room.id]||[];
      hqProp(svg,336,206,P[0]);hqProp(svg,24,208,P[1]);hqProp(svg,46,64,P[2]);if(room.id==="web")hqProp(svg,300,66,"server");
      if(room.id==="trade"){var tk=el("text",{x:120,y:22,fill:"#7fd6ff","font-size":"8","font-family":"ui-monospace,monospace","class":"wallTick"},svg);var qs=(officeData.quotes&&officeData.quotes.quotes)||{};tk.textContent=["SPY","QQQ","GLD","SLV","NVDA","TSLA"].map(function(s){var q=qs[s];return s+(q&&q.pct!=null?" "+(q.pct>0?"+":"")+q.pct.toFixed(1)+"%":"")}).join(" · ");tk.textContent+=" · "+tk.textContent;
        el("rect",{x:0,y:0,width:122,height:34,rx:14,fill:"#0b1430"},svg);el("rect",{x:60,y:0,width:62,height:34,fill:"#0b1430"},svg);var t2=el("text",{x:12,y:22,fill:"#e0b25b","font-size":"9","font-weight":"800","letter-spacing":"1.5","font-family":"DM Sans,system-ui,sans-serif"},svg);t2.textContent="TRADING FLOOR"}
      var pos=hqGrid(members.length,30,W-30,96,H-46,members.length>8?6:4);members.forEach(function(p,j){hqDesk(svg,pos[j][0],pos[j][1],p.col);homes.push({p:p,h:[pos[j][0],pos[j][1]+16]})});
      spots=[[320,200],[46,96],[40,190],[180,60]];
    }
    var ct=ctNow(),lm=ct.mins,tint=lm<360||lm>=1170?["#050a28",.34]:lm>=1050?["#ff8a3c",.08]:lm<450?["#ffd28a",.06]:null;
    if(tint)el("rect",{x:0,y:0,width:W,height:H,rx:14,fill:tint[0],"fill-opacity":tint[1],"pointer-events":"none"},svg);
    if(tint&&tint[0]==="#050a28")homes.forEach(function(hm){el("ellipse",{cx:hm.h[0],cy:hm.h[1]-24,rx:14,ry:9,fill:"#ffd166","fill-opacity":".10","pointer-events":"none"},svg)});
    homes.forEach(function(hm,i){var p=hm.p,state=stateOf(p),g=personSvg(svg,p,i,state);
      var start=hm.h.slice();
      var o={g:g,p:p,state:state,x:start[0]+(i%3)*5-5,y:start[1],tx:null,ty:null,wait:Math.random()*60,home:hm.h,zone:hm.zone,spots:spots,sc:sc,svg:svg,room:room.id};
      g.setAttribute("transform","translate("+o.x+","+o.y+") scale("+sc+")");
      g.addEventListener("click",function(){openPerson(p,state)});
      list.push(o)});
    return {svg:svg,people:list}}
  function stLabel(s){return {ceo:"In charge.",working:"On shift now.",asleep:"Off shift.",late:"Needs a look: late, or reporting a problem.",idle:"Between jobs: no change request open."}[s]||""}
  function openPerson(p,state){var bx=mkEl("div");bx.appendChild(mkEl("p","lsText",p.n+" · "+p.role));
    if(p.kind==="ceo"){bx.appendChild(mkEl("p","rcL","You. Founder and CEO. Nobody outranks you: every report comes to you and no code ships without your approval."));
      var pc=pendingChanges();bx.appendChild(mkEl("p","rcL",pc.length?pc.length+" change request(s) waiting for you in Engineering.":"Nothing waiting for your approval."));openSheet("CEO",bx);return}
    bx.appendChild(mkEl("p","rcL",p.job+(p.every?" Works "+p.every+".":"")));bx.appendChild(mkEl("p","rcL",stLabel(state)));
    if(p.kind==="bot"){var d=officeData[p.bt.id],as=d&&(d.asOf||d.date);bx.appendChild(mkEl("p","rcL","Last report: "+(as?new Date(as).toLocaleString():"none")+". Did: "+(d?p.bt.did(d):"nothing yet")+"."));if(d&&d.warnings&&d.warnings.length)bx.appendChild(mkEl("p","rcL","Problems: "+d.warnings.slice(0,6).join("; ")))}
    if(p.kind==="dept"){var s=hqSec(p.key);
      if(!s)bx.appendChild(mkEl("p","rcL","No report yet. Starts at the first office run (7:00 am or 4:30 pm CT, or run “Owl office” on GitHub)."));
      else{bx.appendChild(mkEl("p","rcL","Last report: "+agoTxt(s.asOf)+"."));
        if(p.key==="cos"){bx.appendChild(mkEl("p","lsText",s.headline));(s.needs||[]).forEach(function(n){bx.appendChild(mkEl("p","rcL","⚑ "+n))});(s.lines||[]).forEach(function(l){bx.appendChild(mkEl("p","rcL",l))})}
        else{if(s.line)bx.appendChild(mkEl("p","lsText",s.line));
          (s.rows||[]).slice(0,14).forEach(function(r){bx.appendChild(mkEl("p","rcL",r.sym?r.sym+"  $"+(+r.price).toLocaleString(undefined,{maximumFractionDigits:2})+"  "+(r.pct!=null?(r.pct>0?"+":"")+r.pct.toFixed(2)+"%":"")+(r.tag?"  · "+r.tag:""):
            r.trend?r.name+"  $"+(+r.price).toLocaleString(undefined,{maximumFractionDigits:2})+(r.chg20!=null?"  20d "+(r.chg20>0?"+":"")+r.chg20.toFixed(1)+"%":"")+"  · "+r.trend+" its averages":
            r.nav!=null?r.name+"  $"+r.nav.toLocaleString()+"  "+(r.ret!=null?(r.ret>0?"+":"")+r.ret.toFixed(2)+"%":"")+"  from high "+r.dd+"%"+(r.guard?"  · guard ON":""):
            r.workflow?r.person+" ("+r.workflow+"): "+r.ok+"/"+r.runs+" runs OK, "+r.rate+"% · "+r.grade:JSON.stringify(r)))});
          (s.checks||[]).forEach(function(c){bx.appendChild(mkEl("p","rcL",(c.ok?"✓ ":"✗ ")+c.name+": "+c.note))});
          (s.earnings||[]).length&&bx.appendChild(mkEl("p","rcL","Earnings: "+s.earnings.join("; ")));(s.near||[]).forEach(function(n){bx.appendChild(mkEl("p","rcL",n))});
          (s.warn||[]).forEach(function(n){bx.appendChild(mkEl("p","rcL","⚑ "+n))});(s.lines||[]).slice(1).forEach(function(l){bx.appendChild(mkEl("p","rcL",l))})}}}
    if(p.kind==="eng"){var mine=((HQ.changes&&HQ.changes.changes)||[]).filter(function(c){return p.area==="all"||(c.areas||[]).indexOf(p.area)>=0}).slice(0,4);
      mine.forEach(function(c){var r=mkEl("p","rcL",(c.status==="pending"?"⏳ ":c.status==="denied"?"✗ ":"✓ ")+c.id+" · "+c.title);bx.appendChild(r)});if(!mine.length)bx.appendChild(mkEl("p","rcL","No work logged yet."))}
    if(p.kind==="bot"){var a=mkEl("a","btnLink","Open its runs on GitHub");a.href="https://github.com/"+REPO+"/actions";a.target="_blank";a.rel="noopener";bx.appendChild(a)}
    openSheet(p.n+(p.kind==="ceo"?"":"’s desk"),bx)}
  /* change requests: the CEO approval card */
  function openChange(c){var bx=mkEl("div");
    bx.appendChild(mkEl("p","lsText",c.id+" · "+c.title));
    bx.appendChild(mkEl("p","rcL","Status: "+(c.status==="pending"?"⏳ waiting for your approval":c.status==="shipped"?"✓ approved and shipped":c.status==="denied"?"✗ denied":c.status)+(c.date?" · "+c.date:"")));
    bx.appendChild(mkEl("h4",null,"What I’m updating"));(c.what||[]).forEach(function(w){bx.appendChild(mkEl("p","rcL","• "+w))});
    if(c.why){bx.appendChild(mkEl("h4",null,"Why"));bx.appendChild(mkEl("p","rcL",c.why))}
    if(c.files){bx.appendChild(mkEl("h4",null,"Files this touches"));bx.appendChild(mkEl("p","rcL",c.files.join(", ")))}
    if(c.risk){bx.appendChild(mkEl("h4",null,"Risk"));bx.appendChild(mkEl("p","rcL",c.risk))}
    if(c.status==="pending"){var row=mkEl("div","ofBtns");
      [["Approve","APPROVED"],["Deny","DENIED"]].forEach(function(b){var a=mkEl("a","btnLink creatorOnly"+(b[0]==="Deny"?" ghost":""),b[0]+" by email");a.href="mailto:"+CEO_EMAIL+"?subject="+encodeURIComponent("Owl office: "+c.id)+"&body="+encodeURIComponent(b[1]+" "+c.id);row.appendChild(a)});
      bx.appendChild(row);bx.appendChild(mkEl("p","rcL","Or just tell Atlas “approved” or “denied” in our chat. Nothing goes live until you upload it."))}
    openSheet("Change request",bx)}
  /* office chat: Morgan answers from today's data. Free, instant, stays on this phone. */
  var CHAT_KEY="oh_office_chat";
  function chatGet(){try{return JSON.parse(lsGet(CHAT_KEY)||"[]")}catch(e){return []}}
  function chatSet(a){try{localStorage.setItem(CHAT_KEY,JSON.stringify(a.slice(-40)))}catch(e){}}
  function hqPct(v){return v==null?"":(v>0?"+":"")+(+v).toFixed(2)+"%"}
  function cosAnswer(q){
    var w=q.toLowerCase(),o=HQ.office||{},qs=(officeData.quotes&&officeData.quotes.quotes)||{},sym=(q.trim().split(/\s+/)[0]||"").toUpperCase().replace(/[^A-Z.]/g,"");
    if(sym&&qs[sym]&&sym.length<=5&&q.trim().split(/\s+/).length<=2){var v=qs[sym],co=((officeData.co&&officeData.co.universe)||[]).filter(function(u){return u.sym===sym})[0];
      var s=sym+": $"+v.price.toLocaleString(undefined,{maximumFractionDigits:2})+", "+hqPct(v.pct)+" today.";if(co){if(co.pe)s+=" P/E "+co.pe+".";if(co.hi52)s+=" 52-week range $"+co.lo52+" to $"+co.hi52+".";if(co.news&&co.news[0])s+=" Latest: "+(co.news[0].headline||"")}return s}
    function has(){for(var i=0;i<arguments.length;i++)if(w.indexOf(arguments[i])>=0)return true;return false}
    if(has("approve","deny","denied")){var pc=pendingChanges();return pc.length?"Open the Engineering room and tap the request to approve or deny it by email, or tell Atlas in our build chat. Waiting: "+pc.map(function(c){return c.id}).join(", ")+".":"Nothing is waiting for your approval."}
    if(has("late","broken","problem","issue","wrong")){var bad=HQ.people.filter(function(p){return p.room==="floor"&&p.state==="late"}).map(function(p){return p.p.n+" ("+p.p.role+")"});return bad.length?"Needs a look: "+bad.join(", ")+". Tap any of them in the office for details.":"Nobody is late. Everyone’s on schedule."}
    if(has("watch","mover")){var d=o.watch;if(!d){var L=wlGet();return "Your watchlist: "+L.map(function(s){var v=qs[s];return s+(v?" "+hqPct(v.pct):"")}).join(", ")+"."}return d.line+"\n"+d.rows.slice(0,10).map(function(r){return "• "+r.sym+" "+hqPct(r.pct)+(r.tag?" ("+r.tag+")":"")}).join("\n")+(d.earnings&&d.earnings.length?"\nEarnings: "+d.earnings.join("; "):"")}
    if(has("metal","gold","silver","platinum","palladium")){var d=o.metals;if(d)return d.line+"\n"+d.rows.map(function(r){return "• "+r.name+" $"+(+r.price).toLocaleString(undefined,{maximumFractionDigits:2})+", "+r.trend+" its averages"}).join("\n");var m=officeData.daily&&officeData.daily.metals2;return m&&m.gold?"Gold $"+(+m.gold.price).toLocaleString()+".":"No metals report yet."}
    if(has("clock","needle","phase","sector","cycle")){var c=o.clock;if(c)return c.hour+" ("+c.phase.toLowerCase()+"), needle "+c.angle+"°, "+c.word+" signals. Strongest: "+c.strong.join(", ")+". Weakest: "+c.weak.join(", ")+"."+(c.movedTxt?" Moved "+c.movedTxt+" since the last report.":"");var p=officeData.paper&&officeData.paper.clock;return p?"Needle at "+Math.round(p.angle)+"°, "+p.phase+".":"No clock read yet."}
    if(has("risk","paper","portfolio","drawdown")){var d=o.risk;if(d)return d.line+(d.warn.length?"\n"+d.warn.join("\n"):"\nNo drawdown alarms.");return "No risk report yet."}
    if(has("site","website","web","qa","data")){return ((o.site&&o.site.line)||"No website check yet.")+"\n"+((o.qa&&o.qa.line)||"")}
    if(has("eng","code","change","build","atlas","update")){var pc=pendingChanges(),ch=(HQ.changes&&HQ.changes.changes)||[];return pc.length?"Waiting for you: "+pc.map(function(c){return c.id+" "+c.title}).join("; ")+". Tap it in the Engineering room for the full what, why and files.":"Nothing waiting. Last shipped: "+(ch[0]?ch[0].id+" "+ch[0].title:"none")+"."}
    if(has("hr","review","grade")){return (o.hr&&o.hr.line)||"HR reviews run Saturdays after the backtest."}
    if(has("idea","innov","next test","backtest","lab")){return o.innovation?o.innovation.lines.join("\n"):"Nova reports on Saturdays."}
    if(has("status","report","robot","how","brief","morning","today","everything")){var c=o.cos;if(c)return c.headline+"\n"+c.lines.join("\n");var n=HQ.people.filter(function(p){return p.room==="floor"}),lt=n.filter(function(p){return p.state==="late"}).length;return "First full report comes at the next office run. Right now: "+(n.length-lt)+" of "+n.length+" on schedule."}
    if(has("hi","hey","hello","morning","yo")) return "Hey boss. Ask me: status, watchlist, metals, clock, risk, website, engineering, HR, ideas, or a ticker like NVDA.";
    return "I run on free rules for now, so I know these words: status, watchlist, metals, clock, risk, website, engineering, HR, ideas, late, or a ticker (NVDA). Smart free-form answers switch on when you add an AI key later."}
  function paintChat(host){host.textContent="";
    host.appendChild(mkEl("h3",null,"Office chat"));host.appendChild(mkEl("p","sub","Morgan, your Chief of Staff, answers from today’s data. Free and instant. History stays on this phone."));
    var th=mkEl("div","ofThread"),hist=chatGet();if(!hist.length)hist=[{who:"m",t:"Hey boss. What do you need? Try status, watchlist, metals or a ticker."}];
    function bubble(m){var b=mkEl("div","ofMsg "+(m.who==="me"?"me":"m"));b.appendChild(mkEl("b",null,m.who==="me"?"You":"Morgan"));m.t.split("\n").forEach(function(l){b.appendChild(mkEl("span",null,l))});th.appendChild(b)}
    hist.forEach(bubble);host.appendChild(th);
    function ask(q){q=(q||"").trim();if(!q)return;var h=chatGet();h.push({who:"me",t:q});bubble(h[h.length-1]);chatSet(h);th.scrollTop=th.scrollHeight;
      var ty=mkEl("div","ofMsg m typing","…");th.appendChild(ty);th.scrollTop=th.scrollHeight;
      setTimeout(function(){ty.remove();var a={who:"m",t:cosAnswer(q)},h2=chatGet();h2.push(a);chatSet(h2);bubble(a);th.scrollTop=th.scrollHeight;buzz(6)},500+Math.random()*400)}
    var chips=mkEl("div","ofChips");["Status","Watchlist","Metals","Clock","Risk","Who’s late","Engineering"].forEach(function(c){var b=mkEl("button","chip",c);b.type="button";b.addEventListener("click",function(){ask(c)});chips.appendChild(b)});host.appendChild(chips);
    var f=mkEl("form","ofForm"),inp=mkEl("input");inp.placeholder="Message Morgan…";inp.setAttribute("aria-label","Message the office");var sb=mkEl("button","btnLink","Send");sb.type="submit";f.appendChild(inp);f.appendChild(sb);
    f.addEventListener("submit",function(e){e.preventDefault();ask(inp.value);inp.value=""});host.appendChild(f);
    var foot=mkEl("div","ofFoot"),em=mkEl("a","creatorOnly","Email the office");em.href="mailto:"+CEO_EMAIL+"?subject="+encodeURIComponent("Owl office")+"&body=status";foot.appendChild(em);
    var clr=mkEl("button","linkBtn","Clear chat");clr.type="button";clr.addEventListener("click",function(){chatSet([]);paintChat(host)});foot.appendChild(clr);host.appendChild(foot);
    setTimeout(function(){th.scrollTop=th.scrollHeight},30)}
  function paintChanges(host){host.textContent="";host.appendChild(mkEl("h3",null,"Engineering requests"));
    host.appendChild(mkEl("p","sub","Atlas logs every change here: what, why and which files. Pending ones wait for you, the CEO."));
    var ch=(HQ.changes&&HQ.changes.changes)||[];if(!ch.length){host.appendChild(mkEl("p","rcL","No changes logged yet."));return}
    ch.slice(0,8).forEach(function(c){var r=mkEl("button","ofReq "+c.status);r.type="button";r.appendChild(mkEl("i",null,c.status==="pending"?"⏳":c.status==="denied"?"✗":c.status==="parked"?"⏸":"✓"));var tx=mkEl("div");tx.appendChild(mkEl("b",null,c.id+" · "+c.title));tx.appendChild(mkEl("small",null,(c.status==="pending"?"Waiting for your approval":c.status==="shipped"?"Approved & shipped":c.status==="parked"?"Parked by the CEO":c.status)+(c.date?" · "+c.date:"")));r.appendChild(tx);r.addEventListener("click",function(){openChange(c)});host.appendChild(r)})}
  function hqLine(p){var q=(officeData.quotes&&officeData.quotes.quotes)||{},o=HQ.office||{},L=O.lat()||{};function pc(s){var v=q[s];return v&&v.pct!=null?s+" "+(v.pct>0?"+":"")+v.pct.toFixed(1)+"%":s}
    var n=p.n,opts={Quinn:[pc("SPY"),pc("QQQ")],Coco:["BTC check ✓","Crypto updated"],Penny:["Paper P&L logged","13 portfolios ✓"],Jules:[pc("NVDA"),pc("TSLA"),pc("SPCX")],Sterling:[pc("GLD"),pc("SLV")],Ray:["Risk: no alarms","Guard check ✓"],
      Grant:["Vetting trades…","Stick to the plan"],Nia:["P&L reconciled","Costs: $0/mo"],Rhea:["Brief at 7:45","Clock: "+((o.clock&&o.clock.hour)||"…")],Marcus:[pc("AAPL"),pc("MSFT"),"Earnings check"],Lena:["10Y "+(L.macro&&L.macro.y10?L.macro.y10.level+"%":"…"),"Fed watch"],Dev:["IV scan…","Chains loaded"],Kira:[pc("GLD"),"BTC watch"],
      Bea:["2% rule ✓","Limits OK"],Sofia:["Exposure OK","Cash check"],Malik:["SPY −10% test","Stress OK"],Morgan:["Report ready, boss","All on schedule"],Wren:["Drafting the read"],Dana:["Scoring sectors"],Cal:["Fed date logged"],Sage:["Backtest queued"],Nova:["Next test: Night rebound"],
      Rex:["News filtered"],Webb:["Site is up ✓"],Ada:["Data clean ✓"],Harper:["Reviews Saturday"],Atlas:["Plan → CEO approval","Ship it clean"]}[n];
    if(!opts&&p.kind==="desk"){var r=p.role;opts=/CFA/.test(r)?["Valuation check ✓","Sector call reviewed"]:/CFP/.test(r)?["Planning angle","Retirement view"]:/CTA/.test(r)?["ES/NQ trend","Futures read"]:/Board/.test(r)?["Long-term view","Pressure-testing"]:/Compliance|Counsel/.test(r)?["Compliance ✓","HOOD restricted"]:/Quant/.test(r)?["Backtest running","Signal found?"]:p.room==="arcos"?(n==="Sal"?["Show me the edge","Two objections…"]:n==="Adam"?["ARCOS on plan","Chain of command ✓"]:["SPY 0DTE scan","VWAP check","Flow lean?"]):["On it","Reviewing…"]}
    if(!opts)opts=p.kind==="ceo"?["Let's work 🦉","Nobody outranks me"]:p.kind==="eng"?["Tests passing ✓","Pushing a fix","Code review…"]:["On it"];return opts[Math.floor(Math.random()*opts.length)]}
  function hqSay(o){var t=hqLine(o.p),w=Math.min(110,t.length*4.1+12),g=el("g",{"class":"bub","pointer-events":"none",transform:"translate("+o.x.toFixed(1)+","+(o.y-34*o.sc/1.1).toFixed(1)+")"},o.svg);
    el("rect",{x:-w/2,y:-13,width:w,height:13,rx:6,fill:"#e8ecf8"},g);el("path",{d:"M-3 0 L0 4 L3 0Z",fill:"#e8ecf8"},g);var tx=el("text",{x:0,y:-4,"text-anchor":"middle",fill:"#151a2e","font-size":"7","font-weight":"700","font-family":"DM Sans,system-ui,sans-serif"},g);tx.textContent=t;
    setTimeout(function(){g.remove()},3200)}
  loadOffice=async function(){var jobs=BOTS.map(function(b){return getJSON(b.f).then(function(d){officeData[b.id]=d}).catch(function(){officeData[b.id]=null})});
    jobs.push(getJSON("office.json").then(function(d){HQ.office=d}).catch(function(){HQ.office=null}));jobs.push(getJSON("changes.json").then(function(d){HQ.changes=d}).catch(function(){HQ.changes=null}));
    await Promise.all(jobs);paintOffice()};
  paintOffice=function(){
    var b=$("officeSec");if(!b)return;var keep=HQ.room;b.textContent="";
    b.appendChild(mkEl("h3",null,"Owl Hours HQ"));
    var S=hqStaff();
    b.appendChild(mkEl("p","sub",S.length+" people, "+(ROOMS.length-1)+" rooms. Each one stands for a real robot job. Diamond: green on shift, amber needs a look, blue between jobs, grey off shift. You wear the crown. Tap anyone."));
    var tabs=mkEl("div","ofTabs"),sc=mkEl("div","offRooms"),dots=mkEl("div","ofDots"),cap=mkEl("p","ofCap"),ros=mkEl("div","roster");
    HQ.people=[];
    ROOMS.forEach(function(r,i){var t=mkEl("button","chip",r.n);t.type="button";t.addEventListener("click",function(){sc.scrollTo({left:i*sc.clientWidth,behavior:reduce?"auto":"smooth"})});tabs.appendChild(t);
      var mem=r.id==="floor"?S:S.filter(function(p){return p.room===r.id});var wrap=mkEl("div","offRoom"),dr=drawRoom(r,mem);wrap.appendChild(dr.svg);sc.appendChild(wrap);
      dr.people.forEach(function(p){p.ri=i;HQ.people.push(p)});dots.appendChild(mkEl("i"))});
    b.appendChild(tabs);b.appendChild(sc);b.appendChild(dots);b.appendChild(cap);b.appendChild(ros);
    function setRoom(i){HQ.room=i;Array.prototype.forEach.call(tabs.children,function(t,k){t.classList.toggle("on",k===i)});Array.prototype.forEach.call(dots.children,function(d,k){d.classList.toggle("on",k===i)});
      cap.textContent=ROOMS[i].cap;ros.textContent="";var rw=sc.children[i];sc.style.height=rw&&rw.offsetHeight?rw.offsetHeight+"px":"";
      HQ.people.filter(function(p){return p.ri===i}).forEach(function(p){var r=mkEl("div","rRow");r.appendChild(mkEl("i","lamp "+(p.state==="ceo"?"working":p.state==="idle"?"idle":p.state)));
        var tx=mkEl("div"),d=p.p.kind==="bot"?officeData[p.p.bt.id]:null,s=p.p.kind==="dept"?hqSec(p.p.key):null;tx.appendChild(mkEl("b",null,(p.p.kind==="ceo"?"You":p.p.n)+" · "+p.p.role));
        tx.appendChild(mkEl("small",null,p.p.kind==="bot"?(d?p.p.bt.did(d):"No report yet")+" · "+agoTxt(d&&(d.asOf||d.date)):s?(s.line||s.headline||"Reported")+" · "+agoTxt(s.asOf):p.p.kind==="dept"?"Starts at the first office run":stLabel(p.state)));
        r.appendChild(tx);r.addEventListener("click",function(){openPerson(p.p,p.state)});ros.appendChild(r)})}
    var st=null;sc.addEventListener("scroll",function(){clearTimeout(st);st=setTimeout(function(){var i=Math.round(sc.scrollLeft/Math.max(1,sc.clientWidth));if(i!==HQ.room)setRoom(i)},80)},{passive:true});
    setRoom(keep||0);requestAnimationFrame(function(){if(keep)sc.scrollLeft=keep*sc.clientWidth;setRoom(HQ.room)});window.addEventListener("resize",function(){setRoom(HQ.room)});
    var ch=mkEl("section","ofChat");ch.id="ofChat";b.appendChild(ch);paintChat(ch);
    var rq=mkEl("section","ofChanges");b.appendChild(rq);paintChanges(rq);
    if(HQ.timer)clearInterval(HQ.timer);if(reduce)return;
    var tick=0;
    HQ.timer=setInterval(function(){
      if(!sc.isConnected){clearInterval(HQ.timer);return}
      if(!sc.getBoundingClientRect().height)return;
      if(++tick%110===0){var act=HQ.people.filter(function(p){return p.ri===HQ.room&&(p.state==="working"||p.state==="ceo"||p.state==="idle")});if(act.length){var who=act[Math.floor(Math.random()*act.length)];hqSay(who)}}
      HQ.people.forEach(function(p){if(p.ri!==HQ.room)return;
        if(p.wait>0){p.wait--;p.g.classList.remove("walk");return}
        if(p.tx==null){var spot;
          if(p.zone){var z=p.zone;spot=p.state==="working"||p.state==="ceo"?(Math.random()<.7?p.home:[z[0]+Math.random()*(z[2]-z[0]),z[1]+Math.random()*(z[3]-z[1])]):[z[0]+Math.random()*(z[2]-z[0]),z[1]+Math.random()*(z[3]-z[1])]}
          else if(p.state==="working"||p.state==="ceo")spot=Math.random()<.75?p.home:p.spots[Math.floor(Math.random()*p.spots.length)];
          else if(p.state==="late")spot=[p.home[0]+(Math.random()*40-20),p.home[1]+Math.random()*10];
          else if(p.state==="idle")spot=Math.random()<.5?p.home:p.spots[Math.floor(Math.random()*p.spots.length)];
          else spot=Math.random()<.85?[p.home[0]+(Math.random()*16-8),p.home[1]+Math.random()*5]:p.spots[Math.floor(Math.random()*p.spots.length)];
          p.tx=spot[0]+(Math.random()*12-6);p.ty=spot[1]+(Math.random()*6-3)}
        var dx=p.tx-p.x,dy=p.ty-p.y,dist=Math.hypot(dx,dy),spd=(p.state==="late"?1.4:p.state==="asleep"?.6:1.05)*(p.sc<1?.8:1);
        if(dist<spd){p.x=p.tx;p.y=p.ty;p.tx=null;p.g.classList.remove("walk");var atDesk=Math.hypot(p.x-p.home[0],p.y-p.home[1])<10;
          p.g.classList.toggle("typing",(p.state==="working"||p.state==="ceo")&&atDesk);p.wait=(p.state==="working"||p.state==="ceo")&&atDesk?80+Math.random()*120:p.state==="asleep"?120+Math.random()*200:30+Math.random()*70}
        else{p.x+=dx/dist*spd;p.y+=dy/dist*spd;p.g.classList.add("walk");p.g.classList.remove("typing");p.g.querySelector(".ppi").setAttribute("transform",dx<0?"scale(-1,1)":"")}
        p.g.setAttribute("transform","translate("+p.x.toFixed(1)+","+p.y.toFixed(1)+") scale("+p.sc+")")})},50)};
  O.load=loadOffice;O.paint=paintOffice;window.OHO_LOADED=true;
})();
