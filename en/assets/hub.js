/* Field Note — English hub engine (shared by the China and Kagoshima hubs).
   Data comes from window.HUB, rendered by scripts/build_en_hubs.py. */
(function () {
  "use strict";
  var H = window.HUB || {};
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var LS = {
    get: function (k, d) { try { var v = localStorage.getItem("fn." + H.key + "." + k); return v === null ? d : v; } catch (e) { return d; } },
    set: function (k, v) { try { localStorage.setItem("fn." + H.key + "." + k, v); } catch (e) {} }
  };
  var nf = function (n) { return Math.round(n).toLocaleString("en-US"); };
  var esc = function (t) { return String(t == null ? "" : t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); };

  var params = new URLSearchParams(location.search);
  var cities = H.cities || [{ key: "main", name: H.cityName || "" }];
  var cityKey = params.get("r") && cities.some(function (c) { return c.key === params.get("r"); }) ? params.get("r") : (LS.get("city", cities[0].key));
  if (!cities.some(function (c) { return c.key === cityKey; })) cityKey = cities[0].key;
  var PLACES = H.places.filter(function (p) { return !p.city || p.city === cityKey; });
  var byId = {};
  H.places.forEach(function (p) { byId[p.id] = p; });

  /* ---------------- tabs ---------------- */
  var tabs = $$(".tab"), panels = $$(".panel");
  function goTab(n, push) {
    n = Math.max(1, Math.min(tabs.length, n | 0));
    tabs.forEach(function (t, i) { t.setAttribute("aria-selected", i === n - 1 ? "true" : "false"); });
    panels.forEach(function (p, i) { p.classList.toggle("on", i === n - 1); });
    LS.set("tab", String(n));
    if (push !== false) {
      var u = new URL(location.href);
      u.searchParams.set("t", String(n));
      u.searchParams.set("r", cityKey);
      history.replaceState(null, "", u.toString());
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  tabs.forEach(function (t, i) { t.addEventListener("click", function () { goTab(i + 1); }); });

  /* ---------------- city ---------------- */
  function paintCity() {
    document.body.setAttribute("data-city", cityKey);
    $$("#rgSwitch button").forEach(function (b) {
      b.classList.toggle("on", b.getAttribute("data-city") === cityKey);
      b.setAttribute("aria-pressed", b.getAttribute("data-city") === cityKey ? "true" : "false");
    });
    var c = cities.filter(function (x) { return x.key === cityKey; })[0] || cities[0];
    $$("[data-city-count]").forEach(function (el) {
      var n = H.places.filter(function (p) { return !p.city || p.city === cityKey; }).length;
      el.textContent = String(n);
    });
    $$("[data-city-name]").forEach(function (el) { el.textContent = c.name; });
    var note = $("[data-city-note]");
    if (note && c.blurb) note.textContent = c.blurb;
    var active = $("#rgSwitch button.on") || $("#rgSwitch button[aria-pressed='true']");
    if (active && active.scrollIntoView) {
      try { active.scrollIntoView({ block: "nearest", inline: "center" }); } catch (e) {}
    }
  }
  $$("#rgSwitch button").forEach(function (b) {
    b.addEventListener("click", function () {
      cityKey = b.getAttribute("data-city");
      LS.set("city", cityKey);
      PLACES = H.places.filter(function (p) { return !p.city || p.city === cityKey; });
      paintCity(); renderSpots(); renderMap(); renderPlanner();
      var u = new URL(location.href); u.searchParams.set("r", cityKey); history.replaceState(null, "", u.toString());
    });
  });

  /* ---------------- money ---------------- */
  var CUR = H.currency || { code: "CNY", symbol: "¥", rate: 198, per: 1 };
  var rate = parseFloat(LS.get("rate", String(CUR.rate))) || CUR.rate;
  var rateEl = $("#rate"), amtEl = $("#amount"), outEl = $("#amountOut");
  function paintRate() {
    if (rateEl) rateEl.value = rate;
    var amt = amtEl ? (parseFloat(amtEl.value.replace(/[^0-9.]/g, "")) || 0) : 0;
    if (outEl) outEl.value = amt ? nf(amt * rate) : "";
    var lab = $("#rateUnit"); if (lab) lab.textContent = "KRW per 1 " + CUR.code;
    var rs = $("#rateShow"); if (rs) rs.textContent = (Math.round(rate * 100) / 100).toLocaleString("en-US");
    var hint = $("#rateHint");
    if (hint) hint.innerHTML = "1 " + CUR.code + " = <b>" + (Math.round(rate * 100) / 100) + " KRW</b> · edit the rate to match today's card or cash rate.";
  }
  if (rateEl) rateEl.addEventListener("input", function () { rate = Math.max(0.01, parseFloat(rateEl.value) || CUR.rate); LS.set("rate", String(rate)); paintRate(); renderMoney(); });
  if (amtEl) amtEl.addEventListener("input", paintRate);
  var amtKrw = $("#krwIn"), amtCny = $("#cnyOut");
  function paintKrw() {
    if (!amtKrw || !amtCny) return;
    var v = parseFloat(amtKrw.value.replace(/[^0-9.]/g, "")) || 0;
    amtCny.value = v ? (v / rate).toFixed(2) : "";
  }
  if (amtKrw) amtKrw.addEventListener("input", paintKrw);

  function alipayFee(amount) { return amount > 200 ? (amount - 200) * 0.03 : 0; }
  var feeEl = $("#feeAmount"), feeOut = $("#feeOut");
  function paintFee() {
    if (!feeEl || !feeOut) return;
    var a = parseFloat(feeEl.value.replace(/[^0-9.]/g, "")) || 0;
    var f = alipayFee(a);
    feeOut.innerHTML =
      '<div class="row"><span class="n">Payment amount</span><span class="v">' + CUR.symbol + nf(a) + '</span></div>' +
      '<div class="row"><span class="n">Alipay fee (3% of the amount above ' + CUR.symbol + '200)</span><span class="v">' + CUR.symbol + f.toFixed(2) + '</span></div>' +
      '<div class="row"><span class="n">Charged in total</span><span class="v">' + CUR.symbol + (a + f).toFixed(2) + ' · ' + nf((a + f) * rate) + ' KRW</span></div>' +
      (a > 200 ? '<p class="tiny" style="margin:6px 0 0">Above ' + CUR.symbol + '200 Alipay charges 3% of the excess; below it, nothing.</p>'
               : '<p class="tiny" style="margin:6px 0 0">No fee: the 3% applies only to the amount above ' + CUR.symbol + '200.</p>');
  }
  if (feeEl) feeEl.addEventListener("input", paintFee);

  /* budget */
  var nightsEl = $("#nights"), hotelEl = $("#hotel"), foodEl = $("#food"), moveEl = $("#move"), peopleEl = $("#people"), budgetOut = $("#budgetOut");
  function paintBudget() {
    if (!budgetOut) return;
    var nights = parseInt(nightsEl.value, 10) || 0, people = parseInt(peopleEl.value, 10) || 1;
    var hotel = parseFloat(hotelEl.value) || 0, food = parseFloat(foodEl.value) || 0, move = parseFloat(moveEl.value) || 0;
    var tickets = selectedTotal();
    var stay = hotel * nights * Math.max(1, Math.ceil(people / 2));
    var eat = food * (nights + 1) * people;
    var transport = move * (nights + 1) * people;
    var sum = stay + eat + transport + tickets;
    budgetOut.innerHTML =
      '<div class="row"><span class="n">Lodging<small>' + nf(hotel) + ' × ' + nights + ' nights</small></span><span class="v">' + CUR.symbol + nf(stay) + '</span></div>' +
      '<div class="row"><span class="n">Food<small>' + nf(food) + ' × ' + (nights + 1) + ' days × ' + people + '</small></span><span class="v">' + CUR.symbol + nf(eat) + '</span></div>' +
      '<div class="row"><span class="n">Local transport<small>' + nf(move) + ' × ' + (nights + 1) + ' days × ' + people + '</small></span><span class="v">' + CUR.symbol + nf(transport) + '</span></div>' +
      '<div class="row"><span class="n">Tickets &amp; experiences chosen</span><span class="v">' + CUR.symbol + nf(tickets) + '</span></div>' +
      '<div class="totalrow"><span>Total for ' + people + ' <span class="small">(' + (nights + 1) + ' days)</span></span><b>' + CUR.symbol + nf(sum) + '</b></div>' +
      '<div class="totalrow"><span class="small">≈</span><b>' + nf(sum * rate) + ' KRW</b></div>';
  }
  [nightsEl, hotelEl, foodEl, moveEl, peopleEl].forEach(function (el) { if (el) el.addEventListener("input", paintBudget); });

  function paintMoney() { paintRate(); paintFee(); paintBudget(); paintQuick(); }
  function paintQuick() {
    var host = $("#quickList"); if (!host) return;
    host.innerHTML = (H.quick || []).map(function (q) {
      return '<div class="row"><span class="n">' + esc(q[0]) + '</span><span class="v">' + CUR.symbol + nf(q[1]) + ' · ' + nf(q[1] * rate) + ' KRW</span></div>';
    }).join("");
  }

  /* ---------------- selection & ratings ---------------- */
  function load(k) { try { return JSON.parse(LS.get(k, "{}")); } catch (e) { return {}; } }
  var sel = load("sel");      // id -> true, ordered in selOrder
  var selOrder = (LS.get("selOrder", "") || "").split(",").filter(Boolean);
  var rating = load("rating"); // id -> 1..5
  var rec = load("rec");       // id -> true
  var note = load("note");     // id -> string
  function saveSel() { LS.set("sel", JSON.stringify(sel)); LS.set("selOrder", selOrder.join(",")); }
  function isSel(id) { return !!sel[id]; }
  function toggleSel(id) {
    if (sel[id]) { delete sel[id]; selOrder = selOrder.filter(function (x) { return x !== id; }); }
    else { sel[id] = true; selOrder.push(id); }
    saveSel(); renderSpots(); renderMap(); paintBudget(); paintSelBar();
  }
  function selectedTotal() {
    var t = 0;
    selOrder.forEach(function (id) { var p = byId[id]; if (p) t += p.price || 0; });
    return t;
  }
  function paintSelBar() {
    $$("[data-selcount]").forEach(function (el) { el.textContent = selOrder.length; });
    $$("[data-seltotal]").forEach(function (el) { el.textContent = CUR.symbol + nf(selectedTotal()); });
    $$("[data-selkrw]").forEach(function (el) { el.textContent = nf(selectedTotal() * rate) + " KRW"; });
  }

  /* ---------------- places ---------------- */
  var view = LS.get("view", "cat");      // cat | area | grade | rating
  var catFilter = LS.get("cat", "all");
  var gradeFilter = LS.get("grade", "all");
  var q = "";
  function catName(k) { var c = (H.cats || []).filter(function (x) { return x.key === k; })[0]; return c ? c.name : k; }
  function areaName(k) { var a = (H.areas || []).filter(function (x) { return x.key === k; })[0]; return a ? a.name : (k || ""); }
  function areaOf(p) { return p.area || p.cat; }
  function matches(p) {
    if (catFilter !== "all" && p.cat !== catFilter) return false;
    if (gradeFilter !== "all" && String(p.grade) !== gradeFilter) return false;
    if (!q) return true;
    var hay = [p.name, p.local, p.desc, p.tip, p.access, p.area, p.cat, (p.tags || []).join(" ")].join(" ").toLowerCase();
    return q.split(/\s+/).every(function (w) { return hay.indexOf(w) >= 0; });
  }
  function sorted(list) {
    var arr = list.slice();
    if (view === "grade") arr.sort(function (a, b) { return (a.grade || 9) - (b.grade || 9) || (a.price - b.price); });
    else if (view === "rating") arr.sort(function (a, b) { return (rating[b.id] || 0) - (rating[a.id] || 0) || (rec[b.id] ? 1 : 0) - (rec[a.id] ? 1 : 0) || (a.grade || 9) - (b.grade || 9); });
    else if (view === "area") arr.sort(function (a, b) { return areaName(areaOf(a)).localeCompare(areaName(areaOf(b))) || (a.grade || 9) - (b.grade || 9); });
    else arr.sort(function (a, b) { return catName(a.cat).localeCompare(catName(b.cat)) || (a.grade || 9) - (b.grade || 9); });
    return arr;
  }
  function stars(id) {
    var v = rating[id] || 0;
    return '<span class="stars" role="group" aria-label="Rating">' + [1, 2, 3, 4, 5].map(function (n) {
      return '<button type="button" data-star="' + id + '" data-v="' + n + '" class="' + (n <= v ? "on" : "") + '" aria-label="' + n + ' star">★</button>';
    }).join("") + '</span>';
  }
  function spotCard(p) {
    var price = p.price ? CUR.symbol + nf(p.price) : (p.priceNote || "Free");
    return '<article class="spot" data-id="' + p.id + '">' +
      '<div class="spot-h"><span class="ic" aria-hidden="true">' + esc(p.badge || (p.local || "·").slice(0, 1)) + '</span>' +
      '<div class="t"><b>' + esc(p.name) + '</b><small>' + esc(p.local || "") + (p.local ? " · " : "") + esc(areaName(areaOf(p))) + '</small></div>' +
      '<div class="p">' + esc(price) + '<small>' + (p.price ? nf(p.price * rate) + " KRW" : "") + '</small></div></div>' +
      '<p class="spot-d">' + esc(p.desc) + '</p>' +
      '<div class="spot-meta">' +
        '<span class="badge g' + (p.grade || 3) + '">Grade ' + (p.grade || 3) + '</span>' +
        '<span class="badge">' + esc(catName(p.cat)) + '</span>' +
        (p.hours ? '<span class="badge">' + esc(p.hours) + '</span>' : '') +
        (p.mins ? '<span class="badge">' + p.mins + ' min</span>' : '') +
      '</div>' +
      (note[p.id] ? '<p class="spot-d" style="color:var(--muted);font-style:italic">“' + esc(note[p.id]) + '”</p>' : '') +
      '<div class="spot-act">' +
        '<button type="button" class="mini" data-sel="' + p.id + '" aria-pressed="' + (isSel(p.id) ? "true" : "false") + '">' + (isSel(p.id) ? "✓ On your route" : "＋ Add to route") + '</button>' +
        '<button type="button" class="mini" data-rec="' + p.id + '" aria-pressed="' + (rec[p.id] ? "true" : "false") + '">👍 ' + (rec[p.id] ? "Recommended" : "Recommend") + '</button>' +
        '<button type="button" class="mini" data-open="' + p.id + '">Details</button>' +
        stars(p.id) +
      '</div></article>';
  }
  function renderSpots() {
    var host = $("#spotList"); if (!host) return;
    var list = sorted(PLACES.filter(matches));
    var html = "", lastKey = null;
    list.forEach(function (p) {
      var k = view === "cat" ? catName(p.cat) : view === "area" ? areaName(areaOf(p)) : view === "grade" ? "Grade " + p.grade : null;
      if (k && k !== lastKey) { html += '<div class="grouplabel">' + esc(k) + '<span class="badge">' + list.filter(function (x) { return (view === "cat" ? catName(x.cat) : view === "area" ? areaName(areaOf(x)) : "Grade " + x.grade) === k; }).length + '</span></div>'; lastKey = k; }
      html += spotCard(p);
    });
    host.innerHTML = html || '<div class="emptyhint">Nothing matches. Clear the filters or try another word.</div>';
    var c = $("#spotCount"); if (c) c.textContent = list.length + " of " + PLACES.length + " places";
    var ci = $("#spotCountInline"); if (ci) ci.textContent = list.length;
  }
  function paintViewChips() {
    $$("[data-view]").forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-view") === view ? "true" : "false"); });
    $$("[data-cat]").forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-cat") === catFilter ? "true" : "false"); });
    $$("[data-grade]").forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-grade") === gradeFilter ? "true" : "false"); });
  }
  document.addEventListener("click", function (e) {
    var t = e.target.closest ? e.target.closest("[data-view],[data-cat],[data-grade],[data-sel],[data-rec],[data-open],[data-star],[data-close],[data-plan-add],[data-plan-x]") : null;
    if (!t) return;
    if (t.hasAttribute("data-view")) { view = t.getAttribute("data-view"); LS.set("view", view); paintViewChips(); renderSpots(); return; }
    if (t.hasAttribute("data-cat")) { catFilter = t.getAttribute("data-cat"); LS.set("cat", catFilter); paintViewChips(); renderSpots(); return; }
    if (t.hasAttribute("data-grade")) { gradeFilter = t.getAttribute("data-grade"); LS.set("grade", gradeFilter); paintViewChips(); renderSpots(); return; }
    if (t.hasAttribute("data-sel")) { toggleSel(t.getAttribute("data-sel")); return; }
    if (t.hasAttribute("data-rec")) { var id = t.getAttribute("data-rec"); rec[id] = !rec[id]; LS.set("rec", JSON.stringify(rec)); renderSpots(); return; }
    if (t.hasAttribute("data-open")) { openPlace(t.getAttribute("data-open")); return; }
    if (t.hasAttribute("data-star")) { var pid = t.getAttribute("data-star"), v = parseInt(t.getAttribute("data-v"), 10); rating[pid] = rating[pid] === v ? 0 : v; LS.set("rating", JSON.stringify(rating)); renderSpots(); return; }
    if (t.hasAttribute("data-close")) { closeDlg(t.closest("dialog")); return; }
    if (t.hasAttribute("data-plan-add")) { addToPlan(t.getAttribute("data-plan-add")); return; }
    if (t.hasAttribute("data-plan-x")) { removeFromPlan(t.getAttribute("data-plan-x")); return; }
  });

  /* notes & detail dialog */
  var dlg = $("#placeDlg");
  function openPlace(id) {
    var p = byId[id]; if (!p || !dlg) return;
    var price = p.price ? CUR.symbol + nf(p.price) + " · " + nf(p.price * rate) + " KRW" : (p.priceNote || "Free");
    $("#placeDlgBody").innerHTML =
      '<div class="dlg-h"><div class="t"><span class="k">' + esc(catName(p.cat)) + ' · ' + esc(areaName(areaOf(p))) + '</span>' +
      '<h3>' + esc(p.name) + '<small>' + esc(p.local || "") + '</small></h3></div>' +
      '<button class="dlg-x" data-close aria-label="Close">✕</button></div>' +
      '<div class="dlg-body">' +
      '<p><span class="badge g' + (p.grade || 3) + '">Grade ' + (p.grade || 3) + '</span> <b>' + esc(price) + '</b></p>' +
      '<h4>What it is</h4><p>' + esc(p.desc) + '</p>' +
      (p.tip ? '<h4>Local tip</h4><p>' + esc(p.tip) + '</p>' : '') +
      '<h4>Practical</h4><dl class="kv">' +
        (p.hours ? '<dt>Hours</dt><dd>' + esc(p.hours) + '</dd>' : '') +
        (p.closed ? '<dt>Closed</dt><dd>' + esc(p.closed) + '</dd>' : '') +
        (p.access ? '<dt>Getting there</dt><dd>' + esc(p.access) + '</dd>' : '') +
        (p.mins ? '<dt>Allow</dt><dd>' + p.mins + ' min</dd>' : '') +
      '</dl>' +
      '<h4>Your note</h4><div class="field"><textarea id="noteBox" rows="2" placeholder="One line to remember">' + esc(note[id] || "") + '</textarea></div>' +
      '</div>' +
      '<div class="dlg-foot">' +
        '<button type="button" class="btn primary" data-sel="' + p.id + '">' + (isSel(p.id) ? "✓ On your route" : "＋ Add to route") + '</button>' +
        '<a class="btn" href="' + mapLink(p) + '" target="_blank" rel="noopener">Open in maps</a>' +
        '<button type="button" class="btn" data-close>Close</button>' +
      '</div>';
    $("#noteBox").addEventListener("change", function () { note[id] = this.value.trim(); LS.set("note", JSON.stringify(note)); renderSpots(); });
    if (typeof dlg.showModal === "function") dlg.showModal(); else dlg.setAttribute("open", "");
  }
  function mapLink(p) {
    return "https://uri.amap.com/marker?position=" + p.lon + "," + p.lat + "&name=" + encodeURIComponent(p.name) +
      "&coordinate=gaode&callnative=0";
  }
  function closeDlg(d) { if (!d) return; if (typeof d.close === "function") d.close(); else d.removeAttribute("open"); }

  /* ---------------- checklist ---------------- */
  var ck = load("ck");
  function renderCheck() {
    var host = $("#ckList"); if (!host) return;
    host.innerHTML = (H.checklist || []).map(function (g) {
      return '<div class="ckgrp"><h4>' + esc(g.group) + '</h4>' + g.items.map(function (it) {
        return '<label class="ck' + (ck[it.id] ? " done" : "") + '"><input type="checkbox" data-ck="' + it.id + '"' + (ck[it.id] ? " checked" : "") + '><span>' + esc(it.label) + '</span></label>';
      }).join("") + '</div>';
    }).join("");
    var total = (H.checklist || []).reduce(function (a, g) { return a + g.items.length; }, 0);
    var done = Object.keys(ck).filter(function (k) { return ck[k]; }).length;
    var pct = total ? Math.round(done / total * 100) : 0;
    var b = $("#ckBar"); if (b) b.style.width = pct + "%";
    var p = $("#ckPct"); if (p) p.textContent = pct + "%";
    var c = $("#ckCount"); if (c) c.textContent = done + " / " + total + " done";
  }
  document.addEventListener("change", function (e) {
    if (e.target.matches("[data-ck]")) {
      ck[e.target.getAttribute("data-ck")] = e.target.checked;
      LS.set("ck", JSON.stringify(ck));
      e.target.closest(".ck").classList.toggle("done", e.target.checked);
      renderCheck();
    }
  });
  var ckReset = $("#ckReset");
  if (ckReset) ckReset.addEventListener("click", function () { if (confirm("Clear every check mark?")) { ck = {}; LS.set("ck", "{}"); renderCheck(); } });

  /* ---------------- planner ---------------- */
  var mode = LS.get("pMode", "traveler");           // traveler | resident
  var plan = (LS.get("plan", "") || "").split(",").filter(Boolean);
  var startDow = parseInt(LS.get("dow", "1"), 10);
  var days = parseInt(LS.get("days", "2"), 10);
  var DOW = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  function presetList() { return (H.presets || []).filter(function (p) { return p.mode === mode && (!p.city || p.city === cityKey); }); }
  function renderPlanner() {
    paintModeChips();
    var host = $("#courseList");
    if (host) {
      host.innerHTML = presetList().map(function (p) {
        return '<button type="button" class="course" data-course="' + p.id + '"><b>' + esc(p.title) + '</b><small>' + esc(p.sub) + '</small>' +
          '<small class="mono" style="color:var(--red2);margin-top:5px">' + p.days.length + ' days · ' + p.days.reduce(function (a, d) { return a + d.items.length; }, 0) + ' stops</small></button>';
      }).join("");
    }
    var sel2 = $("#daySelect");
    if (sel2) { sel2.innerHTML = [0, 1, 2, 3, 4, 5, 6].map(function (d) { return '<option value="' + d + '"' + (d === startDow ? " selected" : "") + '>Day 1: ' + DOW[d] + '</option>'; }).join(""); }
    var dn = $("#dayCount"); if (dn) dn.textContent = days + (days === 1 ? " day" : " days");
    renderPlan();
  }
  function paintModeChips() {
    $$("[data-mode]").forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-mode") === mode ? "true" : "false"); });
  }
  $$("[data-mode]").forEach(function (b) {
    b.addEventListener("click", function () { mode = b.getAttribute("data-mode"); LS.set("pMode", mode); renderPlanner(); });
  });
  var daySel = $("#daySelect");
  if (daySel) daySel.addEventListener("change", function () { startDow = parseInt(this.value, 10); LS.set("dow", String(startDow)); renderPlan(); });
  var dayMinus = $("#dayMinus"), dayPlus = $("#dayPlus");
  if (dayMinus) dayMinus.addEventListener("click", function () { days = Math.max(1, days - 1); LS.set("days", String(days)); renderPlanner(); });
  if (dayPlus) dayPlus.addEventListener("click", function () { days = Math.min(6, days + 1); LS.set("days", String(days)); renderPlanner(); });
  document.addEventListener("click", function (e) {
    var c = e.target.closest && e.target.closest("[data-course]");
    if (!c) return;
    var p = (H.presets || []).filter(function (x) { return x.id === c.getAttribute("data-course") && (!x.city || x.city === cityKey); })[0];
    if (!p) return;
    plan = [];
    p.days.forEach(function (d) { d.items.forEach(function (id) { plan.push(id); }); });
    days = p.days.length;
    LS.set("plan", plan.join(",")); LS.set("days", String(days));
    renderPlanner();
    document.getElementById("planOut").scrollIntoView({ behavior: "smooth", block: "start" });
  });
  function addToPlan(id) {
    if (plan.indexOf(id) < 0) plan.push(id);
    LS.set("plan", plan.join(","));
    if (!isSel(id)) toggleSel(id); else renderMap();
    renderPlan();
  }
  function removeFromPlan(id) { plan = plan.filter(function (x) { return x !== id; }); LS.set("plan", plan.join(",")); renderPlan(); }
  function closedOn(p, dow) { return (p.closedDows || []).indexOf(dow) >= 0; }
  function renderPlan() {
    var host = $("#planOut"); if (!host) return;
    if (!plan.length) {
      host.innerHTML = '<div class="emptyhint"><b>No stops yet.</b><br>Pick a course above, or add places from the Places tab with “＋ Add to route”.</div>';
      paintSelBar(); return;
    }
    var perDay = Math.max(1, Math.ceil(plan.length / days));
    var html = "";
    for (var d = 0; d < days; d++) {
      var items = plan.slice(d * perDay, (d + 1) * perDay);
      if (!items.length) continue;
      var dow = (startDow + d) % 7;
      html += '<section class="day"><div class="day-h"><h4>Day ' + (d + 1) + '</h4><small>' + DOW[dow] + ' · ' + items.length + ' stops</small></div>';
      items.forEach(function (id, i) {
        var p = byId[id]; if (!p) return;
        var w = closedOn(p, dow) ? '<span class="warn">⚠ Likely closed on ' + DOW[dow] + ' — ' + esc(p.closed) + '</span>' : '';
        html += '<div class="planitem"><span class="no">' + (i + 1) + '</span><div class="n"><b>' + esc(p.name) + '</b><small>' + esc(catName(p.cat)) + (p.mins ? " · " + p.mins + " min" : "") + (p.price ? " · " + CUR.symbol + nf(p.price) : "") + '</small>' + w + '</div>' +
          '<button type="button" class="x" data-plan-x="' + p.id + '" aria-label="Remove">✕</button></div>';
      });
      html += '</section>';
    }
    html += '<div class="card"><div class="totalrow"><span>Stops <span class="small">(' + plan.length + ')</span></span><b>' + CUR.symbol + nf(plan.reduce(function (a, id) { return a + ((byId[id] && byId[id].price) || 0); }, 0)) + '</b></div>' +
      '<p class="tiny" style="margin:6px 0 0">Entry prices only. Meals and transport are in the Money tab.</p>' +
      '<div class="chips" style="margin-top:8px"><button type="button" class="btn sm" id="planShare">Copy share link</button><button type="button" class="btn sm" id="planText">Copy as text</button><button type="button" class="btn sm" id="planClear">Clear</button></div>' +
      '<textarea class="sharebox" id="planShareOut" rows="3" readonly style="margin-top:8px"></textarea></div>';
    host.innerHTML = html;
    $("#planShare").addEventListener("click", function () {
      var ids = plan.join(",");
      var u = new URL(location.href); u.searchParams.set("p", ids); u.searchParams.set("t", "4"); u.searchParams.set("r", cityKey);
      var url = u.toString();
      $("#planShareOut").value = url;
      copyText(url);
      this.textContent = "Link copied";
    });
    $("#planText").addEventListener("click", function () {
      var lines = ["Field Note — " + (H.cityName || "") + " plan", ""];
      var pd = Math.max(1, Math.ceil(plan.length / days));
      for (var k = 0; k < days; k++) {
        var its = plan.slice(k * pd, (k + 1) * pd); if (!its.length) continue;
        lines.push("Day " + (k + 1) + " (" + DOW[(startDow + k) % 7] + ")");
        its.forEach(function (id, i) { var p = byId[id]; if (p) lines.push("  " + (i + 1) + ". " + p.name + (p.price ? " — " + CUR.symbol + p.price : "")); });
        lines.push("");
      }
      $("#planShareOut").value = lines.join("\n");
      copyText(lines.join("\n"));
      this.textContent = "Text copied";
    });
    $("#planClear").addEventListener("click", function () { plan = []; LS.set("plan", ""); renderPlan(); });
    paintSelBar();
  }
  function copyText(t) {
    if (navigator.clipboard) navigator.clipboard.writeText(t).catch(function () {});
    else { var a = document.createElement("textarea"); a.value = t; document.body.appendChild(a); a.select(); try { document.execCommand("copy"); } catch (e) {} a.remove(); }
  }

  /* ---------------- map ---------------- */
  var trans = LS.get("trans", "transit");
  function renderMap() {
    var stage = $("#mpStage"); if (!stage) return;
    var svg = $("#mpSvg"); if (!svg) return;
    var list = PLACES.filter(function (p) { return p.lat && p.lon; });
    if (!list.length) return;
    var pad = 0.06;
    var lon0 = Math.min.apply(null, list.map(function (p) { return p.lon; })), lon1 = Math.max.apply(null, list.map(function (p) { return p.lon; }));
    var lat0 = Math.min.apply(null, list.map(function (p) { return p.lat; })), lat1 = Math.max.apply(null, list.map(function (p) { return p.lat; }));
    var dx = Math.max(0.02, lon1 - lon0), dy = Math.max(0.02, lat1 - lat0);
    lon0 -= dx * pad; lon1 += dx * pad; lat0 -= dy * pad; lat1 += dy * pad;
    var W = 600, Hh = 420;
    var x = function (lon) { return (lon - lon0) / (lon1 - lon0) * W; };
    var merc = function (lat) { return Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)); };
    var m1 = merc(lat1), m0 = merc(lat0);
    var y = function (lat) { return (m1 - merc(lat)) / (m1 - m0) * Hh; };
    var grid = "";
    for (var gx = 0; gx <= 6; gx++) grid += '<line x1="' + (gx * W / 6) + '" y1="0" x2="' + (gx * W / 6) + '" y2="' + Hh + '" stroke="rgba(60,80,80,.13)" stroke-width="1"/>';
    for (var gy = 0; gy <= 4; gy++) grid += '<line x1="0" y1="' + (gy * Hh / 4) + '" x2="' + W + '" y2="' + (gy * Hh / 4) + '" stroke="rgba(60,80,80,.13)" stroke-width="1"/>';
    svg.setAttribute("viewBox", "0 0 " + W + " " + Hh);
    $("#mpWorld").innerHTML = '<rect x="0" y="0" width="' + W + '" height="' + Hh + '" fill="#d3e2e0"/>' + grid +
      (H.mapLabels || []).filter(function (l) { return l.city === cityKey || !l.city; }).map(function (l) {
        return '<text x="' + x(l.lon) + '" y="' + y(l.lat) + '" font-size="11" fill="#4a5b58" font-family="monospace" text-anchor="middle">' + esc(l.name) + '</text>';
      }).join("");
    $$(".pin", stage).forEach(function (p) { p.remove(); });
    var rect = stage.getBoundingClientRect();
    list.forEach(function (p) {
      var b = document.createElement("button");
      var idx = selOrder.indexOf(p.id);
      b.type = "button";
      b.className = "pin" + (idx < 0 ? " unnumbered" : "");
      b.setAttribute("data-grade", p.grade || 3);
      b.setAttribute("aria-pressed", isSel(p.id) ? "true" : "false");
      b.setAttribute("data-pin", p.id);
      b.setAttribute("aria-label", p.name);
      b.textContent = idx >= 0 ? String(idx + 1) : "";
      b.style.left = (x(p.lon) / W * 100) + "%";
      b.style.top = (y(p.lat) / Hh * 100) + "%";
      b.addEventListener("click", function () {
        if (!isSel(p.id)) toggleSel(p.id);
        openPlace(p.id);
      });
      stage.appendChild(b);
    });
    $$("[data-pin]", stage).forEach(function () {});
    var chips = $("#mpChips");
    if (chips) chips.innerHTML = sorted(PLACES.filter(function (p) { return p.lat; })).map(function (p) {
      return '<button type="button" class="chip" data-pin-chip="' + p.id + '" aria-pressed="' + (isSel(p.id) ? "true" : "false") + '">' + esc(p.name) + '</button>';
    }).join("");
    $$("[data-pin-chip]").forEach(function (b) {
      b.addEventListener("click", function () {
        var id = b.getAttribute("data-pin-chip");
        if (!isSel(id)) toggleSel(id); else openPlace(id);
      });
    });
    if (window.MPTILES) window.MPTILES.show(lat0, lon0, lat1, lon1);
    renderLegs();
    paintTrans();
  }
  function paintTrans() {
    $$("[data-trans]").forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-trans") === trans ? "true" : "false"); });
  }
  $$("[data-trans]").forEach(function (b) {
    b.addEventListener("click", function () { trans = b.getAttribute("data-trans"); LS.set("trans", trans); paintTrans(); renderLegs(); });
  });
  function haversine(a, b) {
    var R = 6371, dLat = (b.lat - a.lat) * Math.PI / 180, dLon = (b.lon - a.lon) * Math.PI / 180;
    var la1 = a.lat * Math.PI / 180, la2 = b.lat * Math.PI / 180;
    var h = Math.sin(dLat / 2) * Math.sin(dLat / 2) + Math.cos(la1) * Math.cos(la2) * Math.sin(dLon / 2) * Math.sin(dLon / 2);
    return 2 * R * Math.asin(Math.sqrt(h));
  }
  function legTime(km) {
    if (trans === "walk") return Math.max(2, Math.round(km / 4.6 * 60));
    if (trans === "drive") return Math.max(4, Math.round(km / 24 * 60 + 4));
    return km < 1.3 ? Math.max(2, Math.round(km / 4.8 * 60)) : Math.max(6, Math.round(km / 17 * 60 + 8));
  }
  function renderLegs() {
    var host = $("#mpLegs"); if (!host) return;
    var stops = selOrder.map(function (id) { return byId[id]; }).filter(Boolean);
    if (stops.length < 2) { host.innerHTML = '<p class="tiny">Add two or more places to see leg times. The order is the order you added them.</p>'; return; }
    var html = "", tot = 0;
    for (var i = 1; i < stops.length; i++) {
      var km = haversine(stops[i - 1], stops[i]), t = legTime(km); tot += t;
      html += '<div class="row"><span class="n">' + (i) + ' → ' + (i + 1) + ' <small>' + esc(stops[i - 1].name) + ' → ' + esc(stops[i].name) + '</small></span><span class="v">' + (km < 1 ? Math.round(km * 1000) + " m" : km.toFixed(1) + " km") + ' · ' + t + ' min</span></div>';
    }
    html += '<div class="totalrow"><span>Total moving time</span><b>' + tot + ' min</b></div>';
    host.innerHTML = html;
  }

  /* ---------------- guides & faq ---------------- */
  function renderGuides() {
    var host = $("#guideList"); if (!host) return;
    host.innerHTML = (H.guides || []).map(function (g) {
      return '<details class="guide" id="' + g.id + '"><summary><span><span class="gt">' + esc(g.title) + '</span><span class="gs">' + esc(g.summary) + '</span></span><span class="gc">' + esc(g.tag || "Guide") + '</span></summary>' +
        '<div class="gbody"><p>' + esc(g.body || g.summary) + '</p>' + (g.page ? '<p><a href="' + g.page + '">Read the full guide →</a></p>' : '') + '</div></details>';
    }).join("");
    var faq = $("#faqList");
    if (faq) faq.innerHTML = (H.faq || []).map(function (f) { return '<details class="faq"><summary>' + esc(f.q) + '</summary><div class="a">' + esc(f.a) + '</div></details>'; }).join("");
  }

  /* ---------------- sos & feedback ---------------- */
  var sos = $("#sosDlg");
  var sosBtn = $("#sosOpen");
  if (sosBtn) sosBtn.addEventListener("click", function () {
    $("#sosBody").innerHTML =
      (H.sos || []).map(function (s) { return '<div class="emg"><div><b>' + esc(s.number) + '</b> <span>' + esc(s.label) + '</span><br><span class="tiny">' + esc(s.note || "") + '</span></div></div>'; }).join("") +
      '<h4 style="margin:14px 0 4px">Useful lines</h4>' +
      (H.phrases || []).map(function (p) { return '<div class="row"><span class="n">' + esc(p.en) + '<small>' + esc(p.local || "") + '</small></span><span class="v">' + esc(p.say || "") + '</span></div>'; }).join("");
    sos.showModal();
  });
  var fb = $("#fbDlg");
  var fbOpen = $$("#fbOpen");
  fbOpen.forEach(function (b) { b.addEventListener("click", function () { fb.showModal(); }); });
  var fbSend = $("#fbSend");
  if (fbSend) fbSend.addEventListener("click", function (e) {
    e.preventDefault();
    var body = $("#fbBody").value.trim();
    if (!body) { $("#fbMsg").textContent = "Please write a line first."; return; }
    copyText(body + "\n\n— sent from " + location.href);
    $("#fbMsg").textContent = "Copied. Paste it into an email to the operator, or keep it for yourself. (No endpoint is connected yet.)";
  });


  /* search */
  var searchEl = $("#search");
  if (searchEl) {
    searchEl.value = LS.get("q", "");
    q = searchEl.value.trim().toLowerCase();
    searchEl.addEventListener("input", function () { q = this.value.trim().toLowerCase(); LS.set("q", this.value); renderSpots(); });
  }
  var searchClear = $("#searchClear");
  if (searchClear) searchClear.addEventListener("click", function () { if (searchEl) searchEl.value = ""; q = ""; LS.set("q", ""); renderSpots(); });
  $$("[data-goto]").forEach(function (b) { b.addEventListener("click", function (e) { e.preventDefault(); goTab(parseInt(b.getAttribute("data-goto"), 10)); }); });

  /* ---------------- boot ---------------- */
  function boot() {
    if (params.get("p")) { plan = params.get("p").split(",").filter(function (id) { return byId[id]; }); LS.set("plan", plan.join(",")); }
    paintCity();
    paintViewChips();
    renderSpots(); renderCheck(); renderPlanner(); renderMap(); renderGuides();
    paintMoney();
    var wantTab = parseInt(params.get("t") || LS.get("tab") || "1", 10);
    goTab(wantTab, false);
    if (params.get("p")) goTab(4, false);
    var tt = $("#totop"); if (tt) tt.addEventListener("click", function () { window.scrollTo({ top: 0, behavior: "smooth" }); });
  }

  /* ---------------- real road map (Leaflet + OpenStreetMap) ----------------
     웹에서는 실제 도로·건물·지명 타일을 깔고, 타일·라이브러리를 받을 수 없는
     환경(앱 미니앱 등)에서는 위 SVG 개략 지도를 그대로 쓴다. */
  var MPT = (function () {
    var TILE = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
    var ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors';
    var LIBS = [
      ["https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js", "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css"],
      ["https://unpkg.com/leaflet@1.9.4/dist/leaflet.js", "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"]
    ];
    var map = null, box = null, pending = null, lastW = 0, lastH = 0;

    function addCss(href) { var l = document.createElement("link"); l.rel = "stylesheet"; l.href = href; l.crossOrigin = ""; document.head.appendChild(l); }
    function addJs(src, ok, fail) { var sc = document.createElement("script"); sc.src = src; sc.async = true; sc.onload = ok; sc.onerror = fail; document.head.appendChild(sc); }
    function tryLib(i) {
      if (i >= LIBS.length) return;
      addJs(LIBS[i][0], function () { addCss(LIBS[i][1]); boot(); }, function () { tryLib(i + 1); });
    }
    function boot() {
      if (!window.L || map) return;
      var stage = $("#mpStage"); if (!stage) return;
      box = document.createElement("div");
      box.className = "mp-map";
      box.id = "mpMap";
      box.setAttribute("aria-hidden", "true");
      stage.insertBefore(box, stage.firstChild);
      try {
        map = L.map(box, {
          zoomControl: false, attributionControl: true, zoomSnap: 0, zoomDelta: 0.25,
          dragging: false, touchZoom: false, scrollWheelZoom: false, doubleClickZoom: false,
          boxZoom: false, keyboard: false, inertia: false, zoomAnimation: false,
          fadeAnimation: false, markerZoomAnimation: false, preferCanvas: true, minZoom: 3, maxZoom: 19
        });
        if (map.attributionControl) map.attributionControl.setPrefix("");
        var tl = L.tileLayer(TILE, { maxZoom: 19, attribution: ATTR, crossOrigin: true });
        tl.addTo(map);
        try {
          tl.on("tileload", function () { document.documentElement.classList.add("map-live"); });
          setTimeout(function () {
            if (!document.documentElement.classList.contains("map-live")) {
              try { map.remove(); } catch (e2) {}
              map = null;
            }
          }, 3200);
        } catch (e1) {}
        if (!document.querySelector(".mp-credit")) {
          var cr = document.createElement("p");
          cr.className = "mp-credit";
          cr.innerHTML = 'Real roads and buildings &middot; map data &copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors';
          stage.parentNode.insertBefore(cr, stage.nextSibling);
        }
        if (pending) show.apply(null, pending);
      } catch (e) { map = null; }
    }
    function show(lat0, lon0, lat1, lon1) {
      pending = [lat0, lon0, lat1, lon1];
      if (!map) return;
      var svg = $("#mpSvg"), stage = $("#mpStage");
      if (!svg || !stage) return;
      var sr = svg.getBoundingClientRect(), pr = stage.getBoundingClientRect();
      if (!sr.width || !sr.height) return;
      box.style.left = (sr.left - pr.left) + "px";
      box.style.top = (sr.top - pr.top) + "px";
      box.style.width = sr.width + "px";
      box.style.height = sr.height + "px";
      if (Math.abs(sr.width - lastW) > 1 || Math.abs(sr.height - lastH) > 1) {
        lastW = sr.width; lastH = sr.height;
        map.invalidateSize({ animate: false, pan: false });
      }
      if (!(lon1 - lon0 > 1e-6)) return;
      try { map.fitBounds([[lat0, lon0], [lat1, lon1]], { animate: false, padding: [0, 0] }); } catch (e) {}
    }
    document.addEventListener("click", function (e) {
      var t = e.target;
      if (t && t.closest && t.closest("#tab-5") && pending) setTimeout(function () { show.apply(null, pending); }, 60);
    }, true);
    var rt = 0;
    window.addEventListener("resize", function () {
      clearTimeout(rt);
      rt = setTimeout(function () { if (pending) show.apply(null, pending); }, 150);
    });
    if (document.readyState === "complete" || document.readyState === "interactive") setTimeout(function () { tryLib(0); }, 30);
    else document.addEventListener("DOMContentLoaded", function () { setTimeout(function () { tryLib(0); }, 30); });
    return { show: show, get map() { return map; } };
  })();
  window.MPTILES = MPT;

  document.addEventListener("DOMContentLoaded", boot);
  if (document.readyState !== "loading") boot();
})();
