/* Prime Suite live wiring. Real data only: any feed that fails or is missing shows "—".
   Sources (all already produced by the Owl Hours robots or the GitHub repo):
   ../quotes.json (prices, every ~15 min) · ../crypto.json (BTC) · ../latest.json (gold spot, VIX)
   ../hq/inbox.json (CEO tasks from Discord) · ../arcos/account.json (ARCOS account, written by Adam's runs)
   ../arcos/registry.json (engine version) · GitHub commit history (department reports = signals) */
(function () {
  "use strict";
  var REPO = "Apmakinmoney/OWL_Hours";
  var NOW = Date.now();
  function $(id) { return document.getElementById(id); }
  function get(path) {
    return fetch(path + (path.indexOf("?") < 0 ? "?t=" : "&t=") + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); });
  }
  function ago(ms) {
    var m = Math.round(ms / 60000);
    return m < 60 ? m + "m ago" : m < 1440 ? Math.round(m / 60) + "h ago" : Math.round(m / 1440) + "d ago";
  }
  // 4.7: Inner Circle sees ARCOS calls and results in percent only, never dollar amounts or account details
  var INNER = (function () { try { var m = localStorage.getItem("oh_mode"); return !((m==="owner"||m==="eng")&&localStorage.getItem("oh_tier")==="creator"&&sessionStorage.getItem("oh_unl")==="1"); } catch (e) { return false; } })();
  function money(v) { return INNER ? "$ \u2022\u2022\u2022" : "$" + Number(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function set(id, txt) { var e = $(id); if (e) e.textContent = txt; }

  /* --- who reported: commit message -> agent --- */
  var MAP = [
    [/^HQ: engineering|^4\.\d|Tess/i, "ATLAS"], [/^HQ: pre-market/i, "RHEA"], [/^HQ: ARCOS|^ARCOS 2/i, "ADAM"],
    [/^HQ: Morgan|Owl office report/i, "MORGAN"], [/^ARCOS engine|^HQ: quant/i, "IRIS"], [/^HQ: compliance/i, "DIANE"],
    [/^HQ: data/i, "DARIUS"], [/^HQ: Sunday|^HQ: exec/i, "GRANT"], [/^HQ: ops/i, "CALVIN"], [/^HQ: product/i, "MAYA"],
    [/^HQ: research/i, "ELIAS"], [/quotes|daily data|latest/i, "QUINN"], [/companies/i, "REX"], [/calendar/i, "CAL"], [/paper/i, "PENNY"]
  ];
  var NOISE = /^Update crypto|^HQ - Discord sync|^Add files via upload|^Merge /i;
  function who(msg) { for (var i = 0; i < MAP.length; i++) if (MAP[i][0].test(msg)) return MAP[i][1]; return "PRIME"; }

  var commitsP = null;
  function commits() {
    /* GitHub allows 60 lookups/hour per phone, so share one lookup across all Prime pages for 4 minutes */
    if (!commitsP) commitsP = (function () {
      try { var c = JSON.parse(sessionStorage.getItem("prime_commits") || "null"); if (c && Date.now() - c.t < 240000) return Promise.resolve(c.d); } catch (e) {}
      return fetch("https://api.github.com/repos/" + REPO + "/commits?per_page=100", { cache: "no-store" })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (d) { try { sessionStorage.setItem("prime_commits", JSON.stringify({ t: Date.now(), d: d })); } catch (e) {} return d; });
    })()
      .then(function (list) {
        return list.map(function (c) { return { msg: (c.commit.message || "").split("\n")[0], at: Date.parse(c.commit.author.date) }; })
          .filter(function (c) { return !NOISE.test(c.msg); })
          .map(function (c) { c.who = who(c.msg); return c; });
      });
    return commitsP;
  }

  /* --- pulse rings --- */
  function ring(el, pct) {
    var svg = el.querySelector("svg"), t = svg.querySelector("text"), ns = "http://www.w3.org/2000/svg";
    var old = svg.querySelector(".arc"); if (old) old.remove();
    if (pct == null || isNaN(pct)) { t.textContent = "—"; t.setAttribute("fill", "#5f7396"); return; }
    var up = pct >= 0, col = up ? "#3ee6a0" : "#ff5d6c", frac = Math.min(1, Math.abs(pct) / 3), C = 2 * Math.PI * 22;
    var a = document.createElementNS(ns, "circle");
    a.setAttribute("class", "arc"); a.setAttribute("cx", 26); a.setAttribute("cy", 26); a.setAttribute("r", 22);
    a.setAttribute("fill", "none"); a.setAttribute("stroke", col); a.setAttribute("stroke-width", 3);
    a.setAttribute("stroke-dasharray", (C * frac).toFixed(1) + " " + C.toFixed(1)); a.setAttribute("transform", "rotate(-90 26 26)");
    svg.insertBefore(a, t);
    t.textContent = (up ? "+" : "") + pct.toFixed(2); t.setAttribute("fill", col);
  }
  function pulse() {
    var rings = document.querySelectorAll("#rings .ring"); if (!rings.length) return;
    Promise.all([get("../quotes.json").catch(function () { return null; }), get("../crypto.json").catch(function () { return null; }),
      get("../latest.json").catch(function () { return null; })]).then(function (r) {
      var q = r[0] && r[0].quotes || {}, cr = r[1] && r[1].coins || {}, lt = r[2] || {}, live = 0;
      [].forEach.call(rings, function (el) {
        var sym = el.querySelector("small").textContent.trim(), v = null;
        if (q[sym] && !q[sym].stale) v = q[sym].pct;
        else if (sym === "BTC" && cr.btc) v = cr.btc.chg24;
        else if (sym === "GOLD" && lt.metals2 && lt.metals2.gold && lt.metals2.gold.chg1 != null) v = lt.metals2.gold.chg1;
        else if (sym === "VIX" && lt.macro && lt.macro.vix && lt.macro.vix.chg1 != null) v = lt.macro.vix.chg1;
        if (v != null) live++;
        ring(el, v);
      });
      var h = document.querySelector("#rings").parentNode.querySelector("h2 i");
      if (h) h.textContent = live ? (r[0] && r[0].asOf ? "AS OF " + ago(NOW - Date.parse(r[0].asOf)).toUpperCase() : "LIVE") : "FEED DOWN";
      feeds(live ? 1 : 0, "pulse");
    });
  }

  /* --- desk queue / directives: open CEO tasks from Discord --- */
  function tasks(boxId, max) {
    var box = $(boxId); if (!box) return;
    get("../hq/inbox.json").then(function (d) {
      var open = (d.items || []).filter(function (i) { return i.status === "new" && i.type !== "decision"; });
      box.textContent = ""; box.classList.remove("na");
      if (!open.length) { box.textContent = "All clear: no open tasks."; box.classList.add("na"); }
      open.slice(0, max).forEach(function (i) {
        var row = document.createElement("div");
        row.textContent = (i.assignee ? i.assignee + ": " : "") + (i.text || "").replace(/^assign\s+\w+:\s*/i, "").slice(0, 90);
        box.appendChild(row);
      });
      set("sTasks", String(open.length));
      var h = box.parentNode.querySelector("h2 i"); if (h) h.textContent = open.length + " OPEN";
      feeds(1, "tasks");
    }).catch(function () { box.textContent = "—"; set("sTasks", "—"); });
  }

  /* --- signal log + agent load + node glow --- */
  function signals(opts) {
    commits().then(function (list) {
      if (opts.only) list = list.filter(function (c) { return opts.only.test(c.who); });
      var log = $(opts.log);
      if (log) {
        log.textContent = ""; log.classList.remove("na");
        list.slice(0, opts.max || 14).forEach(function (c) {
          var row = document.createElement("div"), tm = document.createElement("span"), tag = document.createElement("span"), m = document.createElement("span");
          tm.textContent = new Date(c.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
          tm.style.color = "#5f7396"; tag.className = "tag"; tag.textContent = c.who; m.textContent = c.msg.replace(/^HQ:\s*/, "");
          row.appendChild(tm); row.appendChild(tag); row.appendChild(m); log.appendChild(row);
        });
        if (!list.length) { log.textContent = opts.empty || "No reports yet."; log.classList.add("na"); }
        var h = log.parentNode.querySelector("h2 i"); if (h) h.textContent = "STREAMING";
      }
      var day = list.filter(function (c) { return NOW - c.at < 864e5; });
      set("sSig", String(day.length)); set("kSig", String(day.length));
      /* agent load: reports in the last 7 days */
      var week = {}, last = {};
      list.forEach(function (c) { if (NOW - c.at < 7 * 864e5) week[c.who] = (week[c.who] || 0) + 1; if (!last[c.who]) last[c.who] = c.at; });
      var max = Math.max.apply(null, [1].concat(Object.keys(week).map(function (k) { return week[k]; })));
      document.querySelectorAll("#load .bar").forEach(function (b) {
        var n = b.querySelector("span").textContent.trim(), i = b.querySelector("i"), v = week[n] || 0;
        i.style.background = "linear-gradient(90deg,#5fd4ff " + (v / max * 100) + "%,#1d2a44 0)"; i.title = v + " reports this week";
      });
      var lh = $("load") && $("load").parentNode.querySelector("h2 i"); if (lh) lh.textContent = "7 DAYS";
      document.querySelectorAll(".node").forEach(function (nd) {
        var n = (nd.querySelector("b") || {}).textContent; if (last[n] && NOW - last[n] < 864e5) nd.classList.add("hot");
        if (last[n]) nd.title = "Last report " + ago(NOW - last[n]);
      });
      feeds(1, "signals");
    }).catch(function () {
      var log = $(opts.log); if (log) log.textContent = "— (feed busy, retrying in 5 min)";
      set("sSig", "—"); set("kSig", "—");
    });
  }

  /* --- ARCOS numbers --- */
  function arcos() {
    get("../arcos/registry.json").then(function (r) {
      var paper = (r.candidates || []).filter(function (c) { return c.status === "paper"; })[0];
      set("kEng", r.live + (paper ? " → " + paper.id : "")); set("kLive", r.live);
    }).catch(function () { set("kEng", "—"); });
    get("../arcos/account.json").then(function (a) {
      set("kEq", a.value != null ? money(a.value) : "—"); set("kOpen", a.open != null ? String(a.open) : "—");
      set("kPnl", a.dayPnl != null ? (a.dayPnl >= 0 ? "+" : "−") + money(Math.abs(a.dayPnl)) : "—");
      set("kVeto", a.vetoes != null ? String(a.vetoes) : "—");
      set("kEqAsOf", a.asOf ? "as of " + ago(NOW - Date.parse(a.asOf)) : "");
      var pos = $("positions");
      if (pos) {
        pos.textContent = ""; pos.classList.remove("na");
        (a.positions || []).forEach(function (p) { var d = document.createElement("div"); d.textContent = p; pos.appendChild(d); });
        if (!(a.positions || []).length) { pos.textContent = "Flat: no open positions."; pos.classList.add("na"); }
      }
      feeds(1, "arcos");
      if ((a.value || 0) < 50) paperView();   // ••7123 unfunded: ARCOS is paper trading, show the $500 paper account
    }).catch(function () { paperView(); });
    function paperView() {
      get("../arcos/virtual.json").then(function (v) {
        var pnl = (v.value || 0) - (v.start || 0), st = v.stats || {}, pp = v.start ? 100 * pnl / v.start : 0;
        set("kEq", "PAPER " + money(v.value)); set("kOpen", String((v.open || []).length));
        set("kPnl", INNER ? (pp >= 0 ? "+" : "−") + Math.abs(pp).toFixed(1) + "% total" : (pnl >= 0 ? "+" : "−") + money(Math.abs(pnl)) + " total");
        set("kEqAsOf", "paper since " + (v.started || "") + " · " + (st.trades || 0) + " trades" + (st.trades ? " · " + (st.wins || 0) + "W/" + (st.losses || 0) + "L" : "") + (v.asOf ? " · " + ago(NOW - Date.parse(v.asOf)) : ""));
        var pos = $("positions");
        if (pos) {
          pos.textContent = ""; pos.classList.remove("na");
          (v.open || []).forEach(function (p) { var d = document.createElement("div"); d.textContent = "PAPER " + p.security + " x" + (p.qty_open || p.qty) + " @ " + p.entry + (p.peak ? " · peak " + p.peak : ""); pos.appendChild(d); });
          if (!(v.open || []).length) { pos.textContent = "Paper account flat: no open positions."; pos.classList.add("na"); }
        }
      }).catch(function () {});
    }
  }

  var FEEDS = {};
  function feeds(ok, k) { if (ok) FEEDS[k] = 1; set("sFeeds", String(Object.keys(FEEDS).length + 2)); /* +2: session clock + calendar */ }

  window.PrimeLive = { reset: function () { commitsP = null; NOW = Date.now(); }, pulse: pulse, tasks: tasks, signals: signals, arcos: arcos, commits: commits };
})();
