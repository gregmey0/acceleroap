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
  var PALETTE = ["#007769", "#4954A6", "#c05a2b", "#7a4f9a", "#b8860b", "#2a8c8c", "#a83b5b", "#5c6b2f",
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
  var WEEKS = Array.from(new Set(DAYS.map(function (d) { return d.semaine_etude; }).filter(function (w) { return w !== null && w !== undefined; }))).sort(function (a, b) { return a - b; });
  var state = { parts: new Set(PARTS), groups: {}, valid: true, dows: new Set([0, 1, 2, 3, 4, 5, 6]), from: "", to: "", weeks: new Set(WEEKS) };
  function weekLabel(w) { return w <= 0 ? "avant inclusion (" + w + ")" : "S" + w; }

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
  function pTxt(p) { return isFinite(p) && p < 0.001 ? "p < 0,001" : "p = " + fmtP(p); }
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
  Chart.defaults.color = "#161b42";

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
      if (WEEKS.length && d.semaine_etude !== null && d.semaine_etude !== undefined && !state.weeks.has(d.semaine_etude)) return false;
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
    const limit=$("wearLimit"), initial=D.minimumPort ?? 240;
    function wear(v) {
      if(!Number.isInteger(v)||v<1||v>1440){
        $("wearStatus").textContent="Saisir 1 à 1 440 min. Seuil précédent conservé.";return;
      }
      limit.value=v;
      DAYS.forEach(d=>{d.jour_valide=d.duree_port_min>=v;});
      state.valid=$("f-valid").checked=true;
      $("wearStatus").textContent="Seuil actif : "+v+" min. Excel initial : "+initial+" min.";
      render();
    }
    limit.value=initial;
    $("resetWear").textContent=initial+" min";
    limit.oninput=()=>wear(Number(limit.value));
    $("quickWear").onclick=()=>wear(1);
    $("resetWear").onclick=()=>wear(initial);
    $("f-valid").addEventListener("change", function (e) { state.valid = e.target.checked; render(); });
    var dates = DAYS.map(function (d) { return d.date; }).sort();
    if (dates.length) { $("f-from").min = $("f-to").min = dates[0]; $("f-from").max = $("f-to").max = dates[dates.length - 1]; }
    if (WEEKS.length > 1) {
      var wbox = $("f-weeks"); wbox.appendChild(el("h2", null, "Semaines d'étude"));
      var wl = el("div", { class: "days" });
      WEEKS.forEach(function (w) {
        var l = el("label", { class: "chk" }); var c = el("input", { type: "checkbox" }); c.checked = true;
        c.addEventListener("change", function () { if (c.checked) state.weeks.add(w); else state.weeks.delete(w); render(); });
        l.appendChild(c); l.appendChild(document.createTextNode(weekLabel(w))); wl.appendChild(l);
      });
      wbox.appendChild(wl);
    }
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
    var dayKeys = level === "day" ? days.slice().sort(function (a, b) { return (a.participant + a.date) < (b.participant + b.date) ? -1 : 1; }) : null;
    charts["var"] = new Chart($("var-chart"), {
      type: "bar",
      data: { labels: labels, datasets: [{ label: varLabel(k), data: vals, backgroundColor: colors, err: err, borderRadius: 3 }] },
      options: { responsive: true, maintainAspectRatio: false, animation: false,
        onClick: function (evt, els) { if (dayKeys && els.length) { var d = dayKeys[els[0].index]; openDay(d.participant, d.date); } },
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
    D.groupements.forEach(function (g) {
      sel.appendChild(el("option", { value: "g:" + g }, "groupes de participants : " + g));
      sel.appendChild(el("option", { value: "all:" + g }, "groupes : " + g + " — toutes les variables"));
    });
    if (!D.groupements.length) {
      var o = el("option", { value: "", disabled: "disabled" }, "groupes : ajoutez un fichier participants.csv"); sel.appendChild(o);
    }
  }
  function resultLine(label, r, unit, effLabel, eff, effLo, effHi) {
    var p = el("div");
    p.appendChild(el("p", { class: "result" }, label + " : " + (r.diff >= 0 ? "+" : "") + fmt(r.diff) + (unit ? " " + unit : "") +
      " (IC 95 % " + fmt(r.lo) + " à " + fmt(r.hi) + ")"));
    p.appendChild(el("p", null, effLabel + " = " + fmt(eff, 2) + " (IC 95 % " + fmt(effLo, 2) + " à " + fmt(effHi, 2) + ") · t(" + fmt(r.df, 1) + ") = " + fmt(r.t, 2) + " · " + pTxt(r.p)));
    if (r.p >= 0.05) p.appendChild(el("p", { class: "note" }, "p ≥ 0,05 : les données ne permettent pas de conclure à une différence ; l'IC 95 % reste compatible avec des différences allant de " + fmt(r.lo) + " à " + fmt(r.hi) + (unit ? " " + unit : "") + "."));
    return p;
  }
  function cmpChart(labels, stats, points) {
    destroy("cmp");
    var ds = [{ type: "bar", label: "Moyenne", data: stats.map(function (s) { return s.mean; }),
      err: stats.map(function (s) { return s.n > 1 ? [s.lo, s.hi] : null; }),
      backgroundColor: labels.map(function (_, i) { return PALETTE[i % PALETTE.length] + "55"; }),
      borderColor: labels.map(function (_, i) { return PALETTE[i % PALETTE.length]; }), borderWidth: 1.5 }];
    ds.push({ type: "scatter", label: "Participants", data: points, backgroundColor: "#161b42", pointRadius: 3 });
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
    var all = by.indexOf("all:") === 0;
    $("cmp-chart").parentElement.style.display = all ? "none" : "";
    $("cmp-out").parentElement.classList.toggle("single", all);
    $("cmp-k").parentElement.style.display = all ? "none" : "";
    $("cmp-def").style.display = all ? "none" : "";
    if (!by) { out.textContent = "Choisissez un critère de comparaison."; return; }
    if (all) { renderAllVars(days, by.slice(4), out); return; }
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

  function groupsOf(g) {
    var m = new Map();
    PARTS.forEach(function (p) { var v = String((INFO[p] || {})[g] || ""); if (v) { if (!m.has(v)) m.set(v, []); m.get(v).push(p); } });
    return m;
  }
  function renderAllVars(days, g, out) {
    var keys = VARS.map(function (v) { return v.k; });
    var pm = partMeans(days, keys), byP = {}; pm.forEach(function (r) { byP[r.participant] = r; });
    var gm = groupsOf(g), names = Array.from(gm.keys()).sort().filter(function (n) { return gm.get(n).some(function (p) { return byP[p]; }); });
    if (names.length < 2) { out.textContent = "Il faut au moins 2 groupes renseignés dans la sélection."; return; }
    var vals = function (n, k) { return gm.get(n).filter(function (p) { return byP[p]; }).map(function (p) { return byP[p][k]; }); };
    var tbl = el("table"), h = el("tr");
    var heads = ["Variable"].concat(names.map(function (n) { return n + " : moyenne (ET), n"; }));
    if (names.length === 2) heads = heads.concat([names[0] + " − " + names[1] + " [IC 95 %]", "g de Hedges [IC 95 %]", "p"]);
    heads.forEach(function (x) { h.appendChild(el("th", null, x)); }); tbl.appendChild(h);
    var lastTheme = null;
    VARS.forEach(function (v) {
      if (v.theme !== lastTheme) { var trh = el("tr"); var th = el("td", { class: "strong", colspan: String(heads.length) }, v.theme); trh.appendChild(th); tbl.appendChild(trh); lastTheme = v.theme; }
      var tr = el("tr"); tr.appendChild(el("td", null, varLabel(v.k)));
      names.forEach(function (n) { var s = Stats.describe(vals(n, v.k)); tr.appendChild(el("td", null, s.n ? fmt(s.mean) + " (" + fmt(s.sd) + "), " + s.n : "–")); });
      if (names.length === 2) {
        var w = Stats.welch(vals(names[0], v.k), vals(names[1], v.k));
        if (w) {
          var strong = w.glo > 0 || w.ghi < 0;
          tr.appendChild(el("td", null, (w.diff >= 0 ? "+" : "") + fmt(w.diff) + " [" + fmt(w.lo) + " ; " + fmt(w.hi) + "]"));
          tr.appendChild(el("td", strong ? { class: "strong" } : null, fmt(w.g, 2) + " [" + fmt(w.glo, 2) + " ; " + fmt(w.ghi, 2) + "]"));
          tr.appendChild(el("td", null, fmtP(w.p)));
        } else { ["–", "–", "–"].forEach(function (x) { tr.appendChild(el("td", null, x)); }); }
      }
      tbl.appendChild(tr);
    });
    var wrap = el("div", { class: "tablewrap" }); wrap.appendChild(tbl); out.appendChild(wrap);
    out.appendChild(el("p", { class: "note" }, "Une ligne par variable ; chaque participant compte une fois (moyenne de ses jours sélectionnés). En gras : IC 95 % du g qui exclut 0. " +
      "Avec autant de variables, certaines différences sortent par hasard : ces résultats sont exploratoires, seul le critère principal fixé à l'avance permet de conclure."));
  }

  // ------------------------------------------------------------------ journée
  var DAYCOL = { 0: "#8fa8c8", 1: "#f2c14e", 2: "#f08a4b", 3: "#c0392b", 4: "#d9d9d9", 5: "#9e9e9e", 6: "#ececec" };
  var decoded = {};
  function decodeDay(key) {
    if (decoded[key]) return decoded[key];
    var enc = (D.minutes || {})[key]; if (!enc) return null;
    var bin = atob(enc.b), n = enc.n, b = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) b[i] = bin.charCodeAt(i);
    var r = { s: enc.s, n: n, enmo: new Array(n), code: b.subarray(2 * n, 3 * n), post: b.subarray(3 * n, 4 * n), steps: b.subarray(4 * n, 5 * n) };
    for (i = 0; i < n; i++) r.enmo[i] = b[2 * i] | (b[2 * i + 1] << 8);
    decoded[key] = r; return r;
  }
  function hhmm(m) { return String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0"); }
  var jouState = { p: null, d: null };
  function openDay(p, d) { jouState.p = p; jouState.d = d; switchTab("jou"); }
  function fillDaySelectors(days) {
    var ps = Array.from(new Set(days.map(function (d) { return d.participant; }))).sort();
    if (!ps.length) return [];
    if (ps.indexOf(jouState.p) < 0) jouState.p = ps[0];
    var selP = $("jou-p"); selP.innerHTML = ""; ps.forEach(function (p) { selP.appendChild(el("option", { value: p }, p)); }); selP.value = jouState.p;
    var ds = days.filter(function (d) { return d.participant === jouState.p; }).sort(function (a, b) { return a.date < b.date ? -1 : 1; });
    if (!ds.some(function (d) { return d.date === jouState.d; })) jouState.d = ds.length ? ds[0].date : null;
    var selD = $("jou-d"); selD.innerHTML = "";
    ds.forEach(function (d) { selD.appendChild(el("option", { value: d.date }, d.jour_semaine + " " + ddmm(d.date) + "/" + d.date.slice(0, 4) + (d.jour_valide === false ? " (non valide)" : ""))); });
    selD.value = jouState.d;
    return ds;
  }
  function renderJou(days) {
    var ds = fillDaySelectors(days);
    var cv = $("jou-canvas"), sum = $("jou-sum"), leg = $("jou-leg");
    if (!leg.childNodes.length) {
      [["sédentaire", DAYCOL[0]], ["léger", DAYCOL[1]], ["modéré", DAYCOL[2]], ["vigoureux", DAYCOL[3]], ["non porté", DAYCOL[4]], ["téléphone posé", DAYCOL[5]],
        ["assis", "#4f5d75"], ["debout immobile", "#b8a9d9"], ["en mouvement", "#7fb77e"], ["aucune donnée", "#ffffff"]].forEach(function (x) {
        var it = el("div", { class: "it" }); var sw = el("span", { class: "sw" }); sw.style.background = x[1];
        it.appendChild(sw); it.appendChild(el("span", null, x[0])); leg.appendChild(it);
      });
    }
    var d = ds.filter(function (x) { return x.date === jouState.d; })[0];
    var ctx = cv.getContext("2d");
    if (!d) { sum.textContent = "Aucun jour sélectionné."; ctx.clearRect(0, 0, cv.width, cv.height); return; }
    var assis = num(d.temps_sed_assis_min), debout = num(d.temps_debout_immobile_min);
    sum.textContent = d.participant + " · " + d.jour_semaine + " " + ddmm(d.date) + (d.debut ? " · " + d.debut + "–" + (d.fin || "") : "") +
      " · porté " + hm(num(d.duree_port_min)) + (num(d.duree_sans_donnees_min) ? " · sans données " + hm(num(d.duree_sans_donnees_min)) : "") +
      " · sédentaire " + hm(num(d.temps_sedentaire_min)) + (assis !== null ? " (assis " + hm(assis) + ", debout immobile " + hm(debout) + ")" : "") +
      " · léger " + hm(num(d.temps_leger_min)) + " · MVPA " + hm(num(d.temps_mvpa_min)) + " · " + fmt(num(d.pas_total), 0) + " pas";
    var m = decodeDay(d.participant + "|" + d.date);
    var dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = 440;
    cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    if (!m) { ctx.fillStyle = "#66727f"; ctx.font = "13px system-ui"; ctx.fillText("Pas de données minute par minute pour ce jour (relancez l'analyse avec la dernière version de l'outil).", 10, 30); return; }
    var L = 78, R = 12, T = 6, pw = W - L - R, bw = pw / m.n;
    var hasPost = false; for (var i = 0; i < m.n; i++) if (m.post[i] !== 255) { hasPost = true; break; }
    var yR1 = T, yR2 = T + 22, y0 = T + (hasPost ? 48 : 26), hE = 230, y1 = y0 + hE + 18, hS = 100;
    var emax = 100; var srt = Array.prototype.slice.call(m.enmo).sort(function (a, b) { return a - b; });
    var top = srt[Math.floor(srt.length * 0.995)] || 100;
    emax = top > 200 ? Math.ceil(top / 100) * 100 : Math.max(100, Math.ceil(top / 50) * 50);
    var smax = Math.max(60, Math.ceil(Math.max.apply(null, Array.prototype.slice.call(m.steps)) / 20) * 20);
    ctx.font = "11px system-ui"; ctx.fillStyle = "#161b42"; ctx.textBaseline = "middle";
    ctx.fillText("intensité", 4, yR1 + 8); if (hasPost) ctx.fillText("posture", 4, yR2 + 8);
    // grilles et axes
    ctx.strokeStyle = "#e3e6ea"; ctx.lineWidth = 1; ctx.textAlign = "right";
    for (var k = 0; k <= 4; k++) { var yy = y0 + hE - hE * k / 4; ctx.beginPath(); ctx.moveTo(L, yy); ctx.lineTo(W - R, yy); ctx.stroke(); ctx.fillText(fmt(emax * k / 4, 0), L - 6, yy); }
    for (k = 0; k <= 2; k++) { yy = y1 + hS - hS * k / 2; ctx.beginPath(); ctx.moveTo(L, yy); ctx.lineTo(W - R, yy); ctx.stroke(); ctx.fillText(fmt(smax * k / 2, 0), L - 6, yy); }
    ctx.save(); ctx.translate(14, y0 + hE / 2); ctx.rotate(-Math.PI / 2); ctx.textAlign = "center"; ctx.fillText("ENMO (mg)", 0, 0); ctx.restore();
    ctx.save(); ctx.translate(14, y1 + hS / 2); ctx.rotate(-Math.PI / 2); ctx.textAlign = "center"; ctx.fillText("pas/min", 0, 0); ctx.restore();
    for (i = 0; i < m.n; i++) {
      var x = L + i * bw, c = m.code[i], w = Math.max(bw, 1);
      if (c !== 255) { ctx.fillStyle = DAYCOL[c]; ctx.fillRect(x, yR1, w, 16); }
      if (hasPost && m.post[i] !== 255) { ctx.fillStyle = m.post[i] === 1 ? "#4f5d75" : (c === 0 ? "#b8a9d9" : "#7fb77e"); ctx.fillRect(x, yR2, w, 16); }
      if (c !== 255 && m.enmo[i] > 0) { var hh = Math.min(hE, hE * m.enmo[i] / emax); ctx.fillStyle = c === 6 ? "#cccccc" : DAYCOL[c]; ctx.fillRect(x, y0 + hE - hh, w, hh); }
      if (m.steps[i] > 0) { var hs = hS * m.steps[i] / smax; ctx.fillStyle = "#007769"; ctx.fillRect(x, y1 + hS - hs, w, hs); }
    }
    // seuils
    var th = D.seuils || {}; ctx.setLineDash([4, 3]); ctx.strokeStyle = "#66727f"; ctx.textAlign = "left";
    [["léger", th.leger], ["modéré", th.modere]].forEach(function (s) {
      if (!s[1] || s[1] > emax) return; var yy2 = y0 + hE - hE * s[1] / emax;
      ctx.beginPath(); ctx.moveTo(L, yy2); ctx.lineTo(W - R, yy2); ctx.stroke(); ctx.fillStyle = "#66727f"; ctx.fillText(s[0] + " " + fmt(s[1], 1) + " mg", L + 4, yy2 - 7);
    });
    ctx.setLineDash([]);
    // heures
    ctx.fillStyle = "#161b42"; ctx.textAlign = "center"; var step = m.n > 720 ? 120 : 60;
    for (var mm = Math.ceil(m.s / step) * step; mm <= m.s + m.n; mm += step) {
      var xx = L + (mm - m.s) * bw; ctx.strokeStyle = "#c9ced4"; ctx.beginPath(); ctx.moveTo(xx, y1 + hS); ctx.lineTo(xx, y1 + hS + 4); ctx.stroke();
      ctx.fillText(Math.floor(mm / 60) + " h", xx, y1 + hS + 12);
    }
    cv._day = { m: m, L: L, bw: bw, H: H };
  }
  function dayTip(e) {
    var cv = $("jou-canvas"), tip = $("jou-tip"), g = cv._day; if (!g) return;
    var r = cv.getBoundingClientRect(), x = e.clientX - r.left, i = Math.floor((x - g.L) / g.bw);
    if (i < 0 || i >= g.m.n) { tip.style.display = "none"; return; }
    var c = g.m.code[i], names = { 0: "sédentaire", 1: "léger", 2: "modéré", 3: "vigoureux", 4: "non porté", 5: "téléphone posé", 6: "minute incomplète", 255: "aucune donnée" };
    var post = g.m.post[i] === 1 ? " · assis" : g.m.post[i] === 0 ? (c === 0 ? " · debout immobile" : " · debout / en mouvement") : "";
    tip.textContent = hhmm(g.m.s + i) + " · " + names[c] + post + (c !== 255 ? " · ENMO " + g.m.enmo[i] + " mg" : "") + " · " + g.m.steps[i] + " pas";
    tip.style.display = "block"; tip.style.left = Math.min(x + 12, r.width - 260) + "px"; tip.style.top = (e.clientY - r.top + 12) + "px";
  }

  // ------------------------------------------------------------------ semaines
  function partWeekMeans(days, k) {
    var m = new Map();
    days.forEach(function (d) {
      var w = d.semaine_etude, v = num(d[k]); if (w === null || w === undefined || v === null) return;
      var key = d.participant + "|" + w; if (!m.has(key)) m.set(key, { p: d.participant, w: w, vals: [] }); m.get(key).vals.push(v);
    });
    var out = []; m.forEach(function (o) { out.push({ p: o.p, w: o.w, v: Stats.mean(o.vals), n: o.vals.length }); });
    return out;
  }
  function fillWeekSelectors(days) {
    var ws = Array.from(new Set(days.map(function (d) { return d.semaine_etude; }).filter(function (w) { return w !== null && w !== undefined; }))).sort(function (a, b) { return a - b; });
    ["sem-a", "sem-b"].forEach(function (id, j) {
      var sel = $(id), cur = sel.value; sel.innerHTML = "";
      ws.forEach(function (w) { sel.appendChild(el("option", { value: String(w) }, weekLabel(w))); });
      if (ws.map(String).indexOf(cur) >= 0) sel.value = cur; else if (ws.length) sel.value = String(j === 0 ? (ws.filter(function (w) { return w >= 1; })[0] || ws[0]) : ws[ws.length - 1]);
    });
    return ws;
  }
  function renderSem(days) {
    destroy("sem");
    var k = $("sem-k").value, g = $("sem-g").value, v = VAR[k] || {};
    $("sem-def").textContent = v.def || "";
    var tb = $("sem-table"), out = $("sem-out"); tb.innerHTML = ""; out.innerHTML = "";
    var ws = fillWeekSelectors(days);
    if (!ws.length) { out.textContent = "Aucune semaine d'étude dans la sélection."; return; }
    var pw = partWeekMeans(days, k);
    var gm = g ? groupsOf(g) : new Map([["Ensemble", PARTS.slice()]]);
    var names = Array.from(gm.keys()).sort().filter(function (n) { var s = new Set(gm.get(n)); return pw.some(function (r) { return s.has(r.p); }); });
    var cell = function (n, w) { var s = new Set(gm.get(n)); return pw.filter(function (r) { return r.w === w && s.has(r.p); }); };
    var datasets = names.map(function (n, i) {
      var st = ws.map(function (w) { return Stats.describe(cell(n, w).map(function (r) { return r.v; })); });
      return { label: n, data: st.map(function (s) { return s.n ? s.mean : null; }), err: st.map(function (s) { return s.n > 1 ? [s.lo, s.hi] : null; }),
        borderColor: PALETTE[i % PALETTE.length], backgroundColor: PALETTE[i % PALETTE.length], tension: 0.2, spanGaps: true, _st: st };
    });
    var allv = [], alle = []; datasets.forEach(function (ds) { allv = allv.concat(ds.data); alle = alle.concat(ds.err); });
    charts.sem = new Chart($("sem-chart"), {
      type: "line", data: { labels: ws.map(weekLabel), datasets: datasets },
      options: { responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { tooltip: { callbacks: { label: function (c) { var s = c.dataset._st[c.dataIndex];
          return c.dataset.label + " : " + fmt(s.mean) + (s.n > 1 ? " (IC 95 % " + fmt(s.lo) + " à " + fmt(s.hi) + ")" : "") + ", n = " + s.n; } } } },
        scales: { y: { beginAtZero: true, suggestedMax: yMaxFor(allv, alle), title: { display: true, text: varLabel(k) } } } }
    });
    // tableau groupes × semaines
    var tbl = el("table"), h = el("tr"); h.appendChild(el("th", null, "Groupe"));
    ws.forEach(function (w) { h.appendChild(el("th", null, weekLabel(w))); }); tbl.appendChild(h);
    datasets.forEach(function (ds) {
      var tr = el("tr"); tr.appendChild(el("td", null, ds.label));
      ds._st.forEach(function (s) { tr.appendChild(el("td", null, s.n ? fmt(s.mean) + " (n = " + s.n + ")" : "–")); }); tbl.appendChild(tr);
    });
    var wrap = el("div", { class: "tablewrap" }); wrap.appendChild(tbl); tb.appendChild(wrap);
    // comparaisons référence / comparaison
    var a = Number($("sem-a").value), b = Number($("sem-b").value);
    if (a === b) { out.appendChild(el("p", { class: "note" }, "Choisissez deux semaines différentes pour comparer.")); return; }
    var val = function (p, w) { var r = pw.filter(function (x) { return x.p === p && x.w === w; })[0]; return r ? r.v : null; };
    var change = {};
    names.forEach(function (n) {
      var xs = [], ys = [];
      gm.get(n).forEach(function (p) { var x = val(p, a), y = val(p, b); if (x !== null && y !== null && isFinite(x) && isFinite(y)) { xs.push(x); ys.push(y); } });
      change[n] = { xs: xs, ys: ys };
      var r = Stats.paired(ys, xs);
      out.appendChild(r ? resultLine(n + " : " + weekLabel(b) + " − " + weekLabel(a) + " (n = " + r.n + ", apparié)", r, v.unit, "dz", r.dz, r.dzlo, r.dzhi)
        : el("p", { class: "note" }, n + " : au moins 2 participants mesurés en " + weekLabel(a) + " et " + weekLabel(b) + " nécessaires."));
    });
    if (names.length === 2) {
      var A = change[names[0]], B = change[names[1]];
      var dA = A.ys.map(function (y, i) { return y - A.xs[i]; }), dB = B.ys.map(function (y, i) { return y - B.xs[i]; });
      var w = Stats.welch(dA, dB);
      if (w) out.appendChild(resultLine("Évolution " + names[0] + " − évolution " + names[1] + " (n = " + w.n1 + " et " + w.n2 + ", Welch)", w, v.unit, "g de Hedges", w.g, w.glo, w.ghi));
      var y = A.ys.concat(B.ys), x = A.xs.concat(B.xs), gg = A.ys.map(function () { return 1; }).concat(B.ys.map(function () { return 0; }));
      var anc = Stats.ancova(y, gg, x);
      if (anc) {
        var sdRef = Math.sqrt(((A.xs.length - 1) * Math.pow(Stats.sd(A.xs), 2) + (B.xs.length - 1) * Math.pow(Stats.sd(B.xs), 2)) / (A.xs.length + B.xs.length - 2));
        var box = el("div", { class: "card", style: "background:#f7faf8;margin-top:10px" });
        box.appendChild(el("p", { class: "result" }, "Effet ajusté (résultat principal) : " + names[0] + " − " + names[1] + " en " + weekLabel(b) + ", ajusté sur " + weekLabel(a) + " = " +
          (anc.diff >= 0 ? "+" : "") + fmt(anc.diff) + (v.unit ? " " + v.unit : "") + " (IC 95 % " + fmt(anc.lo) + " à " + fmt(anc.hi) + ")"));
        box.appendChild(el("p", null, "Différence standardisée ≈ " + fmt(anc.diff / sdRef, 2) + " (IC 95 % " + fmt(anc.lo / sdRef, 2) + " à " + fmt(anc.hi / sdRef, 2) + ", rapportée à l'écart-type de " + weekLabel(a) + ") · t(" + anc.df + ") = " + fmt(anc.t, 2) + " · " + pTxt(anc.p) + " · n = " + anc.n));
        if (anc.p >= 0.05) box.appendChild(el("p", { class: "note" }, "p ≥ 0,05 : pas de différence démontrée ; l'IC 95 % reste compatible avec des effets allant de " + fmt(anc.lo) + " à " + fmt(anc.hi) + (v.unit ? " " + v.unit : "") + "."));
        out.appendChild(box);
      }
    } else if (names.length > 2) {
      out.appendChild(el("p", { class: "note" }, "Plus de 2 groupes : l'effet ajusté n'est calculé que pour 2 groupes. Filtrez les groupes dans la barre de gauche."));
    }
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
      datasets = [{ type: "bar", label: info.label, data: meanVals, err: err, backgroundColor: "#00776999", borderColor: "#007769", borderWidth: 1 }];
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
    } else if (level === "pw") {
      head = ["participant"].concat(D.groupements, ["semaine", "nb_jours"], cols);
      rows = [];
      groupBy(days.filter(function (d) { return d.semaine_etude !== null && d.semaine_etude !== undefined; }), function (d) { return d.participant + "|" + d.semaine_etude; })
        .forEach(function (ds) {
          var d0 = ds[0], info = INFO[d0.participant] || {};
          rows.push([d0.participant].concat(D.groupements.map(function (g) { return info[g] || ""; }), [d0.semaine_etude, ds.length], cols.map(function (k) { return meanOf(ds, k); })));
        });
      rows.sort(function (x, y) { return x[0] < y[0] ? -1 : x[0] > y[0] ? 1 : x[D.groupements.length + 1] - y[D.groupements.length + 1]; });
    } else {
      head = ["participant"].concat(D.groupements, ["nb_jours"], cols);
      rows = partMeans(days, cols).map(function (r) {
        var info = INFO[r.participant] || {};
        return [r.participant].concat(D.groupements.map(function (g) { return info[g] || ""; }), [r.nb_jours], cols.map(function (k) { return r[k]; }));
      });
    }
    return { head: head, rows: rows, cols: cols };
  }
  function stepDay(dir) {
    var days = selectedDays().filter(function (d) { return d.participant === jouState.p; }).sort(function (a, b) { return a.date < b.date ? -1 : 1; });
    var i = days.map(function (d) { return d.date; }).indexOf(jouState.d) + dir;
    if (i >= 0 && i < days.length) { jouState.d = days[i].date; render(); }
  }
  function renderTab(days) {
    var t = tableData(days), box = $("tab-out"); box.innerHTML = "";
    var tbl = el("table"), tr = el("tr");
    t.head.forEach(function (h) { var th = el("th", null, VAR[h] ? varLabel(h) : h); if (VAR[h]) th.title = VAR[h].def || h; tr.appendChild(th); });
    tbl.appendChild(tr);
    var isDay = $("tab-level").value === "day", di = t.head.indexOf("date");
    t.rows.forEach(function (r) {
      var tr2 = el("tr", isDay ? { class: "clickable", title: "Ouvrir la journée" } : null);
      r.forEach(function (x) { tr2.appendChild(el("td", null, typeof x === "number" ? fmt(x) : (x === null ? "–" : String(x)))); });
      if (isDay) tr2.addEventListener("click", function () { openDay(r[0], r[di]); });
      tbl.appendChild(tr2);
    });
    box.appendChild(tbl);
  }
  function downloadCsv() {
    var t = tableData(selectedDays());
    var esc = function (x) { if (x === null || x === undefined) return ""; if (typeof x === "number") return String(x).replace(".", ","); var s = String(x); return /[;"\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
    var lines = [t.head.join(";")].concat(t.rows.map(function (r) { return r.map(esc).join(";"); }));
    var blob = new Blob(["﻿" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" });
    var a = el("a"); a.href = URL.createObjectURL(blob);
    a.download = "actipoche_" + ({ day: "jours", part: "participants", pw: "participants_semaines" })[$("tab-level").value] + ".csv";
    document.body.appendChild(a); a.click(); a.remove();
  }

  // ------------------------------------------------------------------ rendu
  function activeTab() { var b = document.querySelector(".tabs button.on"); return b ? b.dataset.tab : "rep"; }
  $("toggle").addEventListener("click", function(){
    var visible = $("filters").classList.toggle("visible");
    $("toggle").setAttribute("aria-expanded",String(visible));
  });
  function render() {
    var days = selectedDays();
    var nP = new Set(days.map(function (d) { return d.participant; })).size;
    var excluded = DAYS.filter(function (d) { return partAllowed(d.participant) && d.jour_valide === false; }).length;
    $("k-people").textContent = nP;
    $("k-days").textContent = days.length;
    var worn = days.map(function(d){return d.duree_port_min;}).filter(Number.isFinite);
    var avg = worn.length ? Math.round(worn.reduce(function(a,b){return a+b;},0)/worn.length) : null;
    $("k-wear").textContent = avg === null ? "—" : Math.floor(avg/60)+" h "+String(avg%60).padStart(2,"0");
    $("k-valid").textContent = days.length ? days.filter(function(d){return d.jour_valide;}).length+" / "+days.length : "—";
    $("f-count").textContent = nP + " participant(s) · " + days.length + " jour(s) sélectionné(s)" + (state.valid && excluded ? " · " + excluded + " jour(s) non valide(s) exclu(s)" : "");
    var t = activeTab();
    if (t === "rep") renderRep(days); else if (t === "jou") renderJou(days); else if (t === "var") renderVar(days);
    else if (t === "cmp") renderCmp(days); else if (t === "sem") renderSem(days); else if (t === "hor") renderHor(days); else renderTab(days);
  }

  function switchTab(name) {
    document.querySelectorAll(".tabs button").forEach(function (x) { x.classList.toggle("on", x.dataset.tab === name); });
    document.querySelectorAll(".panel").forEach(function (p) { p.classList.toggle("on", p.id === "p-" + name); });
    render();
  }

  function init() {
    buildSidebar();
    fillVarSelect($("var-k"), "temps_mvpa_min");
    fillVarSelect($("cmp-k"), "temps_mvpa_min");
    fillCmpBy();
    fillVarSelect($("sem-k"), D.groupements.length ? "pct_mvpa" : "temps_mvpa_min");
    $("sem-g").appendChild(el("option", { value: "" }, "ensemble des participants"));
    D.groupements.forEach(function (g) { $("sem-g").appendChild(el("option", { value: g }, g)); });
    if (D.groupements.length) $("sem-g").value = D.groupements[0];
    if (!WEEKS.length) document.querySelector("[data-tab=sem]").style.display = "none";
    $("jou-p").addEventListener("change", function (e) { jouState.p = e.target.value; jouState.d = null; render(); });
    $("jou-d").addEventListener("change", function (e) { jouState.d = e.target.value; render(); });
    $("jou-prev").addEventListener("click", function () { stepDay(-1); });
    $("jou-next").addEventListener("click", function () { stepDay(1); });
    $("jou-canvas").addEventListener("mousemove", dayTip);
    $("jou-canvas").addEventListener("mouseleave", function () { $("jou-tip").style.display = "none"; });
    window.addEventListener("resize", function () { if (activeTab() === "jou") render(); });
    (D.horaire_vars || []).forEach(function (v) { $("hor-k").appendChild(el("option", { value: v.k }, v.label + (v.unit ? " (" + v.unit + ")" : ""))); });
    document.querySelectorAll(".tabs button").forEach(function (b) {
      b.addEventListener("click", function () { switchTab(b.dataset.tab); });
    });
    ["rep-mode", "rep-unit", "rep-excl", "rep-weight", "var-k", "var-level", "cmp-k", "cmp-by", "sem-k", "sem-g", "sem-a", "sem-b", "hor-k", "hor-mode", "tab-level", "tab-all"]
      .forEach(function (id) { $(id).addEventListener("change", render); });
    $("tab-csv").addEventListener("click", downloadCsv);
    if (!DAYS.length) { document.querySelector("main").innerHTML = "<p>Aucune donnée analysée.</p>"; return; }
    render();
  }
  init();
})();

