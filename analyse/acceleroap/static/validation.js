/* Analyse comparative : téléphone et capteur de recherche portés en même temps (étude « Validation du
 * logiciel »). Les indicateurs sont calculés ici sur les minutes choisies, avec les mêmes règles que
 * accord.py ; tests/test_capteurs.py vérifie que les deux donnent les mêmes valeurs. */
var Validation = (function () {
  "use strict";
  function decode(e) {
    var bin = atob(e.b), n = e.n, b = new Uint8Array(bin.length), i; for (i = 0; i < bin.length; i++) b[i] = bin.charCodeAt(i);
    var u2 = function (o) { var r = new Float64Array(n); for (var j = 0; j < n; j++) r[j] = (b[o + 2 * j] | b[o + 2 * j + 1] << 8) / 10; return r; }, u1 = function (o) { return b.subarray(o, o + n); };
    return { participant: e.participant, date: e.date, s: e.s, n: n, lag: e.decalage_min, corr: e.correlation, emplacement: e.emplacement, seuils: e.seuils,
      tel: { enmo: u2(0), mad: u2(2 * n), pas: u1(8 * n), code: u1(9 * n) }, ref: { enmo: u2(4 * n), mad: u2(6 * n), pas: u1(10 * n), code: u1(11 * n) } };
  }
  function masks(d, mode, cuts) {
    var a = new Uint8Array(d.n), b = new Uint8Array(d.n), i;
    for (i = 0; i < d.n; i++) {
      var x = d.tel.code[i], y = d.ref.code[i];
      if (mode === "tout") { a[i] = x <= 3 ? 1 : 0; b[i] = y <= 3 ? 1 : 0; } else a[i] = b[i] = (mode === "enr" ? x <= 5 && y <= 5 : x <= 3 && y <= 3) ? 1 : 0;
    }
    (cuts || []).forEach(function (c) { for (var j = Math.max(0, c[0] - d.s); j <= c[1] - d.s && j < d.n; j++) a[j] = b[j] = 0; });
    return [a, b];
  }
  function classOf(x, th) { return x >= th.vigoureux ? 3 : x >= th.modere ? 2 : x >= th.leger ? 1 : 0; }
  function classes(q, th) { var c = new Uint8Array(q.code.length); for (var i = 0; i < c.length; i++) c[i] = q.code[i] <= 3 ? q.code[i] : classOf(q.enmo[i], th); return c; }
  function runs(n, f) { var out = [], a = -1; for (var i = 0; i <= n; i++) { var v = i < n && f(i); if (v && a < 0) a = i; else if (!v && a >= 0) { out.push([a, i]); a = -1; } } return out; }
  // périodes de MVPA : même règle que mvpa_bouts (classification.py)
  function bouts(act, ok, L, tol) {
    var n = act.length, on = new Uint8Array(n), total = 0, i, j; if (n < L || L <= 0) return 0;
    var ca = [0], cb = [0]; for (i = 0; i < n; i++) { ca.push(ca[i] + (act[i] && ok[i] ? 1 : 0)); cb.push(cb[i] + (ok[i] ? 0 : 1)); }
    for (i = 0; i + L <= n; i++) if (ca[i + L] - ca[i] >= tol * L && cb[i + L] === cb[i]) for (j = i; j < i + L; j++) on[j] = 1;
    runs(n, function (k) { return on[k]; }).forEach(function (r) { var a = r[0], b = r[1]; while (a < b && !(act[a] && ok[a])) a++; while (b > a && !(act[b - 1] && ok[b - 1])) b--; if (b - a >= L) total += b - a; });
    return total;
  }
  function indicators(q, m, th, r) {
    var n = 0, i, c = classes(q, th), N = m.length, t = [0, 0, 0, 0], pas = 0, en = 0, md = 0, mm = 0, cad = 0, list = []; for (i = 0; i < N; i++) if (m[i]) { n++; t[c[i]]++; pas += q.pas[i]; en += q.enmo[i]; md += q.mad[i]; if (q.mad[i] >= r.mad_modere) mm++; if (q.pas[i] >= r.cadence_modere) cad++; list.push(q.pas[i]); }
    var K = ["pas_total", "pas_par_heure_port", "cadence_pic_1min", "cadence_pic_30min", "cadence_temps_mvpa_min", "enmo_moyen_mg", "mad_moyen_mg", "temps_sedentaire_min", "temps_leger_min", "temps_modere_min", "temps_vigoureux_min", "temps_mvpa_min", "pct_sedentaire", "pct_leger", "pct_modere", "pct_vigoureux", "pct_mvpa", "mvpa_en_bouts_min", "mad_temps_mvpa_min", "nb_interruptions_sedentarite", "plus_longue_periode_sed_min", "nb_periodes_sed_longues", "temps_sed_longues_min"], o = {}; K.forEach(function (k) { o[k] = null; });
    if (!n) return o; list.sort(function (a, b) { return b - a; });
    o.pas_total = pas; o.pas_par_heure_port = pas * 60 / n; o.cadence_pic_1min = list[0]; if (n >= 30) o.cadence_pic_30min = list.slice(0, 30).reduce(function (a, b) { return a + b; }, 0) / 30; o.cadence_temps_mvpa_min = cad; o.enmo_moyen_mg = en / n; o.mad_moyen_mg = md / n;
    [["sedentaire", t[0]], ["leger", t[1]], ["modere", t[2]], ["vigoureux", t[3]], ["mvpa", t[2] + t[3]]].forEach(function (x) { o["temps_" + x[0] + "_min"] = x[1]; o["pct_" + x[0]] = 100 * x[1] / n; });
    var act = new Uint8Array(N); for (i = 0; i < N; i++) act[i] = c[i] >= 2 ? 1 : 0; o.mvpa_en_bouts_min = bouts(act, m, r.bout_min, r.bout_tolerance); o.mad_temps_mvpa_min = mm;
    var rr = runs(N, function (j) { return m[j] && c[j] === 0; }), lens = rr.map(function (x) { return x[1] - x[0]; }), lg = lens.filter(function (x) { return x >= r.sed_long_min; });
    o.nb_interruptions_sedentarite = rr.filter(function (x) { return x[1] < N && m[x[1]] && c[x[1]] !== 0; }).length; o.plus_longue_periode_sed_min = lens.length ? Math.max.apply(null, lens) : 0; o.nb_periodes_sed_longues = lg.length; o.temps_sed_longues_min = lg.reduce(function (a, b) { return a + b; }, 0);
    return o;
  }
  function compareDay(d, r, mode, cuts) {
    var m = masks(d, mode, cuts), n = 0, i; for (i = 0; i < d.n; i++) if (m[0][i] && m[1][i]) n++;
    return { minutes: n, tel: indicators(d.tel, m[0], d.seuils[0], r), ref: indicators(d.ref, m[1], d.seuils[1], r), masks: m };
  }
  // minute i, vue par la comparaison
  function why(d, i, m, mode, cuts) {
    var x = d.tel.code[i], y = d.ref.code[i], t = d.s + i;
    if ((cuts || []).some(function (c) { return t >= c[0] && t <= c[1]; })) return "Écartée : plage retirée à la main";
    if (m[0][i] && m[1][i]) return "Comparée"; if (mode === "tout" && (m[0][i] || m[1][i])) return "Comptée pour " + (m[0][i] ? "le téléphone" : "le capteur") + " seulement";
    if (x > 5 && y > 5) return "Aucun des deux n'enregistre"; if (y > 5) return "Écartée : seul le téléphone enregistre"; if (x > 5) return "Écartée : seul le capteur enregistre";
    return "Écartée : " + (x > 3 && y > 3 ? "ni l'un ni l'autre n'est porté" : x > 3 ? "téléphone " + (x === 5 ? "posé" : "non porté") : "capteur non porté");
  }
  function confusion(list) {
    var t = [0, 1, 2, 3].map(function () { return [0, 0, 0, 0]; });
    list.forEach(function (q) { var a = classes(q.d.tel, q.d.seuils[0]), b = classes(q.d.ref, q.d.seuils[1]), m = q.c.masks; for (var i = 0; i < a.length; i++) if (m[0][i] && m[1][i]) t[b[i]][a[i]]++; }); return t;
  }
  return { decode: decode, masks: masks, indicators: indicators, compareDay: compareDay, why: why, confusion: confusion };
})();
if (typeof module !== "undefined") module.exports = Validation;

