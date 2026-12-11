/* Explorateur AccéléroAP : filtres, agrégation, graphiques et statistiques dans le navigateur. */
(function () {
  "use strict";
  var D = DATA || { jours: [], horaire: [], participants: [], groupements: [], variables: [] };
  var DAYS = D.jours;
  var DOW = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"];
  var DOW_SHORT = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"];
  var VARS = D.variables;
  var VAR = {}; VARS.forEach(function (v) { VAR[v.k] = v; });
  var INFO = {}; D.participants.forEach(function (p) { INFO[p.participant] = p; });
  var PARTS = Array.from(new Set(DAYS.map(function (d) { return d.participant; }))).sort();
  var PALETTE = ["#2f6f4f", "#3b6ea8", "#c05a2b", "#7a4f9a", "#b8860b", "#2a8c8c", "#a83b5b", "#5c6b2f",
    "#4a4a8a", "#8c5a2a", "#1f7a99", "#9a3f8c"];
  var CATS = [
    { k: "assis", label: "Assis (sédentaire)", color: "#4f5d75" },
    { k: "debout", label: "Debout immobile", color: "#b8a9d9" },
    { k: "sedinc", label: "Sédentaire (posture inconnue)", color: "#8fa7c9" },
    { k: "leger", label: "Léger", color: "#f2c14e" },
    { k: "modere", label: "Modéré", color: "#f28c38" },
    { k: "vig", label: "Vigoureux", color: "#c0392b" },
    { k: "nonporte", label: "Non porté", color: "#bdbdbd", excl: true },
    { k: "sansdon", label: "Sans données", color: "#eeeeee", excl: true }
  ];
  var charts = {};
  var state = { parts: new Set(PARTS), groups: {}, valid: true, dows: new Set([0, 1, 2, 3, 4, 5, 6]), from: "", to: "" };

  // ------------------------------------------------------------------ utilitaires
  function $(id) { return document.getElementById(id); }
  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) { if (k === "class") e.className = attrs[k]; else e.setAttribute(k, attrs[k]); });
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function num(v) { return (v === null || v === undefined || v === "" || !isFinite(v)) ? null : Number(v); }
  function fmt(v, dec) {
    if (v === null || v === undefined || !isFinite(v)) return "–";
    if (dec === undefined) { var a = Math.abs(v); dec = Number.isInteger(Number(v)) || a >= 100 ? 0 : a >= 10 ? 1 : 2; }
    return Number(v).toLocaleString("fr-FR", { minimumFractionDigits: dec, maximumFractionDigits: dec });
  }
  function fmtP(p) { if (!isFinite(p)) return "–"; return p < 0.001 ? "< 0,001" : fmt(p, 3); }
  function hm(min) { if (!isFinite(min)) return "–"; var m = Math.round(min); return m < 60 ? m + " min" : Math.floor(m / 60) + " h " + String(m % 60).padStart(2, "0"); }
  function ddmm(iso) { return iso ? iso.slice(8, 10) + "/" + iso.slice(5, 7) : ""; }
  function varLabel(k) { var v = VAR[k]; return v ? v.label + (v.unit ? " (" + v.unit + ")" : "") : k; }
  function destroy(id) { if (charts[id]) { charts[id].destroy(); delete charts[id]; } }
  function colorOf(p) { return PALETTE[PARTS.indexOf(p) % PALETTE.length]; }
  function groupBy(arr, keyFn) { var m = new Map(); arr.forEach(function (x) { var k = keyFn(x); if (!m.has(k)) m.set(k, []); m.get(k).push(x); }); return m; }
  function meanOf(arr, k) { return Stats.mean(arr.map(function (d) { return num(d[k]); })); }

  // barres d'erreur (IC 95 %) pour Chart.js : dataset.err = [[bas, haut], …]
  var errorBars = {
    id: "errorBars",
    afterDatasetsDraw: function (chart) {
      var ctx = chart.ctx;
      chart.data.datasets.forEach(function (ds, i) {
        if (!ds.err || !chart.isDatasetVisible(i)) return;
        var meta = chart.getDatasetMeta(i), y = chart.scales.y, area = chart.chartArea;
        ctx.save(); ctx.beginPath(); ctx.rect(area.left, area.top, area.right - area.left, area.bottom - area.top); ctx.clip();
        ctx.strokeStyle = "#333"; ctx.lineWidth = 1.2;
        meta.data.forEach(function (bar, j) {
          var e = ds.err[j]; if (!e || !isFinite(e[0]) || !isFinite(e[1])) return;
          var x = bar.x, y0 = y.getPixelForValue(e[0]), y1 = y.getPixelForValue(e[1]);
          var w = Math.min(10, (bar.width || 20) / 4);
          ctx.beginPath(); ctx.moveTo(x, y0); ctx.lineTo(x, y1);
          ctx.moveTo(x - w, y0); ctx.lineTo(x + w, y0); ctx.moveTo(x - w, y1); ctx.lineTo(x + w, y1); ctx.stroke();
        });
        ctx.restore();
      });
    }
  };
  Chart.register(errorBars);
  Chart.defaults.locale = "fr-FR";
  // axe vertical assez haut pour montrer les IC, sans laisser un IC très large écraser les barres
  function yMaxFor(vals, err) {
    var top = Math.max.apply(null, vals.filter(isFinite).concat([0]));
    var hi = Math.max.apply(null, err.filter(Boolean).map(function (e) { return e[1]; }).filter(isFinite).concat([top]));
    return Math.min(hi, top * 2) * 1.05 || undefined;
  }
  Chart.defaults.font.family = 'system-ui,-apple-system,"Segoe UI",Roboto,sans-serif';
  Chart.defaults.color = "#1f2933";

  // ------------------------------------------------------------------ sélection
  function partAllowed(p) {
    if (!state.parts.has(p)) return false;
    var info = INFO[p] || {};
    for (var g in state.groups) {
      var allowed = state.groups[g];
      if (allowed && !allowed.has(String(info[g] === undefined ? "" : info[g]))) return false;
    }
    return true;
  }
  function selectedDays() {
    return DAYS.filter(function (d) {
      if (!partAllowed(d.participant)) return false;
      if (state.valid && d.jour_valide === false) return false;
      var dw = DOW.indexOf(d.jour_semaine); if (dw >= 0 && !state.dows.has(dw)) return false;
      if (state.from && d.date < state.from) return false;
      if (state.to && d.date > state.to) return false;
      return true;
    });
  }
  function partMeans(days, keys) {
    var out = [];
    groupBy(days, function (d) { return d.participant; }).forEach(function (ds, p) {
      var r = { participant: p, nb_jours: ds.length };
      keys.forEach(function (k) { r[k] = meanOf(ds, k); });
      out.push(r);
    });
    return out.sort(function (a, b) { return a.participant < b.participant ? -1 : 1; });
  }

  // ------------------------------------------------------------------ barre latérale
  function buildSidebar() {
    $("meta").textContent = PARTS.length + " participant(s), " + DAYS.length + " jour(s) · généré le " + D.genere_le + " · outil " + D.version;
    $("reports").href = D.rapports || "rapports/index.html";
    var box = $("f-part");
    PARTS.forEach(function (p) {
      var l = el("label", { class: "chk" }); var c = el("input", { type: "checkbox" }); c.checked = true;
      c.addEventListener("change", function () { if (c.checked) state.parts.add(p); else state.parts.delete(p); render(); });
      c.dataset.part = p; l.appendChild(c);
      var info = INFO[p]; var txt = p + (info && D.groupements.length ? "  · " + D.groupements.map(function (g) { return info[g]; }).filter(Boolean).join(", ") : "");
      l.appendChild(document.createTextNode(txt)); box.appendChild(l);
    });
    document.querySelectorAll("[data-all=part]").forEach(function (b) { b.addEventListener("click", function () { setAllParts(true); }); });
    document.querySelectorAll("[data-none=part]").forEach(function (b) { b.addEventListener("click", function () { setAllParts(false); }); });
    var gbox = $("f-groups");
    D.groupements.forEach(function (g) {
      var vals = Array.from(new Set(PARTS.map(function (p) { return String((INFO[p] || {})[g] || ""); }))).sort();
      state.groups[g] = new Set(vals);
      gbox.appendChild(el("h2", null, g));
      var lst = el("div", { class: "list" });
      vals.forEach(function (v) {
        var l = el("label", { class: "chk" }); var c = el("input", { type: "checkbox" }); c.checked = true;
        c.addEventListener("change", function () { if (c.checked) state.groups[g].add(v); else state.groups[g].delete(v); render(); });
        l.appendChild(c); l.appendChild(document.createTextNode(v || "(non renseigné)")); lst.appendChild(l);
      });
      gbox.appendChild(lst);
    });
    var dbox = $("f-dow");
    DOW_SHORT.forEach(function (n, i) {
      var l = el("label", { class: "chk" }); var c = el("input", { type: "checkbox" }); c.checked = true;
      c.addEventListener("change", function () { if (c.checked) state.dows.add(i); else state.dows.delete(i); render(); });
      l.appendChild(c); l.appendChild(document.createTextNode(n)); dbox.appendChild(l);
    });
    $("f-valid").addEventListener("change", function (e) { state.valid = e.target.checked; render(); });
    var dates = DAYS.map(function (d) { return d.date; }).sort();
    if (dates.length) { $("f-from").min = $("f-to").min = dates[0]; $("f-from").max = $("f-to").max = dates[dates.length - 1]; }
    $("f-from").addEventListener("change", function (e) { state.from = e.target.value; render(); });
    $("f-to").addEventListener("change", function (e) { state.to = e.target.value; render(); });
  }
  function setAllParts(on) {
    state.parts = new Set(on ? PARTS : []);
    document.querySelectorAll("#f-part input").forEach(function (c) { c.checked = on; });
    render();
  }

  // ------------------------------------------------------------------ répartition du temps
  function dayCats(d) {
    var sed = num(d.temps_sedentaire_min) || 0, assis = num(d.temps_sed_assis_min), debout = num(d.temps_debout_immobile_min);
    var nonp = num(d.temps_non_porte_total_min); if (nonp === null) nonp = num(d.duree_non_port_min) || 0;
    return {
      assis: assis || 0, debout: debout || 0, sedinc: Math.max(0, sed - (assis || 0) - (debout || 0)),
      leger: num(d.temps_leger_min) || 0, modere: num(d.temps_modere_min) || 0, vig: num(d.temps_vigoureux_min) || 0,
      nonporte: nonp, sansdon: num(d.duree_sans_donnees_min) || 0
    };
  }
  function avgCats(list) {
    var r = {}; CATS.forEach(function (c) { r[c.k] = Stats.mean(list.map(function (x) { return x[c.k]; })) || 0; }); return r;
  }
  function catsFor(days, weight) {
    if (weight === "day") return avgCats(days.map(dayCats));
    var per = []; groupBy(days, function (d) { return d.participant; }).forEach(function (ds) { per.push(avgCats(ds.map(dayCats))); });
    return avgCats(per);
  }
  function pie(canvas, cats, unit, excl, small) {
    var shown = CATS.filter(function (c) { return excl || !c.excl; });
    var total = shown.reduce(function (s, c) { return s + cats[c.k]; }, 0);
    var vals = shown.map(function (c) { return unit === "pct" ? (total ? 100 * cats[c.k] / total : 0) : cats[c.k]; });
    return new Chart(canvas, {
      type: "doughnut",
      data: { labels: shown.map(function (c) { return c.label; }), datasets: [{ data: vals,
        backgroundColor: shown.map(function (c) { return c.color; }), borderColor: "#fff", borderWidth: small ? 1 : 2 }] },
      options: { responsive: true, maintainAspectRatio: true, cutout: "45%", animation: false,
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: function (ctx) {
          var raw = shown[ctx.dataIndex], m = cats[raw.k];
          return raw.label + " : " + hm(m) + " (" + fmt(total ? 100 * m / total : 0, 1) + " %)"; } } } } }
    });
  }
  function renderRep(days) {
    Object.keys(charts).filter(function (k) { return k.indexOf("rep") === 0; }).forEach(destroy);
    var out = $("rep-out"); out.innerHTML = "";
    var mode = $("rep-mode").value, unit = $("rep-unit").value, excl = $("rep-excl").checked, weight = $("rep-weight").value;
    $("rep-weight").parentElement.style.display = mode === "mean" ? "" : "none";
    if (!days.length) { out.textContent = "Aucun jour sélectionné."; return; }
    var hasPosture = days.some(function (d) { return num(d.temps_sed_assis_min) !== null; });
    $("rep-note").textContent = "Sédentaire = assis + debout immobile + posture inconnue. La posture n'est connue que si le téléphone est en poche avant (outil 1.3 et suivants)." +
      (hasPosture ? "" : " Aucune journée sélectionnée n'a de posture : relancez l'analyse avec la dernière version de l'outil.");
    if (mode === "mean") {
      var cats = catsFor(days, weight);
      var wrap = el("div", { class: "grid2" });
      var cbox = el("div"); var cv = el("canvas"); cbox.appendChild(cv); wrap.appendChild(cbox);
      var right = el("div");
      var shown = CATS.filter(function (c) { return excl || !c.excl; });
      var total = shown.reduce(function (s, c) { return s + cats[c.k]; }, 0);
      var nP = new Set(days.map(function (d) { return d.participant; })).size;
      right.appendChild(el("p", { class: "result" }, "Journée moyenne : " + hm(total) + " (" + nP + " participant(s), " + days.length + " jour(s))"));
      var lg = el("div", { class: "legend" });
      shown.forEach(function (c) {
        var it = el("div", { class: "it" }); var sw = el("span", { class: "sw" }); sw.style.background = c.color;
        it.appendChild(sw); it.appendChild(el("span", null, c.label));
        it.appendChild(el("span", { class: "v" }, hm(cats[c.k]) + " · " + fmt(total ? 100 * cats[c.k] / total : 0, 1) + " %"));
        lg.appendChild(it);
      });
      right.appendChild(lg); wrap.appendChild(right); out.appendChild(wrap);
      charts.rep0 = pie(cv, cats, unit, excl, false);
      return;
    }
    var groups = [];
    if (mode === "part") {
      groupBy(days, function (d) { return d.participant; }).forEach(function (ds, p) { groups.push({ title: p + " (" + ds.length + " j)", cats: catsFor(ds, "day") }); });
      groups.sort(function (a, b) { return a.title < b.title ? -1 : 1; });
    } else {
      days.slice().sort(function (a, b) { return (a.participant + a.date) < (b.participant + b.date) ? -1 : 1; })
        .forEach(function (d) { groups.push({ title: d.participant + " · " + DOW_SHORT[DOW.indexOf(d.jour_semaine)] + " " + ddmm(d.date), cats: dayCats(d) }); });
    }
    var LIM = 60, grid = el("div", { class: "multi" });
    var lg2 = el("div", { class: "legend", style: "flex-direction:row;flex-wrap:wrap;gap:12px;margin-bottom:12px" });
    CATS.filter(function (c) { return excl || !c.excl; }).forEach(function (c) {
      var it = el("div", { class: "it" }); var sw = el("span", { class: "sw" }); sw.style.background = c.color;
      it.appendChild(sw); it.appendChild(el("span", null, c.label)); lg2.appendChild(it);
    });
    out.appendChild(lg2);
    groups.slice(0, LIM).forEach(function (g, i) {
      var cell = el("div", { class: "cell" }); cell.appendChild(el("h4", null, g.title));
      var cv = el("canvas"); cell.appendChild(cv); grid.appendChild(cell);
      charts["rep" + (i + 1)] = pie(cv, g.cats, unit, excl, true);
    });
    out.appendChild(grid);
    if (groups.length > LIM) out.appendChild(el("p", { class: "note" }, "Seuls les " + LIM + " premiers sont affichés : affinez la sélection."));
  }

  // ------------------------------------------------------------------ variables
  function fillVarSelect(sel, def) {
    var themes = groupBy(VARS, function (v) { return v.theme; });
    themes.forEach(function (vs, th) {
      var og = el("optgroup", { label: th });
      vs.forEach(function (v) { var o = el("option", { value: v.k }, varLabel(v.k)); og.appendChild(o); });
      sel.appendChild(og);
    });
    if (def && VAR[def]) sel.value = def;
  }
  function statsTable(rows) {
    var t = el("table"); var h = el("tr");
    ["", "n", "Moyenne", "Écart-type", "IC 95 % de la moyenne", "Médiane", "Min", "Max"].forEach(function (x) { h.appendChild(el("th", null, x)); });
    t.appendChild(h);
    rows.forEach(function (r) {
      var s = r.s, tr = el("tr");
      [r.label, s.n, fmt(s.mean), fmt(s.sd), s.n > 1 ? fmt(s.lo) + " à " + fmt(s.hi) : "–", fmt(s.median), fmt(s.min), fmt(s.max)]
        .forEach(function (x) { tr.appendChild(el("td", null, String(x))); });
      t.appendChild(tr);
    });
    return t;
  }
  function renderVar(days) {
    destroy("var");
    var k = $("var-k").value, level = $("var-level").value, v = VAR[k] || {};
    $("var-def").textContent = v.def || "";
    var labels = [], vals = [], err = [], colors = [];
    if (level === "part") {
      groupBy(days, function (d) { return d.participant; }).forEach(function (ds, p) {
        var s = Stats.describe(ds.map(function (d) { return num(d[k]); }));
        labels.push(p); vals.push(s.mean); err.push(s.n > 1 ? [s.lo, s.hi] : null); colors.push(colorOf(p));
      });
      var order = labels.map(function (_, i) { return i; }).sort(function (a, b) { return labels[a] < labels[b] ? -1 : 1; });
      labels = order.map(function (i) { return labels[i]; }); vals = order.map(function (i) { return vals[i]; });
      err = order.map(function (i) { return err[i]; }); colors = order.map(function (i) { return colors[i]; });
    } else {
      days.slice().sort(function (a, b) { return (a.participant + a.date) < (b.participant + b.date) ? -1 : 1; }).forEach(function (d) {
        labels.push(d.participant + " " + ddmm(d.date)); vals.push(num(d[k])); err.push(null); colors.push(colorOf(d.participant));
      });
    }
    charts["var"] = new Chart($("var-chart"), {
      type: "bar",
      data: { labels: labels, datasets: [{ label: varLabel(k), data: vals, backgroundColor: colors, err: err, borderRadius: 3 }] },
      options: { responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: function (c) {
          var e = err[c.dataIndex]; return fmt(c.parsed.y) + (v.unit ? " " + v.unit : "") + (e ? " (IC 95 % " + fmt(e[0]) + " à " + fmt(e[1]) + ")" : ""); } } } },
        scales: { y: { beginAtZero: true, suggestedMax: yMaxFor(vals, err), title: { display: true, text: varLabel(k) } }, x: { ticks: { autoSkip: true, maxRotation: 60 } } } }
    });
    var pm = partMeans(days, [k]);
    var box = $("var-stats"); box.innerHTML = "";
    box.appendChild(statsTable([
      { label: "Participants (moyenne de leurs jours)", s: Stats.describe(pm.map(function (r) { return r[k]; })) },
      { label: "Jours", s: Stats.describe(days.map(function (d) { return num(d[k]); })) }
    ]));
    box.appendChild(el("p", { class: "note" }, level === "part"
      ? "Barres : moyenne des jours de chaque participant ; traits : IC 95 % entre ses jours (si au moins 2 jours)."
      : "Une barre par jour, couleur par participant."));
  }

  // ------------------------------------------------------------------ comparaisons
  function fillCmpBy() {
    var sel = $("cmp-by");
    sel.appendChild(el("option", { value: "dow" }, "jours de semaine / week-end (mêmes participants)"));
    D.groupements.forEach(function (g) { sel.appendChild(el("option", { value: "g:" + g }, "groupes de participants : " + g)); });
    if (!D.groupements.length) {
      var o = el("option", { value: "", disabled: "disabled" }, "groupes : ajoutez un fichier participants.csv"); sel.appendChild(o);
    }
  }
  function resultLine(label, r, unit, effLabel, eff, effLo, effHi) {
    var p = el("div");
    p.appendChild(el("p", { class: "result" }, label + " : " + (r.diff >= 0 ? "+" : "") + fmt(r.diff) + (unit ? " " + unit : "") +
      " (IC 95 % " + fmt(r.lo) + " à " + fmt(r.hi) + ")"));
    p.appendChild(el("p", null, effLabel + " = " + fmt(eff, 2) + " (IC 95 % " + fmt(effLo, 2) + " à " + fmt(effHi, 2) + ") · t(" + fmt(r.df, 1) + ") = " + fmt(r.t, 2) + " · p = " + fmtP(r.p)));
    if (r.p >= 0.05) p.appendChild(el("p", { class: "note" }, "p ≥ 0,05 : les données ne permettent pas de conclure à une différence ; l'IC 95 % reste compatible avec des différences allant de " + fmt(r.lo) + " à " + fmt(r.hi) + (unit ? " " + unit : "") + "."));
    return p;
  }
  function cmpChart(labels, stats, points) {
    destroy("cmp");
    var ds = [{ type: "bar", label: "Moyenne", data: stats.map(function (s) { return s.mean; }),
      err: stats.map(function (s) { return s.n > 1 ? [s.lo, s.hi] : null; }),
      backgroundColor: labels.map(function (_, i) { return PALETTE[i % PALETTE.length] + "55"; }),
      borderColor: labels.map(function (_, i) { return PALETTE[i % PALETTE.length]; }), borderWidth: 1.5 }];
    ds.push({ type: "scatter", label: "Participants", data: points, backgroundColor: "#1f2933", pointRadius: 3 });
    charts.cmp = new Chart($("cmp-chart"), {
      data: { labels: labels, datasets: ds },
      options: { responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: function (c) {
          if (c.dataset.type === "scatter") return c.raw.p + " : " + fmt(c.raw.y);
          var s = stats[c.dataIndex]; return "Moyenne " + fmt(s.mean) + " (IC 95 % " + fmt(s.lo) + " à " + fmt(s.hi) + ", n = " + s.n + ")"; } } } },
        scales: { x: { type: "category" }, y: { beginAtZero: true, suggestedMax: yMaxFor(
          stats.map(function (s) { return s.mean; }).concat(points.map(function (q) { return q.y; })),
          stats.map(function (s) { return s.n > 1 ? [s.lo, s.hi] : null; })) } } }
    });
  }
  function renderCmp(days) {
    var k = $("cmp-k").value, by = $("cmp-by").value, v = VAR[k] || {}, out = $("cmp-out");
    $("cmp-def").textContent = v.def || ""; out.innerHTML = ""; destroy("cmp");
    if (!by) { out.textContent = "Choisissez un critère de comparaison."; return; }
    if (by === "dow") {
      var a = [], b = [], pts = [], ids = [];
      groupBy(days, function (d) { return d.participant; }).forEach(function (ds, p) {
        var wk = ds.filter(function (d) { return DOW.indexOf(d.jour_semaine) < 5; }), we = ds.filter(function (d) { return DOW.indexOf(d.jour_semaine) >= 5; });
        if (!wk.length || !we.length) return;
        var x = meanOf(wk, k), y = meanOf(we, k); if (!isFinite(x) || !isFinite(y)) return;
        a.push(x); b.push(y); ids.push(p);
        pts.push({ x: "Semaine", y: x, p: p }); pts.push({ x: "Week-end", y: y, p: p });
      });
      if (a.length < 2) { out.textContent = "Il faut au moins 2 participants ayant des jours de semaine et de week-end dans la sélection."; return; }
      var sa = Stats.describe(a), sb = Stats.describe(b), r = Stats.paired(a, b);
      cmpChart(["Semaine", "Week-end"], [sa, sb], pts);
      out.appendChild(statsTable([{ label: "Semaine", s: sa }, { label: "Week-end", s: sb }]));
      out.appendChild(resultLine("Semaine − week-end (n = " + r.n + " participants)", r, v.unit, "dz", r.dz, r.dzlo, r.dzhi));
      return;
    }
    var g = by.slice(2), groups = new Map();
    partMeans(days, [k]).forEach(function (row) {
      var val = String((INFO[row.participant] || {})[g] || ""); if (!val || !isFinite(row[k])) return;
      if (!groups.has(val)) groups.set(val, []); groups.get(val).push(row);
    });
    var names = Array.from(groups.keys()).sort();
    if (names.length < 2) { out.textContent = "Il faut au moins 2 groupes renseignés dans la sélection."; return; }
    var st = names.map(function (n) { return Stats.describe(groups.get(n).map(function (r) { return r[k]; })); });
    var pts2 = []; names.forEach(function (n) { groups.get(n).forEach(function (r) { pts2.push({ x: n, y: r[k], p: r.participant }); }); });
    cmpChart(names, st, pts2);
    out.appendChild(statsTable(names.map(function (n, i) { return { label: g + " = " + n, s: st[i] }; })));
    for (var i = 0; i < names.length; i++) for (var j = i + 1; j < names.length; j++) {
      var w = Stats.welch(groups.get(names[i]).map(function (r) { return r[k]; }), groups.get(names[j]).map(function (r) { return r[k]; }));
      if (!w) { out.appendChild(el("p", { class: "note" }, names[i] + " / " + names[j] + " : au moins 2 participants par groupe nécessaires.")); continue; }
      out.appendChild(resultLine(names[i] + " − " + names[j] + " (n = " + w.n1 + " et " + w.n2 + ", test de Welch)", w, v.unit, "g de Hedges", w.g, w.glo, w.ghi));
    }
    if (names.length > 2) out.appendChild(el("p", { class: "note" }, "Plus de 2 groupes : comparaisons 2 à 2 sans correction pour comparaisons multiples."));
  }

  // ------------------------------------------------------------------ profil horaire
  function renderHor(days) {
    destroy("hor");
    var k = $("hor-k").value, mode = $("hor-mode").value;
    var keys = new Set(days.map(function (d) { return d.participant + "|" + d.date; }));
    var rows = D.horaire.filter(function (h) { return keys.has(h.participant + "|" + h.date) && num(h[k]) !== null; });
    if (!rows.length) { destroy("hor"); return; }
    var hours = Array.from(new Set(rows.map(function (r) { return r.heure; }))).sort(function (a, b) { return a - b; });
    var hmin = hours[0], hmax = hours[hours.length - 1], H = []; for (var h = hmin; h <= hmax; h++) H.push(h);
    var byPart = groupBy(rows, function (r) { return r.participant; });
    var perPart = []; byPart.forEach(function (rs, p) {
      var byH = groupBy(rs, function (r) { return r.heure; });
      perPart.push({ p: p, vals: H.map(function (h) { return byH.has(h) ? meanOf(byH.get(h), k) : null; }) });
    });
    var info = (D.horaire_vars || []).filter(function (x) { return x.k === k; })[0] || { label: k, unit: "" };
    var datasets;
    if (mode === "part") {
      datasets = perPart.map(function (pp) { return { label: pp.p, data: pp.vals, borderColor: colorOf(pp.p), backgroundColor: colorOf(pp.p), tension: 0.25, spanGaps: true }; });
    } else {
      var meanVals = H.map(function (_, i) { return Stats.mean(perPart.map(function (pp) { return pp.vals[i]; })); });
      var err = H.map(function (_, i) { var s = Stats.describe(perPart.map(function (pp) { return pp.vals[i]; })); return s.n > 1 ? [s.lo, s.hi] : null; });
      datasets = [{ type: "bar", label: info.label, data: meanVals, err: err, backgroundColor: "#2f6f4f99", borderColor: "#2f6f4f", borderWidth: 1 }];
    }
    charts.hor = new Chart($("hor-chart"), {
      type: mode === "part" ? "line" : "bar",
      data: { labels: H.map(function (h) { return h + " h"; }), datasets: datasets },
      options: { responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: mode === "part" } },
        scales: { y: { beginAtZero: true, suggestedMax: mode === "part" ? undefined : yMaxFor(datasets[0].data, datasets[0].err),
          title: { display: true, text: info.label + (info.unit ? " (" + info.unit + " par heure)" : "") } } } }
    });
  }

  // ------------------------------------------------------------------ tableau
  var MAIN_COLS = ["duree_port_min", "duree_sans_donnees_min", "pas_total", "enmo_moyen_mg", "temps_sedentaire_min", "temps_assis_min",
    "temps_debout_immobile_min", "temps_leger_min", "temps_mvpa_min", "mvpa_en_bouts_min", "plus_longue_periode_sed_min",
    "nb_interruptions_sedentarite", "cadence_pic_30min", "intensity_gradient", "M30_mg"];
  function tableData(days) {
    var all = $("tab-all").checked, level = $("tab-level").value;
    var cols = (all ? VARS.map(function (v) { return v.k; }) : MAIN_COLS.filter(function (k) { return VAR[k]; }));
    var head, rows;
    if (level === "day") {
      head = ["participant"].concat(D.groupements, ["date", "jour", "valide"], cols);
      rows = days.slice().sort(function (a, b) { return (a.participant + a.date) < (b.participant + b.date) ? -1 : 1; }).map(function (d) {
        var info = INFO[d.participant] || {};
        return [d.participant].concat(D.groupements.map(function (g) { return info[g] || ""; }), [d.date, d.jour_semaine, d.jour_valide ? "oui" : "non"], cols.map(function (k) { return num(d[k]); }));
      });
    } else {
      head = ["participant"].concat(D.groupements, ["nb_jours"], cols);
      rows = partMeans(days, cols).map(function (r) {
        var info = INFO[r.participant] || {};
        return [r.participant].concat(D.groupements.map(function (g) { return info[g] || ""; }), [r.nb_jours], cols.map(function (k) { return r[k]; }));
      });
    }
    return { head: head, rows: rows, cols: cols };
  }
  function renderTab(days) {
    var t = tableData(days), box = $("tab-out"); box.innerHTML = "";
    var tbl = el("table"), tr = el("tr");
    t.head.forEach(function (h) { var th = el("th", null, VAR[h] ? varLabel(h) : h); if (VAR[h]) th.title = VAR[h].def || h; tr.appendChild(th); });
    tbl.appendChild(tr);
    t.rows.forEach(function (r) { var tr2 = el("tr"); r.forEach(function (x) { tr2.appendChild(el("td", null, typeof x === "number" ? fmt(x) : (x === null ? "–" : String(x)))); }); tbl.appendChild(tr2); });
    box.appendChild(tbl);
  }
  function downloadCsv() {
    var t = tableData(selectedDays());
    var esc = function (x) { if (x === null || x === undefined) return ""; if (typeof x === "number") return String(x).replace(".", ","); var s = String(x); return /[;"\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
    var lines = [t.head.join(";")].concat(t.rows.map(function (r) { return r.map(esc).join(";"); }));
    var blob = new Blob(["﻿" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" });
    var a = el("a"); a.href = URL.createObjectURL(blob);
    a.download = "acceleroap_" + ($("tab-level").value === "day" ? "jours" : "participants") + ".csv";
    document.body.appendChild(a); a.click(); a.remove();
  }

  // ------------------------------------------------------------------ rendu
  function activeTab() { var b = document.querySelector(".tabs button.on"); return b ? b.dataset.tab : "rep"; }
  function render() {
    var days = selectedDays();
    var nP = new Set(days.map(function (d) { return d.participant; })).size;
    var excluded = DAYS.filter(function (d) { return partAllowed(d.participant) && d.jour_valide === false; }).length;
    $("f-count").textContent = nP + " participant(s) · " + days.length + " jour(s) sélectionné(s)" + (state.valid && excluded ? " · " + excluded + " jour(s) non valide(s) exclu(s)" : "");
    var t = activeTab();
    if (t === "rep") renderRep(days); else if (t === "var") renderVar(days);
    else if (t === "cmp") renderCmp(days); else if (t === "hor") renderHor(days); else renderTab(days);
  }

  function init() {
    buildSidebar();
    fillVarSelect($("var-k"), "temps_mvpa_min");
    fillVarSelect($("cmp-k"), "temps_mvpa_min");
    fillCmpBy();
    (D.horaire_vars || []).forEach(function (v) { $("hor-k").appendChild(el("option", { value: v.k }, v.label + (v.unit ? " (" + v.unit + ")" : ""))); });
    document.querySelectorAll(".tabs button").forEach(function (b) {
      b.addEventListener("click", function () {
        document.querySelectorAll(".tabs button").forEach(function (x) { x.classList.toggle("on", x === b); });
        document.querySelectorAll(".panel").forEach(function (p) { p.classList.toggle("on", p.id === "p-" + b.dataset.tab); });
        render();
      });
    });
    ["rep-mode", "rep-unit", "rep-excl", "rep-weight", "var-k", "var-level", "cmp-k", "cmp-by", "hor-k", "hor-mode", "tab-level", "tab-all"]
      .forEach(function (id) { $(id).addEventListener("change", render); });
    $("tab-csv").addEventListener("click", downloadCsv);
    if (!DAYS.length) { document.querySelector("main").innerHTML = "<p>Aucune donnée analysée.</p>"; return; }
    render();
  }
  init();
})();