if (typeof App !== "undefined") (function () {
  "use strict";
  var A = App, h = A.h, add = A.add, P = A.params, fmt = G.fmt, fu = G.fu, hm = G.hm, cache = new Map(), of = null;
  var MODES = [["port", "Portés en même temps"], ["enr", "Enregistrés en même temps"], ["tout", "Toute la journée de chacun"]];
  var EXPL = { port: "Seules les minutes portées sur les deux appareils à la fois comptent. Le temps où un seul enregistre, ou où l'un des deux est posé, est écarté.",
    enr: "Toutes les minutes enregistrées par les deux appareils comptent, même si l'un d'eux est posé ou non porté.",
    tout: "Chaque appareil compte tout le temps où il a été porté, même quand l'autre n'enregistrait pas : l'écart mélange alors la mesure et la durée de port." };
  var CL = ["Sédentaire", "Léger", "Modéré", "Vigoureux"];
  var su = A.su;
  function V() { return A.data().validation; }

  // journées comparables avec les réglages et les filtres en cours
  function rows() {
    var D = A.data(), mode = P.vm || "port"; if (of !== D) { of = D; cache = new Map(); }
    var day = {}, ex = {}; D.jours.forEach(function (d) { if (d.source === "telephone") day[d.participant + d.date] = d; if (d.exclu) ex[d.participant + d.date] = 1; });
    return V().jours.map(function (e) {
      var key = e.participant + "|" + e.date, x = day[e.participant + e.date]; if (!x || ex[e.participant + e.date] || !A.inRange(x)) return null;
      var cuts = V().retraits.filter(function (r) { return r[0] === e.participant && r[1] === e.date; }).map(function (r) { return [r[2], r[3]]; }), k2 = key + "|" + mode + JSON.stringify(cuts), c = cache.get(key) || {};
      if (!c.d) c.d = Validation.decode(e); if (c.k !== k2) { c.c = Validation.compareDay(c.d, V().regles, mode, cuts); c.k = k2; } cache.set(key, c);
      return { key: key, p: e.participant, date: e.date, day: x, d: c.d, c: c.c, cuts: cuts };
    }).filter(Boolean).sort(function (a, b) { return a.key < b.key ? -1 : 1; });
  }
  function minimum() { var m = Number(P.vmin); return m >= 1 && m <= 1440 ? Math.round(m) : V().regles.minimum; }
  function ind(k) { return V().indicateurs.filter(function (x) { return x.k === k; })[0]; }
  function lab(x) { return x.label + (x.unit ? " (" + x.unit + ")" : ""); }
  function pairsOf(rs, k) { return rs.map(function (q) { var y = q.c.tel[k], x = q.c.ref[k]; return y === null || x === null ? null : { p: q.p, x: x, y: y, d: y - x, m: (x + y) / 2, q: q }; }).filter(Boolean); }
  function stats(rs, k) {
    var pts = pairsOf(rs, k), by = A.groupBy(pts, function (q) { return q.p; }), means = [], b = Stats.blandAltman(pts);
    by.forEach(function (x) { means.push([Stats.mean(x.map(function (q) { return q.y; })), Stats.mean(x.map(function (q) { return q.x; }))]); });
    return { pts: pts, b: b, a: Stats.agreement(means), tel: Stats.mean(means.map(function (q) { return q[0]; })), ref: Stats.mean(means.map(function (q) { return q[1]; })), days: pts.length };
  }

  // ------------------------------------------------------------------ participants de l'étude de validation
  function people(v) {
    var D = A.data(), H = A.hooks.capteur, list = V().capteurs, all = new Map(); list.forEach(function (c) { if (!all.has(c.participant)) all.set(c.participant, []); all.get(c.participant).push(c); });
    V().jours.forEach(function (e) { if (!all.has(e.participant)) all.set(e.participant, []); });
    var bl = h("div", { class: "bloc" }, h("div", { class: "rang", style: "margin-bottom:6px" }, h("h2", { style: "flex:1" }, "Étude « Validation du logiciel »"), H && A.btn("Apparier un participant", function () { H.add(); })),
      h("p", { class: "sous" }, "Tous les participants mesurés en même temps par leur téléphone et par un capteur. Les autres pages de résultats n'utilisent que les téléphones."));
    add(v, bl); var ids = Array.from(all.keys()).sort();
    if (!ids.length) return add(bl, h("ol", { style: "margin-top:14px" }, h("li", null, "Choisissez un participant déjà mesuré par son téléphone."), h("li", null, "Ajoutez le ou les fichiers du capteur qu'il portait le même jour : Axivity (.cwa) ou ActiGraph (.gt3x)."), h("li", null, "Dès 2 minutes communes, la comparaison démarre et le participant entre dans cette étude.")), !H && h("p", { class: "sous" }, "L'appariement se fait dans le logiciel.")), false;
    add(bl, A.table([{ t: "Code", g: 1, fixe: 1 }, { t: "Capteur", g: 1 }, { t: "Porté à", g: 1 }, { t: "Journées communes", large: 1 }, { t: "Portés ensemble", large: 1 }, { t: "Horloges", g: 1 }].concat(H ? [{ t: "", g: 1 }] : []), ids.map(function (p) {
      var cs = all.get(p), js = V().jours.filter(function (e) { return e.participant === p; }), mins = 0, few = 0, lags = [];
      js.forEach(function (e) { var d = Validation.decode(e), m = Validation.masks(d, "port", [])[0], n = 0; for (var i = 0; i < m.length; i++) n += m[i]; mins += n; if (n < V().regles.minimum) few++; if (e.decalage_min) lags.push(e.decalage_min); });
      var bad = js.length ? (mins < V().regles.minimum ? A.etat("att", "Moins de 2 min portées ensemble") : hm(mins)) : A.etat("att", "Aucune minute commune"), md = lags.length ? lags.sort(function (a, b) { return a - b; })[Math.floor(lags.length / 2)] : 0;
      return [p, h("span", { "data-tip": cs.map(function (c) { return c.nom + (c.present ? "" : " (fichier introuvable)"); }).join("\n") || null }, A.uniq(cs.map(function (c) { return c.modele; })).join(", ") || "Capteur", cs.some(function (c) { return !c.present; }) && A.etat("att", " fichier déplacé")),
        (cs[0] && cs[0].emplacement || D.reglages.axivity_emplacement) === "poignet" ? "Poignet" : "Hanche", { v: js.length, t: js.length - few + (few ? " sur " + js.length : "") }, { v: mins, t: bad },
        md ? A.etat("att", "Décalées de " + A.pl(Math.abs(md), "min", "min")) : js.some(function (e) { return e.decalage_min === 0; }) ? A.etat("ok", "D'accord") : h("span", { class: "sous", "data-tip": "Trop peu de minutes ou signal trop peu varié pour comparer les horloges" }, "Non estimable"),
        H && h("span", null, md ? A.btn("Recaler", function () { H.shift(p, cs, md); }, "sec mini") : null, " ", A.btn("Modifier", function () { H.add(p, cs); }, "nu mini"), A.btn("Retirer", function () { H.remove(p); }, "nu mini"))];
    })));
    return true;
  }

  // ------------------------------------------------------------------ page
  function page(v) {
    if (people(v) === false) return;
    var mode = P.vm || "port", min = minimum(), all = rows(), rs = all.filter(function (q) { return q.c.minutes >= min; }), low = all.length - rs.length, np = A.uniq(rs.map(function (q) { return q.p; })).length;
    var tot = rs.reduce(function (a, q) { return a + q.c.minutes; }, 0), view = P.vv || (np < 3 ? "jour" : "stat"), bar = h("div", { class: "bloc" }); add(v, bar);
    add(bar, h("div", { class: "rang" }, h("div", { class: "ch" }, h("span", { class: "petit sous", style: "font-weight:600;display:block;margin-bottom:3px" }, "Temps comparé"), A.choix(MODES, mode, function (x) { P.vm = x; A.body(); }, "Temps comparé")),
      h("label", { class: "ch" }, h("span", null, "Minutes communes, au moins"), h("input", { type: "number", min: 1, max: 1440, step: 1, value: min, style: "width:110px", onchange: function (e) { P.vmin = e.target.value; A.body(); } }))),
      h("p", { class: "aide" }, EXPL[mode]), h("p", { style: "margin:10px 0 0" }, h("b", null, A.pl(np, "participant") + ", " + A.pl(rs.length, "journée") + ", " + hm(tot) + " en commun"), low ? ". " + A.pl(low, "journée laissée de côté", "journées laissées de côté") + " : moins de " + min + " min communes." : "."));
    if (!all.length) return add(v, h("div", { class: "bloc" }, A.empty("Aucune journée commune dans la sélection", "Vérifiez les filtres et les horloges des appareils.")));
    add(v, h("div", { class: "rang", style: "margin-bottom:16px" }, A.choix([["jour", "Jour par jour"], ["stat", "Accord des mesures"], ["cls", "Classement des minutes"], ["tab", "Tableau"]], view, function (x) { P.vv = x; A.body(); }, "Affichage")));
    if (view === "jour") return days(v, all, min, mode); if (!rs.length) return add(v, h("div", { class: "bloc" }, A.empty("Aucune journée retenue", "Abaissez le nombre de minutes communes.")));
    if (view === "stat") accord(v, rs, mode); else if (view === "cls") classif(v, rs); else grid(v, all, min, mode);
  }

  function both(d) { var n = 0; for (var i = 0; i < d.n; i++) if (d.tel.code[i] <= 5 && d.ref.code[i] <= 5) n++; return n; }

  // ------------------------------------------------------------------ jour par jour
  function days(v, all, min, mode) {
    var i = Math.max(0, all.map(function (q) { return q.key; }).indexOf(P.vj)), q = all[i], H = A.hooks.capteur, sig = P.vs || "enmo", S = { enmo: ["ENMO (mg)", "mg"], mad: ["MAD (mg)", "mg"], pas: ["Pas par minute", "pas"] }[sig], go = function (k) { return function () { P.vj = all[k].key; A.body(); }; };
    var bl = h("div", { class: "bloc" }); add(v, bl);
    add(bl, h("div", { class: "rang", style: "margin-bottom:14px" }, A.select("Journée", all.map(function (x) { return [x.key, x.p + ", " + A.dm(x.date) + " (" + hm(x.c.minutes) + ")"]; }), q.key, function (x) { P.vj = x; A.body(); }), h("button", { class: "btn sec", type: "button", disabled: i <= 0, onclick: go(i - 1) }, "Précédente"), h("button", { class: "btn sec", type: "button", disabled: i >= all.length - 1, onclick: go(i + 1) }, "Suivante"),
      A.choix([["enmo", "ENMO"], ["mad", "MAD"], ["pas", "Pas"]], sig, function (x) { P.vs = x; A.body(); }, "Signal")));
    if (q.c.minutes < min) add(bl, A.msg("att", q.c.minutes ? hm(q.c.minutes) + " en commun, il en faut " + min + " : cette journée n'entre pas dans les statistiques." : "Aucune minute commune ce jour-là avec ce choix de temps." + (mode === "port" && both(q.d) >= 2 ? " Les deux appareils ont pourtant enregistré ensemble pendant " + hm(both(q.d)) + " : l'un d'eux est jugé posé ou non porté. « Enregistrés en même temps » les compare quand même." : "")));
    if (q.d.lag) add(bl, A.msg("att", "Les horloges semblent décalées de " + A.pl(Math.abs(q.d.lag), "minute") + " : le capteur est " + (q.d.lag > 0 ? "en avance" : "en retard") + ". La comparaison minute par minute est faussée tant qu'elles ne sont pas recalées."));
    var m = q.c.masks, n = q.d.n, only = [0, 0, 0]; for (var j = 0; j < n; j++) { var x = q.d.tel.code[j], y = q.d.ref.code[j]; if (x <= 5 && y > 5) only[0]++; else if (y <= 5 && x > 5) only[1]++; else if (x <= 5 && y <= 5 && !(x <= 3 && y <= 3)) only[2]++; }
    add(bl, A.fig({ t: q.p + ", " + A.djm(q.day) + " " + q.date.slice(0, 4), nom: "comparaison_" + q.p + "_" + q.date + "_" + sig, leg: [["Téléphone", "var(--s1)"], ["Capteur", "var(--s2)"], ["Minutes non comparées", "var(--trait2)"]],
      c: "En haut, l'intensité vue par chaque appareil. " + (H && mode !== "tout" ? "Pour retirer une plage des deux appareils, glissez sur le graphique." : "") }, function (b) { return G.pair(b, q.d, { k: sig, name: S[0], unit: S[1], a: m[0], b: m[1], zoom: mode !== "tout" && !P.vz, label: "Téléphone et capteur, " + q.p, why: function (k) { return Validation.why(q.d, k, m, mode, q.cuts); }, sel: H ? function (a, z) { H.cut(q.p, q.date, a, z, true); } : null }); }));
    add(bl, h("div", { class: "rang", style: "align-items:center" }, h("p", { class: "petit sous", style: "margin:0;flex:1" }, [only[0] && hm(only[0]) + " où seul le téléphone enregistre", only[1] && hm(only[1]) + " où seul le capteur enregistre", only[2] && hm(only[2]) + " où l'un des deux est posé ou non porté"].filter(Boolean).join(", ").replace(/^./, function (c) { return c.toUpperCase(); }) + (only[0] + only[1] + only[2] ? (mode === "port" ? " : temps écarté." : ".") : "") + (q.d.corr !== null ? " Corrélation des deux signaux : " + fmt(q.d.corr, 2) + "." : "")),
      mode !== "tout" && h("label", { class: "case" }, h("input", { type: "checkbox", checked: !!P.vz, onchange: function (e) { P.vz = e.target.checked; A.body(); } }), h("span", null, "Voir toute la journée"))));
    if (q.cuts.length) add(bl, h("p", { class: "petit", style: "margin-top:10px" }, "Plages retirées : ", q.cuts.map(function (c) { return h("span", { style: "margin-right:10px" }, G.hhmm(c[0]) + " à " + G.hhmm(c[1] + 1) + " ", H && A.btn("Rétablir", function () { H.cut(q.p, q.date, c[0], c[1], false); }, "nu mini")); })));
    add(v, h("div", { class: "bloc" }, h("h2", null, "Mesures de cette journée"), h("p", { class: "sous petit" }, mode === "tout" ? "Chaque appareil sur son propre temps de port." : "Les deux appareils sur les mêmes " + hm(q.c.minutes) + "."), A.table([{ t: "Mesure", g: 1 }, { t: "Téléphone" }, { t: "Capteur" }, { t: "Écart" }, { t: "Écart (%)" }], V().indicateurs.map(function (k) { var a = q.c.tel[k.k], b = q.c.ref[k.k], ok = a !== null && b !== null; return [lab(k), { v: a, t: fu(a, k.unit) }, { v: b, t: fu(b, k.unit) }, { v: ok ? a - b : null, t: ok ? su(a - b, k.unit) + (k.unit === "%" ? " pts" : "") : "–" }, { v: ok && b && k.unit !== "%" ? 100 * (a - b) / b : null, t: ok && b && k.unit !== "%" ? su(100 * (a - b) / b, "min") + " %" : "–" }]; }), { haut: "none" }), h("p", { class: "aide" }, "Écart : téléphone moins capteur.")));
  }

  // ------------------------------------------------------------------ accord sur l'ensemble des journées
  function uneven(rs) { var m = rs.map(function (q) { return q.c.minutes; }); return Math.max.apply(null, m) > 1.5 * Math.min.apply(null, m); }
  function accord(v, rs, mode) {
    var K = V().indicateurs, k = ind(P.vk) ? P.vk : "temps_sedentaire_min", X = ind(k), u = X.unit, s = stats(rs, k), b = s.b, txt = [], pts = s.pts; pts.forEach(function (q) { q.tip = q.p + ", " + A.dm(q.q.date) + " (" + hm(q.q.c.minutes) + ")\nTéléphone " + fu(q.y, u) + " " + u + "\nCapteur " + fu(q.x, u) + " " + u + "\nÉcart " + su(q.d, u) + " " + u; });
    if (b.upper !== undefined) {
      txt.push(h("div", { class: "msg", style: "display:block" }, h("h3", null, "Biais"), h("p", null, "En moyenne, le téléphone mesure ", h("b", null, su(b.bias, u) + " " + u), " par rapport au capteur (IC 95 % " + fu(b.blo, u) + " à " + fu(b.bhi, u) + (s.ref && u !== "%" ? " ; soit " + su(100 * b.bias / s.ref, "min") + " %" : "") + ").")));
      txt.push(h("h3", null, "Limites d'agrément à 95 %"), h("p", null, "De ", h("b", null, fu(b.lower, u) + " à " + su(b.upper, u) + " " + u), " pour une journée d'un participant."), h("p", { class: "petit sous" }, "IC 95 % de la limite basse : " + fu(b.llo, u) + " à " + fu(b.lhi, u) + ". Limite haute : " + fu(b.ulo, u) + " à " + fu(b.uhi, u) + ". À vous de juger, avant l'étude, si cet écart est acceptable pour votre question."));
      if (isFinite(s.a.icc)) txt.push(h("h3", null, "Accord absolu"), h("p", { class: "petit" }, "ICC(A,1) = " + fmt(s.a.icc, 2) + (isFinite(s.a.lo) ? " (IC 95 % " + fmt(s.a.lo, 2) + " à " + fmt(s.a.hi, 2) + ")" : "") + ". Erreur absolue moyenne : " + fu(s.a.mae, u) + " " + u + ". Racine de l'erreur quadratique (RMSE) : " + fu(s.a.rmse, u) + " " + u + "."));
      if (b.slope) txt.push(h("h3", null, "Biais proportionnel"), h("p", { class: "petit" }, "Pente de l'écart selon la valeur mesurée : " + fmt(b.slope.b, 2) + " (IC 95 % " + fmt(b.slope.lo, 2) + " à " + fmt(b.slope.hi, 2) + ", " + A.fP(b.slope.p) + ")."));
      if (b.n < 10) txt.push(A.msg("att", A.pl(b.n, "participant") + " : les limites sont très imprécises. Une validation en demande plutôt plusieurs dizaines."));
    } else txt.push(h("p", null, "Écart moyen : ", h("b", null, su(b.bias, u) + " " + u), "."), A.msg("att", "Il faut au moins 3 participants pour estimer le biais avec son intervalle, les limites d'agrément et l'ICC. Il y en a " + b.n + "."));
    if (uneven(rs) && ["pas_total", "min", "n"].some(function (x) { return x === k || x === u; })) txt.push(h("p", { class: "aide" }, "Les journées n'ont pas toutes la même durée commune : pour comparer des durées inégales, préférez les parts (%) et les valeurs par heure."));
    add(v, h("div", { class: "bloc" }, h("div", { class: "rang", style: "margin-bottom:16px" }, A.select("Mesure", K.map(function (x) { return [x.k, lab(x)]; }), k, function (x) { P.vk = x; A.body(); })),
      h("div", { class: "colonnes" }, A.fig({ t: "Écart entre les deux appareils", s: X.label, nom: "bland_altman_" + k, c: "Bland-Altman : un point par journée. Bandes : IC 95 % du biais et des limites, qui tiennent compte des journées répétées d'un même participant." }, function (bx) { return G.bland(bx, pts, b, { label: "Téléphone − capteur (" + u + ")", xlabel: "Moyenne des deux mesures (" + u + ")", unit: u }); }), h("div", null, txt))));
    var all = K.map(function (x) { return { x: x, s: stats(rs, x.k) }; }).filter(function (q) { return q.s.days; }), ok3 = b.upper !== undefined;
    add(v, h("div", { class: "bloc" }, h("div", { class: "rang" }, h("h2", { style: "flex:1" }, "Toutes les mesures"), A.btn("Enregistrer en CSV", function () { A.csv(["mesure", "unite", "participants", "journees", "telephone", "capteur", "biais", "biais_ic_inf", "biais_ic_sup", "limite_basse", "limite_haute", "erreur_absolue_moyenne", "rmse", "icc_a1", "icc_ic_inf", "icc_ic_sup"], all.map(function (q) { var s = q.s, b = s.b; return [q.x.k, q.x.unit, b.n, s.days, s.tel, s.ref, b.bias, b.blo, b.bhi, b.lower, b.upper, s.a.mae, s.a.rmse, s.a.icc, s.a.lo, s.a.hi]; }), "validation_accord_" + mode); }, "sec mini", "bas")),
      h("p", { class: "sous petit" }, "Cliquez sur une ligne pour l'afficher au-dessus. Moyennes par participant, chacun compte autant."),
      A.table([{ t: "Mesure", g: 1, fixe: 1 }, { t: "Téléphone" }, { t: "Capteur" }, { t: "Biais" + (ok3 ? " [IC 95 %]" : "") }, { t: "Biais (%)" }, { t: "Limites d'agrément", large: 1 }, { t: "Erreur absolue moyenne", large: 1, def: "Écart moyen sans tenir compte du signe, sur les moyennes par participant" }, { t: "ICC(A,1) [IC 95 %]", def: "Accord absolu entre les deux appareils, de 0 (nul) à 1 (parfait)" }], all.map(function (q) {
        var s = q.s, b = s.b, u = q.x.unit, r = [q.x.k === k ? h("b", null, lab(q.x)) : lab(q.x), { v: s.tel, t: fu(s.tel, u) }, { v: s.ref, t: fu(s.ref, u) }, { v: b.bias, t: su(b.bias, u) + (isFinite(b.blo) ? " [" + fu(b.blo, u) + " ; " + fu(b.bhi, u) + "]" : "") }, { v: s.ref && u !== "%" ? 100 * b.bias / s.ref : null, t: s.ref && u !== "%" ? su(100 * b.bias / s.ref, "min") + " %" : "–" }, b.upper !== undefined ? { v: b.upper - b.lower, t: fu(b.lower, u) + " à " + su(b.upper, u) } : null, { v: s.a.mae, t: fu(s.a.mae, u) }, isFinite(s.a.icc) ? { v: s.a.icc, t: fmt(s.a.icc, 2) + (isFinite(s.a.lo) ? " [" + fmt(s.a.lo, 2) + " ; " + fmt(s.a.hi, 2) + "]" : "") } : null];
        r.go = function () { P.vk = q.x.k; A.body(); scrollTo({ top: 0, behavior: "smooth" }); }; return r;
      }), { haut: "none", serre: true }), h("p", { class: "aide" }, "ICC(A,1) : modèle à deux facteurs, accord absolu, sur les moyennes par participant.")));
    var pp = []; A.groupBy(pts, function (q) { return q.p; }).forEach(function (x, p) { var a = Stats.mean(x.map(function (q) { return q.y; })), b = Stats.mean(x.map(function (q) { return q.x; })); pp.push([p, x.length, { v: a, t: fu(a, u) }, { v: b, t: fu(b, u) }, { v: a - b, t: su(a - b, u) }]); });
    add(v, h("div", { class: "moities" }, h("div", { class: "bloc" }, A.fig({ t: "Une mesure en fonction de l'autre", s: X.label, nom: "accord_" + k, c: "Pointillés : égalité parfaite. Un point par journée." }, function (bx) { return G.identity(bx, pts, { label: "Accord", unit: u }); })),
      h("div", { class: "bloc" }, h("h2", null, "Par participant"), h("p", { class: "sous petit" }, lab(X) + ", moyenne des journées comparées."), A.table([{ t: "Code", g: 1 }, { t: "Journées" }, { t: "Téléphone" }, { t: "Capteur" }, { t: "Écart" }], pp))));
  }

  // ------------------------------------------------------------------ classement minute par minute
  function classif(v, rs) {
    var t = Validation.confusion(rs), kp = Stats.kappa(t), per = []; A.groupBy(rs, function (q) { return q.p; }).forEach(function (x, p) { var c = Validation.confusion(x), k = Stats.kappa(c); per.push([p, x.length, k.n, 100 * k.po, k.k]); });
    var N = t.map(function (r) { return r.reduce(function (a, b) { return a + b; }, 0); }), M = [0, 1, 2, 3].map(function (j) { return t.reduce(function (a, r) { return a + r[j]; }, 0); });
    add(v, h("div", { class: "bloc" }, h("h2", null, "Les deux appareils classent-ils chaque minute de la même façon ?"), h("p", null, h("b", null, fmt(100 * kp.po, 0) + " %"), " des " + fmt(kp.n, 0) + " minutes comparées sont classées de la même façon (kappa de Cohen " + fmt(kp.k, 2) + ")."),
      A.table([{ t: "Classe du capteur", g: 1 }].concat(CL.map(function (c) { return { t: "Téléphone : " + c.toLowerCase(), large: 1 }; }), [{ t: "Minutes" }]), t.map(function (r, x) { return [CL[x]].concat(r.map(function (q, y) { var p = N[x] ? 100 * q / N[x] : null; return { v: q, t: p === null ? "–" : h("span", { "data-tip": fmt(q, 0) + " min" }, x === y ? h("b", null, fmt(p, 0) + " %") : fmt(p, 0) + " %") }; }), [N[x]]); }), { tri: false }),
      h("p", { class: "aide" }, "Lecture : parmi les minutes que le capteur classe dans une ligne, part classée par le téléphone dans chaque colonne.")));
    add(v, h("div", { class: "moities" }, h("div", { class: "bloc" }, h("h2", null, "Par classe"), A.table([{ t: "Classe", g: 1 }, { t: "Capteur (min)", large: 1 }, { t: "Téléphone (min)", large: 1 }, { t: "Rappel" }, { t: "Précision" }, { t: "F1" }], CL.map(function (c, i) { var a = t[i][i]; return [c, N[i], M[i], N[i] ? fmt(100 * a / N[i], 0) + " %" : "–", M[i] ? fmt(100 * a / M[i], 0) + " %" : "–", N[i] + M[i] ? fmt(2 * a / (N[i] + M[i]), 2) : "–"]; }), { tri: false }), h("p", { class: "aide" }, "Rappel : part des minutes du capteur retrouvées par le téléphone. Précision : part des minutes du téléphone confirmées par le capteur.")),
      h("div", { class: "bloc" }, h("h2", null, "Par participant"), A.table([{ t: "Code", g: 1 }, { t: "Journées" }, { t: "Minutes" }, { t: "Même classe (%)" }, { t: "Kappa" }], per), h("p", { class: "aide" }, "Valeurs descriptives : une personne mesurée plus longtemps pèse davantage dans l'ensemble."))));
  }

  // ------------------------------------------------------------------ tableau et exports
  function grid(v, all, min, mode) {
    var K = V().indicateurs, k = ind(P.vk) ? P.vk : "temps_sedentaire_min", X = ind(k), ok = all.filter(function (q) { return q.c.minutes >= min; });
    var days = function () { A.csv(["participant", "date", "temps_compare", "minutes_communes", "decalage_horloges_min", "correlation_enmo", "plages_retirees"].concat([].concat.apply([], K.map(function (x) { return [x.k + "_telephone", x.k + "_capteur", x.k + "_ecart"]; }))), ok.map(function (q) { return [q.p, q.date, mode, q.c.minutes, q.d.lag, q.d.corr, q.cuts.map(function (c) { return G.hhmm(c[0]) + "-" + G.hhmm(c[1] + 1); }).join(" ")].concat([].concat.apply([], K.map(function (x) { var a = q.c.tel[x.k], b = q.c.ref[x.k]; return [a, b, a === null || b === null ? null : a - b]; }))); }), "validation_journees_" + mode); };
    var mins = function () { var out = []; ok.forEach(function (q) { var m = q.c.masks, d = q.d; for (var i = 0; i < d.n; i++) if (m[0][i] || m[1][i]) out.push([q.p, q.date, G.hhmm(d.s + i), m[0][i] && m[1][i] ? 1 : 0].concat([d.tel, d.ref].map(function (x) { return x.code[i] < 6 ? [x.enmo[i], x.mad[i], x.pas[i], G.CODE_TXT[x.code[i]]] : [null, null, null, ""]; }).reduce(function (a, b) { return a.concat(b); }))); }); A.csv(["participant", "date", "heure", "comparee", "enmo_mg_telephone", "mad_mg_telephone", "pas_telephone", "classe_telephone", "enmo_mg_capteur", "mad_mg_capteur", "pas_capteur", "classe_capteur"], out, "validation_minutes_" + mode); };
    add(v, h("div", { class: "bloc" }, h("div", { class: "rang", style: "margin-bottom:14px" }, A.select("Mesure affichée", K.map(function (x) { return [x.k, lab(x)]; }), k, function (x) { P.vk = x; A.body(); }), h("span", { class: "pousse" }), A.btn("Journées, toutes les mesures (CSV)", days, "sec", "bas"), A.btn("Minutes (CSV)", mins, "sec", "bas")),
      A.table([{ t: "Code", g: 1, fixe: 1 }, { t: "Date", g: 1 }, { t: "Minutes communes", large: 1 }, { t: "Téléphone" }, { t: "Capteur" }, { t: "Écart" }, { t: "Corrélation", def: "Corrélation des ENMO minute par minute" }, { t: "Horloges", g: 1 }, { t: "État", g: 1 }], all.map(function (q) { var a = q.c.tel[k], b = q.c.ref[k], r = [q.p, { v: q.date, t: A.dm(q.date, true) }, q.c.minutes, { v: a, t: fu(a, X.unit) }, { v: b, t: fu(b, X.unit) }, { v: a === null || b === null ? null : a - b, t: a === null || b === null ? "–" : su(a - b, X.unit) }, q.d.corr, { v: q.d.lag, t: q.d.lag === null ? "–" : q.d.lag ? su(q.d.lag, "n") + " min" : "D'accord" }, q.c.minutes >= min ? A.etat("ok", "Comparée") : A.etat("att", "Trop court")]; r.go = function () { P.vj = q.key; P.vv = "jour"; A.body(); }; r.off = q.c.minutes < min; return r; })),
      h("p", { class: "aide" }, "Cliquez sur une ligne pour voir la journée. Les exports contiennent les journées comparées, avec les réglages en cours. L'Excel de l'étude contient aussi la feuille « validation_logiciel ».")));
  }

  A.register({ id: "accord", t: "Analyse comparative", ico: "accord", grp: "Résultats", f: page, filtres: true, valid: false, sous: "Le téléphone et le capteur mesurent-ils la même chose ?", avant: "bilan" });
  A.hooks.lags = function () { var D = A.data(); return D ? D.validation.jours.filter(function (e) { return e.decalage_min; }) : []; };
})();
