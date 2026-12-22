/* Pages de résultats : filtres, tableaux, figures et textes. Utilisées dans le logiciel, dans
 * explorateur.html et dans les bilans individuels. */
var App = (function () {
  "use strict";
  var fmt = G.fmt, fu = G.fu, hm = G.hm;
  var DOW = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"], DOW3 = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."];
  var MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
  var SRC = { telephone: "Téléphone", axivity: "Axivity" };
  var D = null, VAR = {}, INFO = {}, PARTS = [], SOURCES = [], WEEKS = [], S = {}, P = {}, page = "", decoded = {}, pages = [], hooks = {};

  // ------------------------------------------------------------------ outils
  function $(id) { return document.getElementById(id); }
  function h(tag, at) {   // h("p", {class: "x"}, enfants ou textes…)
    var e = document.createElement(tag), i;
    if (at) for (var k in at) {
      var v = at[k]; if (v === null || v === undefined || v === false) continue;
      if (k === "class") e.className = v; else if (k === "html") e.innerHTML = v; else if (k.slice(0, 2) === "on") e.addEventListener(k.slice(2), v);
      else if (k === "value") e.value = v; else if (k === "checked") e.checked = true; else e.setAttribute(k, v === true ? "" : v);
    }
    for (i = 2; i < arguments.length; i++) add(e, arguments[i]);
    return e;
  }
  function add(e) { for (var i = 1; i < arguments.length; i++) one(e, arguments[i]); }
  function one(e, c) { if (c === null || c === undefined || c === false) return; if (Array.isArray(c)) c.forEach(function (x) { one(e, x); }); else e.appendChild(c.nodeType ? c : document.createTextNode(String(c))); }
  var ICO = {
    accueil: "M3 9.5 10 4l7 5.5V16a1 1 0 0 1-1 1h-3.5v-5h-5v5H4a1 1 0 0 1-1-1z", gens: "M7.5 9.5a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM2 17c0-3 2.4-5 5.5-5s5.5 2 5.5 5M13 4a3 3 0 0 1 0 5.4M14.5 12.3c2.100.6 3.500 2.300 3.500 4.700",
    suivi: "M4 4.500h12a1 1 0 0 1 1 1V16a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5.500a1 1 0 0 1 1-1zM3 8.500h14M7 2.800v3M13 2.800v3M7.500 12.800l1.800 1.800 3.400-3.600", jour: "M10 17a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM10 6v4.200l2.800 1.800",
    desc: "M3 17h14M5 14V9M9 14V5M13 14v-3.500M16.500 14V7", comp: "M3 15l4-5 3.500 3L17 5M12.500 5H17v4.500", accord: "M3 17 17 3M5.500 12.500v.01M9 12v.01M10 8.500v.01M13 8.500v.01M14.500 4.500v.01",
    bilan: "M5 3h7l4 4v9.500a.5.5 0 0 1-.5.5h-10.500a.5.5 0 0 1-.5-.5v-13A.5.5 0 0 1 5 3zM12 3v4h4M7.500 11h5M7.500 14h3.500", table: "M3 4.500h14v11.500H3zM3 8.500h14M3 12.200h14M8 4.500v11.500",
    qr: "M3 3h5v5H3zM12 3h5v5h-5zM3 12h5v5H3zM12 12h2v2h-2zM15.500 15.500H17V17h-1.500zM12 17h1M17 12v1", regl: "M3 6h8M15 6h2M3 14h2M9 14h8M13 8a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM7 16a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
    ok: "M10 17.500a7.500 7.500 0 1 0 0-15 7.500 7.500 0 0 0 0 15zM6.500 10.200l2.500 2.500 4.700-5", att: "M10 3 18 16.500H2zM10 8v4M10 14.200v.01", ale: "M10 17.500a7.500 7.500 0 1 0 0-15 7.500 7.500 0 0 0 0 15zM7.200 7.200l5.600 5.600M12.800 7.200l-5.600 5.600", info: "M10 17.500a7.500 7.500 0 1 0 0-15 7.500 7.500 0 0 0 0 15zM10 9.200v4.500M10 6.300v.01",
    maj: "M16.500 8A7 7 0 0 0 4 6.200M3.500 12A7 7 0 0 0 16 13.800M4 2.800v3.500h3.500M16 17.200v-3.500h-3.500", imp: "M6 7V3h8v4M6 14H4a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1h-2M6 11.500h8V17H6z", bas: "M10 3v9.500M6 9l4 4 4-4M4 16.500h12", neu: "M6 10h8M10 17.500a7.500 7.500 0 1 0 0-15 7.500 7.500 0 0 0 0 15z"
  };
  function ico(n) { var t = document.createElement("span"); t.innerHTML = '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' + ICO[n] + '"/></svg>'; return t.firstChild; }
  function etat(kind, txt) { return h("span", { class: "et " + kind }, ico(kind), txt); }
  function msg(kind, body, action) { return h("div", { class: "msg " + kind }, ico(kind === "" ? "info" : kind), h("div", null, typeof body === "string" ? h("p", null, body) : body), action); }
  function btn(t, f, c, i) { return h("button", { class: "btn " + (c || ""), type: "button", onclick: f }, i && ico(i), t); }
  function num(v) { return v === null || v === undefined || v === "" || !isFinite(v) ? null : Number(v); }
  function pl(n, one, many) { return fmt(n, 0) + " " + (Math.abs(n) >= 2 ? many || one + "s" : one); }
  function dm(iso, y) { if (!iso) return "–"; var a = iso.split("-"); return Number(a[2]) + " " + MOIS[a[1] - 1] + (y ? " " + a[0] : ""); }
  function djm(d) { return DOW3[DOW.indexOf(d.jour_semaine)] + " " + dm(d.date); }
  function groupBy(a, f) { var m = new Map(); a.forEach(function (x) { var k = f(x); if (!m.has(k)) m.set(k, []); m.get(k).push(x); }); return m; }
  function uniq(a) { return Array.from(new Set(a)); }
  function fP(p) { return !isFinite(p) ? "p non calculable" : p < 0.001 ? "p\u00a0<\u00a00,001" : "p\u00a0=\u00a0" + fmt(p, 3); }
  function sgn(v, d) { return (v > 0 ? "+" : "") + fmt(v, d); }
  function su(v, u) { return (v > 0 ? "+" : "") + fu(v, u); }
  function wk(w) { return w <= 0 ? "Avant inclusion" : "Semaine " + w; }
  var sayT; function say(t) { var a = $("annonces"); a.textContent = t; a.className = "vu"; clearTimeout(sayT); sayT = setTimeout(function () { a.className = ""; }, 3500); }

  // ------------------------------------------------------------------ données
  function setData(d) {
    D = d; decoded = {}; VAR = {}; INFO = {};
    if (!D) { PARTS = []; return; }
    D.variables.forEach(function (v) { VAR[v.k] = v; });
    D.participants.forEach(function (p) { INFO[p.participant] = p; });
    var old = new Set(PARTS), oldSel = S.parts;
    PARTS = uniq(D.jours.map(function (x) { return x.participant; })).sort();
    SOURCES = ["telephone", "axivity"].filter(function (s) { return D.jours.some(function (x) { return x.source === s; }); });
    WEEKS = uniq(D.jours.map(function (x) { return x.semaine_etude; }).filter(function (w) { return w !== null && w !== undefined; })).sort(function (a, b) { return a - b; });
    if (!S.parts) reset();
    else {   // actualisation : on garde les filtres, les nouveaux participants sont inclus
      S.parts = new Set(PARTS.filter(function (p) { return !old.has(p) || oldSel.has(p); })); S.weeks = new Set(WEEKS);
      D.groupements.forEach(function (g) { if (!S.groups[g]) S.groups[g] = null; });
      if (SOURCES.indexOf(S.src) < 0) S.src = SOURCES[0];
    }
  }
  function reset() {
    S = { src: SOURCES[0] || "telephone", parts: new Set(PARTS), groups: {}, dows: new Set([0, 1, 2, 3, 4, 5, 6]), weeks: new Set(WEEKS), from: "", to: "", valid: true, norm: S.norm || false };
  }
  function status(d) {   // v valide, i incomplète, k trop courte, x exclue
    if (d.exclu) return "x"; if (d.jour_valide === false) return "k";
    var g = num(d.duree_sans_donnees_min) || 0, r = num(d.duree_enregistree_min) || 0;
    return g >= 30 || g > 0.1 * (g + r) ? "i" : "v";
  }
  var ST = { v: ["ok", "Valide"], i: ["att", "Incomplète"], k: ["ale", "Trop courte"], x: ["neu", "Exclue"] };
  function partOk(p) {
    if (!S.parts.has(p)) return false;
    for (var g in S.groups) if (S.groups[g] && !S.groups[g].has(String((INFO[p] || {})[g] || ""))) return false;
    return true;
  }
  function inRange(d) {
    var w = DOW.indexOf(d.jour_semaine);
    return partOk(d.participant) && !(w >= 0 && !S.dows.has(w)) && !(S.from && d.date < S.from) && !(S.to && d.date > S.to) &&
      !(d.semaine_etude !== null && d.semaine_etude !== undefined && !S.weeks.has(d.semaine_etude));
  }
  function sel(src) { return D.jours.filter(function (d) { return d.source === (src || S.src) && inRange(d) && !d.exclu && (!S.valid || d.jour_valide !== false); }); }
  function val(d, k) {
    var v = num(d[k]); if (v === null || !S.norm || !(VAR[k] || {}).norm) return v;
    var w = num(d.duree_port_min); return w >= 60 ? v * 480 / w : null;
  }
  function vlab(k, short) { var v = VAR[k]; if (!v) return k; var u = v.unit; return v.label + (short ? "" : u ? " (" + u + (S.norm && v.norm ? " pour 8 h de port" : "") + ")" : S.norm && v.norm ? " (pour 8 h de port)" : ""); }
  function unit(k) { var v = VAR[k] || {}; return v.unit || ""; }
  function mean(ds, k) { return Stats.mean(ds.map(function (d) { return val(d, k); })); }
  function byPart(ds) { return groupBy(ds, function (d) { return d.participant; }); }
  function minutes(pid, src, date) {
    var key = pid + "|" + src + "|" + date; if (decoded[key]) return decoded[key];
    var e = (D.minutes || {})[key]; if (!e) return null;
    var bin = atob(e.b), n = e.n, b = new Uint8Array(bin.length), i; for (i = 0; i < bin.length; i++) b[i] = bin.charCodeAt(i);
    var r = { s: e.s, n: n, enmo: new Array(n), code: b.subarray(2 * n, 3 * n), post: b.subarray(3 * n, 4 * n), steps: b.subarray(4 * n, 5 * n) };
    for (i = 0; i < n; i++) r.enmo[i] = b[2 * i] | (b[2 * i + 1] << 8);
    return (decoded[key] = r);
  }
  function cats(d) {
    var sed = num(d.temps_sedentaire_min) || 0, a = num(d.temps_sed_assis_min) || 0, b = num(d.temps_debout_immobile_min) || 0, np = num(d.temps_non_porte_total_min);
    return { assis: a, debout: b, sedinc: Math.max(0, sed - a - b), leger: num(d.temps_leger_min) || 0, modere: num(d.temps_modere_min) || 0, vig: num(d.temps_vigoureux_min) || 0,
      nonporte: np === null ? num(d.duree_non_port_min) || 0 : np, sansdon: num(d.duree_sans_donnees_min) || 0 };
  }
  var CK = ["assis", "debout", "sedinc", "leger", "modere", "vig"], CKX = CK.concat(["nonporte", "sansdon"]);
  function avgCats(list) { var r = {}; CKX.forEach(function (k) { r[k] = Stats.mean(list.map(function (c) { return c[k]; })) || 0; }); return r; }
  function meanCats(ds) { var per = []; byPart(ds).forEach(function (x) { per.push(avgCats(x.map(cats))); }); return avgCats(per); }

  // ------------------------------------------------------------------ points à vérifier
  function alerts() {
    var out = [], push = function (k, t, sub, go) { out.push({ k: k, t: t, sub: sub, go: go }); };
    if (!D) return out;
    var act = D.jours.filter(function (d) { return !d.exclu; });
    byPart(act.filter(function (d) { return status(d) === "i"; })).forEach(function (ds, p) {
      var g = ds.reduce(function (a, d) { return a + (num(d.duree_sans_donnees_min) || 0); }, 0);
      push("att", p + " : " + pl(ds.length, "journée incomplète", "journées incomplètes"), hm(g) + " sans données (" + ds.map(djm).join(", ") + "). Le téléphone a cessé de mesurer.", ["jour", { p: p, d: ds[0].date, s: ds[0].source }]);
    });
    byPart(act.filter(function (d) { return status(d) === "k"; })).forEach(function (ds, p) {
      push("att", p + " : " + pl(ds.length, "journée trop courte", "journées trop courtes"), "Moins de " + fmt(D.reglages.port_min_h) + " h de port (" + ds.map(function (d) { var g = num(d.duree_sans_donnees_min) || 0; return djm(d) + ", " + hm(num(d.duree_port_min)) + (g >= 30 ? " et " + hm(g) + " sans données" : ""); }).join(" ; ") + "). " + (ds.length > 1 ? "Non comptées" : "Non comptée") + " dans les résultats.", ["jour", { p: p, d: ds[0].date, s: ds[0].source }]);
    });
    D.qualite.forEach(function (q) {
      var r = q.reglages || {}, bad = [];
      if (r.test && r.test.reussi === false) bad.push("test de fiabilité échoué (" + fmt(r.test.couverture, 0) + " % du temps couvert)");
      if (r.batterie === false) bad.push("économie de batterie encore active");
      if (bad.length) push("ale", q.participant + " : téléphone à régler", bad.join(", ").replace(/^./, function (c) { return c.toUpperCase(); }) + ".", ["suivi"]);
      if (q.messages) push("att", q.participant + " : message de l'analyse", q.messages, ["suivi"]);
    });
    D.accord.forEach(function (a) { if (a.decalage_min) push("att", a.participant + " : horloges décalées de " + pl(Math.abs(a.decalage_min), "minute"), "Le " + dm(a.date) + ", le téléphone et le capteur Axivity ne sont pas à la même heure : la comparaison minute par minute est faussée.", ["accord"]); });
    if (D.fiche.length) {
      var f = new Set(D.fiche), miss = PARTS.filter(function (p) { return !f.has(p); }), none = D.fiche.filter(function (p) { return PARTS.indexOf(p) < 0; });
      if (miss.length) push("att", pl(miss.length, "code absent de la fiche", "codes absents de la fiche"), miss.join(", ") + ". Faute de frappe sur le téléphone, ou participant à ajouter.", ["gens"]);
      if (none.length) push("neu", pl(none.length, "participant sans aucune journée reçue", "participants sans aucune journée reçue"), none.join(", ") + ".", ["suivi"]);
    }
    var old = act.filter(function (d) { return d.anciens_reglages; });
    if (old.length) push("att", pl(old.length, "journée calculée", "journées calculées") + " avec d'anciens réglages", "Leur archive n'est plus dans le dossier, elles n'ont pas pu être recalculées : " + uniq(old.map(function (d) { return d.participant; })).join(", ") + ".", ["suivi"]);
    if (D.archives.absentes) push("neu", pl(D.archives.absentes, "archive n'est plus dans le dossier", "archives ne sont plus dans le dossier"), "Leurs journées restent dans la base.", null);
    return out;
  }

  // ------------------------------------------------------------------ barre de filtres
  function pop(label, active, build) {
    var b = h("button", { type: "button", "aria-expanded": "false", "data-actif": active ? "" : null }, label), box = h("div", { class: "pop" }, b), menu = null;
    var close = function () { if (menu) { menu.remove(); menu = null; b.setAttribute("aria-expanded", "false"); document.removeEventListener("pointerdown", out, true); render(true); } };
    var out = function (e) { if (!box.contains(e.target)) close(); };
    b.addEventListener("click", function () { if (menu) return close(); menu = h("div", { class: "menu" }); build(menu); box.appendChild(menu); b.setAttribute("aria-expanded", "true"); document.addEventListener("pointerdown", out, true); var f = menu.querySelector("input,select,button"); if (f) f.focus(); });
    box.addEventListener("keydown", function (e) { if (e.key === "Escape") { close(); b.focus(); } });
    return box;
  }
  function check(label, on, f) { return h("label", { class: "case" }, h("input", { type: "checkbox", checked: on, onchange: function (e) { f(e.target.checked); refresh(); } }), h("span", null, label)); }
  function setCheck(menu, items, set, label) {
    var boxes = items.map(function (x) { return check(label(x), set.has(x), function (v) { if (v) set.add(x); else set.delete(x); }); });
    var all = function (v) { return function () { items.forEach(function (x) { if (v) set.add(x); else set.delete(x); }); boxes.forEach(function (b) { b.firstChild.checked = v; }); refresh(); }; };
    add(menu, h("div", { class: "rang" }, btn("Tout cocher", all(true), "nu mini"), btn("Tout décocher", all(false), "nu mini"))); return boxes;
  }
  function filters() {
    var bar = $("filtres"), pg = cur(); bar.hidden = !(D && D.jours.length && pg && pg.filtres); if (bar.hidden) return; bar.textContent = "";
    if (SOURCES.length > 1 && pg.source !== false) add(bar, choix(SOURCES.map(function (s) { return [s, SRC[s]]; }), S.src, function (v) { S.src = v; render(); }, "Appareil"));
    var gOn = D.groupements.some(function (g) { return S.groups[g]; });
    add(bar, pop(S.parts.size === PARTS.length && !gOn ? "Tous les participants" : pl(PARTS.filter(partOk).length, "participant") + " sur " + PARTS.length, S.parts.size !== PARTS.length || gOn, function (m) {
      D.groupements.forEach(function (g) {
        var vals = uniq(PARTS.map(function (p) { return String((INFO[p] || {})[g] || ""); })).sort(), set = S.groups[g] || new Set(vals); add(m, h("h3", null, cap(g)));
        vals.forEach(function (v) { add(m, check(v || "Non renseigné", set.has(v), function (on) { if (on) set.add(v); else set.delete(v); S.groups[g] = set.size === vals.length ? null : set; })); });
      });
      add(m, h("h3", null, "Codes")); var bx = setCheck(m, PARTS, S.parts, function (p) { return p; });
      if (PARTS.length > 12) { var q = h("input", { type: "search", placeholder: "Chercher un code", "aria-label": "Chercher un code", oninput: function () { bx.forEach(function (b) { b.hidden = b.textContent.toUpperCase().indexOf(q.value.trim().toUpperCase()) < 0; }); } }); add(m, q); }
      add(m, bx);
    }));
    var ds = D.jours.map(function (d) { return d.date; }).sort(), per = S.from || S.to;
    add(bar, pop(per ? "Du " + (S.from ? dm(S.from) : "début") + " au " + (S.to ? dm(S.to) : "dernier jour") : "Toute la période", per, function (m) {
      ["from", "to"].forEach(function (k, i) { add(m, h("label", { class: "ch", style: "margin-bottom:8px" }, h("span", null, i ? "Jusqu'au" : "À partir du"), h("input", { type: "date", value: S[k], min: ds[0], max: ds[ds.length - 1], onchange: function (e) { S[k] = e.target.value; refresh(); } }))); });
    }));
    var dOn = S.dows.size < 7 || !S.valid || S.weeks.size < WEEKS.length;
    add(bar, pop(dOn ? "Jours filtrés" : "Jours valides", dOn, function (m) {
      add(m, check("Journées valides seulement (au moins " + fmt(D.reglages.port_min_h) + " h de port)", S.valid, function (v) { S.valid = v; }));
      add(m, h("h3", null, "Jours de la semaine")); add(m, h("div", { class: "grille7" }, DOW3.map(function (n, i) { return check(n, S.dows.has(i), function (v) { if (v) S.dows.add(i); else S.dows.delete(i); }); })));
      if (WEEKS.length > 1) { add(m, h("h3", null, "Semaines d'étude")); add(m, setCheck(m, WEEKS, S.weeks, wk)); }
    }));
    if (pg.norm) add(bar, h("label", { class: "case", style: "padding:0 4px", title: "Durées et nombres de pas multipliés par 8 h / durée de port du jour" }, h("input", { type: "checkbox", checked: S.norm, onchange: function (e) { S.norm = e.target.checked; render(true); } }), h("span", null, "Ramener à 8 h de port")));
    add(bar, h("span", { class: "res", id: "res" })); count();
    if (S.parts.size !== PARTS.length || gOn || per || dOn) add(bar, btn("Tout réafficher", function () { reset(); render(); }, "nu mini"));
  }
  function count() { var e = $("res"); if (!e) return; var d = sel(), all = D.jours.filter(function (x) { return x.source === S.src && inRange(x); }); e.textContent = pl(uniq(d.map(function (x) { return x.participant; })).length, "participant") + ", " + pl(d.length, "journée") + (all.length > d.length ? " (" + pl(all.length - d.length, "écartée") + ")" : ""); }
  function refresh() { count(); body(); }
  function choix(items, on, f, label) { return h("div", { class: "choix", role: "group", "aria-label": label }, items.map(function (x) { return h("button", { type: "button", "aria-pressed": String(x[0] === on), onclick: function () { if (x[0] !== on) f(x[0]); } }, x[1]); })); }
  function select(label, items, on, f) { return h("label", { class: "ch" }, h("span", null, label), h("select", { onchange: function (e) { f(e.target.value); } }, items.map(function (x) { return x.opts ? h("optgroup", { label: x.label }, x.opts.map(opt)) : opt(x); }))); function opt(x) { return h("option", { value: x[0], selected: String(x[0]) === String(on) }, x[1]); } }
  function varSelect(k, f, label) { return select(label || "Variable", Array.from(groupBy(D.variables, function (v) { return v.theme; })).map(function (e) { return { label: e[0], opts: e[1].map(function (v) { return [v.k, v.label + (v.unit ? " (" + v.unit + ")" : "")]; }) }; }), k, f); }
  function cap(t) { return t.charAt(0).toUpperCase() + t.slice(1).replace(/_/g, " "); }
  function set(k, v) { P[k] = v; body(); }
  function empty(t, sub) { return h("div", { class: "vide" }, h("p", null, h("b", null, t)), sub && h("p", null, sub)); }

  // figure : titre, export, légende
  function fig(o, draw) {
    var plot = h("div"), f = h("figure", null, h("div", { class: "haut" }, h("div", { class: "t" }, o.t && h(o.niv || "h2", null, o.t), o.s && h("p", { class: "sous petit", style: "margin:0" }, o.s)),
      o.exp !== false && h("div", { class: "outils" }, ["png", "svg"].map(function (k) { return h("button", { class: "btn nu mini", type: "button", title: "Enregistrer la figure en " + k.toUpperCase() + (k === "png" ? " (300 ppp)" : " (vectoriel)"), onclick: function () { var g = plot.querySelector("svg.g"); if (g) G.exportFig(g, "acceleroap_" + (o.nom || "figure"), k); } }, k.toUpperCase()); }))),
      o.leg && h("div", { class: "leg" }, o.leg.map(function (l) { return h("span", null, h("i", { style: "background:" + l[1] }), l[0]); })), plot, o.c && h("figcaption", null, o.c));
    f._draw = function () { plot.textContent = ""; add(plot, draw(plot)); }; todraw.push(f); return f;
  }
  var todraw = [];
  function flush() { var q = todraw; todraw = []; q.forEach(function (f) { if (f.isConnected) f._draw(); }); drawn = q.filter(function (f) { return f.isConnected; }); }
  var drawn = [], rz;
  addEventListener("resize", function () { clearTimeout(rz); rz = setTimeout(function () { drawn.forEach(function (f) { if (f.isConnected) f._draw(); }); }, 150); });

  /* Tableau triable. cols : [{t, k?, g?, w?, f?}] ; rows : tableaux de {v, t?, n?} ou valeurs. */
  function table(cols, rows, o) {
    o = o || {}; var st = o.sort || null, tb = h("tbody"), head = h("tr");
    var raw = function (c) { return c && typeof c === "object" && !c.nodeType ? c.v : c; };
    var draw = function () {
      var r = rows.slice(); if (st) r.sort(function (a, b) { var x = raw(a[st[0]]), y = raw(b[st[0]]); if (x === null || x === undefined) return 1; if (y === null || y === undefined) return -1; return (x < y ? -1 : x > y ? 1 : 0) * st[1]; });
      tb.textContent = ""; r.forEach(function (row) {
        if (row.theme) return add(tb, h("tr", { class: "theme" }, h("td", { colspan: cols.length }, row.theme)));
        add(tb, h("tr", { class: (row.go ? "cliq " : "") + (row.off ? "off" : "") || null, onclick: row.go && function (e) { if (!e.target.closest("button,a,input")) row.go(); } }, cols.map(function (c, i) { var x = row[i], v = raw(x), t = x && x.t !== undefined ? x.t : x && x.nodeType ? x : typeof v === "number" ? fmt(v, c.dec) : v === null || v === undefined || v === "" ? "–" : v; return h("td", { class: (c.g ? "g " : "") + (c.w ? "w " : "") + (c.fixe ? "fixe" : "") || null }, t); })));
      });
      Array.prototype.forEach.call(head.children, function (th, i) { th.setAttribute("aria-sort", st && st[0] === i ? (st[1] > 0 ? "ascending" : "descending") : "none"); });
    };
    cols.forEach(function (c, i) { add(head, h("th", { class: (c.g ? "g " : "") + (c.large ? "large " : "") + (c.fixe ? "fixe" : "") || null, title: c.def || null, scope: "col" }, o.tri === false ? c.t : h("button", { type: "button", onclick: function () { st = st && st[0] === i ? [i, -st[1]] : [i, c.g ? 1 : -1]; draw(); } }, c.t))); });
    draw(); return h("div", { class: "cadre", tabindex: 0, style: o.haut ? "max-height:" + o.haut : null }, h("table", null, h("thead", null, head), tb));
  }

  // ------------------------------------------------------------------ vue d'ensemble
  function strips(rows, right, simple) {
    var ms = rows.map(function (r) { return minutes(r.participant, r.source, r.date); }), ok = ms.filter(Boolean); if (!ok.length) return null;
    var st = Math.floor(Math.min.apply(null, ok.map(function (m) { return m.s; })) / 60) * 60, en = Math.ceil(Math.max.apply(null, ok.map(function (m) { return m.s + m.n; })) / 60) * 60;
    var box = h("div", { class: "frises" });
    rows.forEach(function (r, i) { add(box, [h("div", { class: "nom" }, h("button", { type: "button", onclick: function () { go("jour", { p: r.participant, d: r.date, s: r.source }); } }, r._nom || r.participant), h("small", null, r._sous || djm(r))), G.strip(ms[i], st, en, 26, simple), h("div", { class: "val" }, right(r))]); });
    add(box, [h("span"), G.stripAxis(st, en), h("span")]); return box;
  }
  var LEG = [["Sédentaire", "var(--i0)"], ["Léger", "var(--i1)"], ["Modéré", "var(--i2)"], ["Vigoureux", "var(--i3)"], ["Non porté", "var(--inp)"], ["Téléphone posé", "var(--ipo)"]];
  function legend(l) { return h("div", { class: "leg" }, l.map(function (x) { return h("span", null, h("i", { style: "background:" + x[1] }), x[0]); })); }
  function alertList(a, max) {
    var ul = h("ul", { class: "liste" }), show = a.slice(0, max || a.length);
    show.forEach(function (x) { add(ul, h("li", { class: x.k }, ico(x.k), h("div", null, h("b", null, x.t), h("div", { class: "sous petit" }, x.sub)), x.go && canGo(x.go[0]) && btn("Voir", function () { go(x.go[0], x.go[1]); }, "sec mini"))); });
    if (!a.length) add(ul, h("li", { class: "ok" }, ico("ok"), h("div", null, "Rien à signaler : toutes les journées reçues sont complètes."))); return ul;
  }
  function pageHome(v) {
    var ds = sel(), all = D.jours.filter(function (d) { return d.source === S.src; });
    var last = []; byPart(all).forEach(function (x) { last.push(x.slice().sort(function (a, b) { return a.date < b.date ? 1 : -1; })[0]); });
    last.sort(function (a, b) { return a.date === b.date ? (a.participant < b.participant ? -1 : 1) : a.date < b.date ? 1 : -1; });
    var al = alerts(), c = meanCats(ds);
    add(v, h("div", { class: "bloc" }, h("h2", null, "Dernière journée de chaque participant"), h("p", { class: "sous petit" }, "Une bande par personne, minute par minute. Cliquez sur un code pour ouvrir sa journée."), legend(LEG), strips(last.slice(0, 14), function (r) { return etat(ST[status(r)][0], ST[status(r)][1]); }), last.length > 14 && h("p", { class: "aide" }, "14 participants les plus récents sur " + last.length + ". Tous sont dans Suivi du recueil.")));
    add(v, h("div", { class: "colonnes" },
      h("div", { class: "bloc" }, h("h2", null, "À vérifier"), alertList(al, 6), al.length > 6 && canGo("suivi") && btn("Voir les " + al.length + " points", function () { go("suivi"); }, "nu")),
      h("div", { class: "bloc" }, ds.length ? [fig({ t: "Journée moyenne", exp: false }, function (b) { return G.donut(b, c, CK); }), table([{ t: "Temps porté", g: 1 }, { t: "Durée" }, { t: "Part" }], CK.filter(function (k) { return c[k] > 0.5; }).map(function (k) { var t = CK.reduce(function (a, q) { return a + c[q]; }, 0); return [h("span", { class: "leg", style: "margin:0;color:inherit" }, h("span", null, h("i", { style: "background:" + G.CAT[k][1] }), G.CAT[k][0])), hm(c[k]), fmt(100 * c[k] / t, 0) + " %"]; }), { tri: false })] : empty("Aucune journée valide pour l'instant"))));
  }
  function headline() {
    var ds = sel(), n = uniq(ds.map(function (d) { return d.participant; })).length; if (!ds.length) return "Aucune journée valide pour l'instant.";
    var w = []; byPart(ds).forEach(function (x) { w.push(Stats.mean(x.map(function (d) { return num(d.duree_port_min); }))); });
    return pl(n, "participant") + ", " + pl(ds.length, "journée valide", "journées valides") + ", " + hm(Stats.mean(w)) + " de port par jour en moyenne.";
  }

  // ------------------------------------------------------------------ suivi du recueil
  function pageSuivi(v) {
    var rows = D.jours.filter(function (d) { return d.source === S.src; }), dates = uniq(rows.map(function (d) { return d.date; })).sort(), at = {}; rows.forEach(function (d) { at[d.participant + d.date] = d; });
    var ps = uniq(PARTS.concat(S.src === "telephone" ? D.fiche : [])).sort(), n = { v: 0, i: 0, k: 0, x: 0 }; rows.forEach(function (d) { n[status(d)]++; });
    add(v, h("div", { class: "bloc" }, h("h2", null, "Journées reçues"), h("p", { class: "sous petit" }, "Durée de port de chaque journée, en heures. Cliquez sur une case pour ouvrir la journée."),
      legend([["Valide (" + n.v + ")", "#bfe0d0"], ["Incomplète, le téléphone a cessé de mesurer (" + n.i + ")", "#fbdc9a"], ["Trop courte (" + n.k + ")", "#f3bdb8"], ["Exclue (" + n.x + ")", "#c6d2d6"], ["Rien reçu", "#f3f6f7"]]),
      h("div", { class: "cadre", style: "border:0", tabindex: 0 }, h("table", { class: "cal" }, h("thead", null, h("tr", null, h("th", { class: "g" }), dates.map(function (d, i) { var w = new Date(d + "T12:00:00"); return h("th", { class: i && isoWeek(d) !== isoWeek(dates[i - 1]) ? "semaine" : null, scope: "col" }, DOW3[(w.getDay() + 6) % 7], h("br"), dm(d)); }))),
        h("tbody", null, ps.map(function (p) { return h("tr", null, h("th", { class: "g", scope: "row" }, p), dates.map(function (d, i) { var x = at[p + d], s = x && status(x), brk = i && isoWeek(d) !== isoWeek(dates[i - 1]) ? "semaine" : null; return h("td", { class: brk }, x ? h("button", { class: "c " + s, type: "button", "data-tip": p + ", " + djm(x) + "\n" + ST[s][1] + (x.motif_exclusion ? " : " + x.motif_exclusion : "") + "\nPorté " + hm(num(x.duree_port_min)) + (x.duree_sans_donnees_min ? "\nSans données " + hm(x.duree_sans_donnees_min) : ""), "aria-label": p + " " + djm(x) + " " + ST[s][1], onclick: function () { go("jour", { p: p, d: d, s: S.src }); } }, fmt(num(x.duree_port_min) / 60, 1)) : h("span", { class: "c r" })); })); }))))));
    add(v, h("div", { class: "bloc" }, h("h2", null, "À vérifier"), alertList(alerts())));
    var q = {}; D.qualite.forEach(function (x) { if (x.source === S.src) q[x.participant] = x; });
    var cols = [{ t: "Code", g: 1, fixe: 1 }, { t: "Appareil", g: 1 }, { t: "Journées reçues", large: 1 }, { t: "Dont valides", large: 1 }, { t: "Port moyen", large: 1 }, { t: "Sans données", large: 1 }, { t: "Dernière journée", g: 1, large: 1 }].concat(S.src === "telephone" ? [{ t: "Batterie", g: 1 }, { t: "Réglages marque", g: 1, large: 1 }, { t: "Test de fiabilité", g: 1, large: 1 }] : [{ t: "Porté à", g: 1 }], [{ t: "Calibration", g: 1, def: "Erreur restante : écart moyen à 1 g quand l'appareil est immobile, en mg. Au-delà de 10 mg sans correction, l'ENMO est moins fiable." }], D.qualite.some(function (x) { return x.source === S.src && x.messages; }) ? [{ t: "Message", g: 1, w: 1 }] : []);
    var body = ps.map(function (p) {
      var ds = rows.filter(function (d) { return d.participant === p; }), x = q[p] || {}, r = x.reglages || {}, ok = ds.filter(function (d) { return !d.exclu && d.jour_valide; }), w = Stats.mean(ds.map(function (d) { return num(d.duree_port_min); })), g = ds.reduce(function (a, d) { return a + (num(d.duree_sans_donnees_min) || 0); }, 0), l = ds.map(function (d) { return d.date; }).sort().pop();
      var c = [p, x.telephone || "–", ds.length, ok.length, { v: isFinite(w) ? w : null, t: hm(w) }, { v: g, t: g ? hm(g) : "0" }, { v: l || "", t: l ? dm(l) : "–" }];
      c = c.concat(S.src === "telephone" ? [r.batterie === undefined ? "–" : etat(r.batterie ? "ok" : "ale", r.batterie ? "Autorisée" : "À régler"), r.marque ? etat(r.marque[0] >= r.marque[1] ? "ok" : "att", r.marque[0] + " sur " + r.marque[1]) : "–", r.test ? etat(r.test.reussi ? "ok" : "ale", r.test.reussi ? "Réussi" : "Échoué (" + fmt(r.test.couverture, 0) + " %)") : "–"] : [D.reglages.axivity_emplacement === "poignet" ? "Poignet" : "Hanche"]);
      var e = num(x.erreur_calibration_mg), cal = e === null ? "–" : { v: e, t: h("span", { "data-tip": x.calibration_appliquee ? "Signal corrigé automatiquement" : "Signal non corrigé : " + (x.calibration_remarque || "erreur déjà faible") }, etat(e <= 10 ? "ok" : "att", (x.calibration_appliquee ? "Corrigée, " : "Non corrigée, ") + fmt(e, 1) + " mg")) };
      return c.concat([cal], cols.length > c.length + 1 ? [x.messages || ""] : []);
    });
    add(v, h("div", { class: "bloc" }, h("h2", null, "Qualité par participant"), table(cols, body)));
  }
  function isoWeek(d) { var x = new Date(d + "T12:00:00"); x.setDate(x.getDate() + 3 - (x.getDay() + 6) % 7); return x.getFullYear() + "-" + Math.ceil(((x - new Date(x.getFullYear(), 0, 1)) / 864e5 + 1) / 7); }

  // ------------------------------------------------------------------ journée
  function sedRuns(m) { return G.runs(m.n, function (i) { return m.code[i]; }).filter(function (r) { return r[2] === 0; }).map(function (r) { return { s: m.s + r[0], e: m.s + r[1], n: r[1] - r[0] }; }).sort(function (a, b) { return b.n - a.n; }); }
  function pageJour(v) {
    var all = D.jours; if (P.p === undefined || PARTS.indexOf(P.p) < 0) P.p = PARTS[0];
    var mine = all.filter(function (d) { return d.participant === P.p; }).sort(function (a, b) { return a.date === b.date ? (a.source < b.source ? 1 : -1) : a.date < b.date ? -1 : 1; });
    var x = mine.filter(function (d) { return d.date === P.d && (!P.s || d.source === P.s); })[0] || mine.filter(function (d) { return d.source === S.src; }).pop() || mine[mine.length - 1]; P.d = x.date; P.s = x.source;
    var i = mine.indexOf(x), step = function (k) { return function () { var y = mine[i + k]; P.d = y.date; P.s = y.source; body(); }; };
    add(v, h("div", { class: "rang", style: "margin-bottom:16px" }, select("Participant", PARTS.map(function (p) { return [p, p]; }), P.p, function (p) { P.p = p; P.d = P.s = null; body(); }),
      select("Journée", mine.map(function (d) { return [d.date + "|" + d.source, djm(d) + (SOURCES.length > 1 ? ", " + SRC[d.source] : "") + (status(d) === "v" ? "" : " (" + ST[status(d)][1].toLowerCase() + ")")]; }), x.date + "|" + x.source, function (q) { P.d = q.split("|")[0]; P.s = q.split("|")[1]; body(); }),
      h("button", { class: "btn sec", type: "button", disabled: i <= 0, onclick: step(-1) }, "Précédente"), h("button", { class: "btn sec", type: "button", disabled: i >= mine.length - 1, onclick: step(1) }, "Suivante"), h("span", { class: "pousse" }), hooks.exclure && hooks.exclure(x)));
    var st = status(x);
    if (st === "x") add(v, msg("att", "Journée exclue des résultats. Motif : " + x.motif_exclusion + "."));
    if (st === "k") add(v, msg("att", "Journée trop courte : " + hm(num(x.duree_port_min)) + " de port, il en faut " + fmt(D.reglages.port_min_h) + " h. Elle n'est pas comptée dans les résultats."));
    if ((num(x.duree_sans_donnees_min) || 0) >= 30) add(v, msg("att", "Il manque " + hm(x.duree_sans_donnees_min) + " de mesures : le téléphone a cessé d'enregistrer (mise en veille ou économie de batterie). Les durées ci-dessous ne portent que sur les minutes reçues."));
    var m = minutes(x.participant, x.source, x.date), K = function (t, val, u) { return h("div", null, h("dt", null, t), h("dd", null, val, u && h("small", null, " " + u))); };
    add(v, h("div", { class: "bloc" }, h("dl", { class: "chiffres" }, K("Porté", hm(num(x.duree_port_min)), "de " + x.debut + " à " + x.fin), K("Sédentaire", hm(num(x.temps_sedentaire_min))), num(x.temps_sed_assis_min) !== null && K("Dont assis", hm(x.temps_sed_assis_min)), K("Léger", hm(num(x.temps_leger_min))), K("Modéré à vigoureux", hm(num(x.temps_mvpa_min))), K("Pas", fmt(num(x.pas_total), 0)), K("Plus longue période sédentaire", hm(num(x.plus_longue_periode_sed_min))))));
    if (!m) return add(v, h("div", { class: "bloc" }, empty("Pas de détail minute par minute pour cette journée", "Actualisez les données pour le recalculer.")));
    var hasP = false; for (var q = 0; q < m.n; q++) if (m.post[q] !== 255) { hasP = true; break; }
    add(v, h("div", { class: "bloc" }, fig({ t: x.participant + ", " + djm(x) + " " + x.date.slice(0, 4), nom: "journee_" + x.participant + "_" + x.date, leg: LEG.concat(hasP ? [["Assis", "var(--p1)"], ["Debout immobile", "var(--p2)"], ["En mouvement", "var(--p3)"]] : []), c: "Une barre par minute ; un blanc signale une absence de données." + (hasP ? " La posture est estimée d'après l'inclinaison du téléphone en poche avant." : "") }, function (b) { return G.day(b, m, D.seuils[x.source], { label: "Journée de " + x.participant }); })));
    var r = sedRuns(m).filter(function (k) { return k.n >= 20; }).slice(0, 6);
    if (r.length) add(v, h("div", { class: "bloc" }, h("h2", null, "Plus longues périodes sédentaires"), table([{ t: "Début", g: 1 }, { t: "Fin", g: 1 }, { t: "Durée" }], r.map(function (k) { return [G.hhmm(k.s), G.hhmm(k.e), { v: k.n, t: hm(k.n) }]; }), { tri: true })));
  }

  // ------------------------------------------------------------------ description
  function pageDesc(v) {
    var ds = sel(), mode = P.desc || "rep"; add(v, h("div", { class: "rang", style: "margin-bottom:16px" }, choix([["rep", "Répartition du temps"], ["var", "Une variable"], ["hor", "Au fil des heures"]], mode, function (x) { set("desc", x); }, "Affichage")));
    if (!ds.length) return add(v, h("div", { class: "bloc" }, empty("Aucune journée dans la sélection", "Élargissez les filtres.")));
    if (mode === "rep") {
      var lv = P.lv || "part", pct = P.pct || "min", ex = !!P.ex, keys = ex ? CKX : CK, rows = [];
      if (lv === "part") byPart(ds).forEach(function (x, p) { rows.push({ label: p, c: avgCats(x.map(cats)) }); });
      else if (lv === "day") ds.forEach(function (d) { rows.push({ label: d.participant + ", " + djm(d), c: cats(d) }); });
      else { var g = lv.slice(2); groupBy(ds, function (d) { return String((INFO[d.participant] || {})[g] || "Non renseigné"); }).forEach(function (x, k) { rows.push({ label: k, c: meanCats(x) }); }); }
      rows.sort(function (a, b) { return a.label < b.label ? -1 : 1; }); var c = meanCats(ds), tot = keys.reduce(function (a, k) { return a + c[k]; }, 0), used = keys.filter(function (k) { return rows.some(function (r) { return r.c[k] > 0; }); });
      add(v, h("div", { class: "bloc" }, h("div", { class: "rang", style: "margin-bottom:16px" }, select("Une barre par", [["part", "participant"], ["day", "journée"]].concat(D.groupements.map(function (g) { return ["g:" + g, g]; })), lv, function (x) { set("lv", x); }), choix([["min", "Heures"], ["pct", "Pourcentage"]], pct, function (x) { set("pct", x); }, "Unité"), h("label", { class: "case" }, h("input", { type: "checkbox", checked: ex, onchange: function (e) { set("ex", e.target.checked); } }), h("span", null, "Ajouter le temps non porté et sans données"))),
        h("div", { class: "colonnes" }, fig({ t: "Temps par intensité et par posture", nom: "repartition", leg: used.map(function (k) { return [G.CAT[k][0], G.CAT[k][1]]; }), c: "Moyenne par jour. Assis et debout immobile ne sont distingués que si le téléphone est en poche avant." }, function (b) { return G.stacked(b, rows.slice(0, 60), used, { pct: pct === "pct", label: "Répartition du temps" }); }),
          h("div", null, fig({ t: "Moyenne de la sélection", nom: "repartition_moyenne", s: "Chaque participant compte autant." }, function (b) { return G.donut(b, c, used); }), table([{ t: "", g: 1 }, { t: "Par jour" }, { t: "Part" }], used.map(function (k) { return [G.CAT[k][0], hm(c[k]), fmt(100 * c[k] / tot, 1) + " %"]; }), { tri: false }))),
        rows.length > 60 && h("p", { class: "aide" }, "60 premières barres affichées sur " + rows.length + ".")));
    } else if (mode === "var") {
      var k = VAR[P.k] ? P.k : (P.k = VAR.temps_sedentaire_min ? "temps_sedentaire_min" : D.variables[0].k), list = [], ord = P.ord || "val"; byPart(ds).forEach(function (x, p) { var s = Stats.describe(x.map(function (d) { return val(d, k); })); if (!s.n) return; list.push({ label: p, vals: x.filter(function (d) { return val(d, k) !== null; }).map(function (d) { return { v: val(d, k), tip: p + ", " + djm(d) + " : " + fmt(val(d, k)) + " " + unit(k) }; }), mean: s.mean, lo: s.n > 2 ? s.lo : NaN, hi: s.hi, color: gcol(p), tip: p + "\nmoyenne " + fmt(s.mean) + " " + unit(k) + "\n" + pl(s.n, "journée") + (s.n > 2 ? "\nIC 95 % " + fmt(s.lo) + " à " + fmt(s.hi) : "") }); });
      list.sort(function (a, b) { return ord === "val" ? b.mean - a.mean : a.label < b.label ? -1 : 1; }); var pm = Stats.describe(list.map(function (r) { return r.mean; })), dd = Stats.describe(ds.map(function (d) { return val(d, k); })), g1 = D.groupements[0];
      add(v, h("div", { class: "bloc" }, h("div", { class: "rang" }, varSelect(k, function (x) { set("k", x); }), select("Trier par", [["val", "valeur"], ["code", "code"]], ord, function (x) { set("ord", x); })), h("p", { class: "aide", style: "margin-bottom:16px" }, VAR[k].def),
        list.length ? fig({ t: VAR[k].label, nom: k, leg: g1 ? groupsOf(g1).map(function (q, i) { return [q.name, G.SERIES[i % 6]]; }) : null, c: "Points clairs : les journées. Point plein : moyenne du participant, avec l'IC 95 % entre ses journées à partir de 3 journées." }, function (b) { return G.dotRows(b, list, { label: vlab(k) }); }) : empty("Aucune valeur pour cette variable"),
        table([{ t: "", g: 1 }, { t: "n" }, { t: "Moyenne" }, { t: "Écart-type" }, { t: "IC 95 % de la moyenne" }, { t: "Médiane" }, { t: "Minimum" }, { t: "Maximum" }], [["Participants (moyenne de leurs journées)", pm], ["Journées", dd]].map(function (r, i) { var s = r[1]; return [r[0], s.n, s.mean, s.sd, s.n > 1 && !i ? fmt(s.lo) + " à " + fmt(s.hi) : "–", s.median, s.min, s.max]; }), { tri: false }), h("p", { class: "aide" }, "L'IC n'est donné que pour les participants : les journées d'une même personne ne sont pas indépendantes.")));
    } else {
      var hv = D.horaire_vars, hk = P.hk || (hv[0] || {}).k, inf = hv.filter(function (x) { return x.k === hk; })[0] || {}, keep = new Set(ds.map(function (d) { return d.participant + d.date; })), hr = D.horaire.filter(function (r) { return r.source === S.src && keep.has(r.participant + r.date) && num(r[hk]) !== null; });
      if (!hr.length) return add(v, h("div", { class: "bloc" }, empty("Pas de profil horaire dans la sélection"))); var hs = hr.map(function (r) { return r.heure; }), a = Math.min.apply(null, hs), z = Math.max.apply(null, hs), H = []; for (var q = a; q <= z; q++) H.push(q);
      var grp = P.hg && D.groupements.indexOf(P.hg) >= 0 ? P.hg : "", prof = function (ids) { var bp = byPart(hr.filter(function (r) { return !ids || ids.has(r.participant); })); return H.map(function (t) { var per = []; bp.forEach(function (x) { var y = x.filter(function (r) { return r.heure === t; }).map(function (r) { return num(r[hk]); }); if (y.length) per.push(Stats.mean(y)); }); return Stats.describe(per); }); };
      var lab = inf.label + (inf.unit ? " (" + inf.unit + (hk === "enmo_moyen_mg" ? ")" : " par heure)") : "");
      add(v, h("div", { class: "bloc" }, h("div", { class: "rang", style: "margin-bottom:16px" }, select("Variable", hv.map(function (x) { return [x.k, x.label]; }), hk, function (x) { set("hk", x); }), D.groupements.length && select("Courbes", [["", "ensemble"]].concat(D.groupements.map(function (g) { return [g, "par " + g]; })), grp, function (x) { set("hg", x); })),
        fig({ t: inf.label + " au fil de la journée", nom: "profil_horaire_" + hk, c: "Moyenne des participants et IC 95 %. Les heures de début et de fin peuvent être incomplètes : comparez-les aux minutes portées." }, function (b) { return grp ? G.lines(b, H.map(function (t) { return t + " h"; }), groupsOf(grp).map(function (q, i) { return { label: q.name, color: G.SERIES[i % 6], st: prof(new Set(q.ids)) }; }), { label: lab, unit: inf.unit }) : G.columns(b, H.map(function (t) { return t + " h"; }), prof(), { label: lab, unit: inf.unit }); })));
    }
  }
  function gcol(p) { var g = D.groupements[0]; if (!g) return "var(--accent)"; var i = groupsOf(g).map(function (q) { return q.name; }).indexOf(String((INFO[p] || {})[g] || "")); return i < 0 ? "var(--encre3)" : G.SERIES[i % 6]; }
  function groupsOf(g) { var m = new Map(); PARTS.forEach(function (p) { var x = String((INFO[p] || {})[g] || ""); if (x) { if (!m.has(x)) m.set(x, []); m.get(x).push(p); } }); return Array.from(m.keys()).sort().map(function (n) { return { name: n, ids: m.get(n) }; }); }

  // ------------------------------------------------------------------ groupes et évolution
  function result(title, r, k, eff, e, lo, hi, main) {
    var q = unit(k), u = q ? " " + q : "", no = r.lo <= 0 && r.hi >= 0;
    return h("div", { class: main ? "msg" : null, style: main ? "display:block" : "margin:0 0 14px" }, h("h3", null, title), h("p", { style: "margin-bottom:2px" }, h("b", null, su(r.diff, q) + u), " (IC 95 % " + fu(r.lo, q) + " à " + fu(r.hi, q) + u + ")"), h("p", { class: "petit" }, eff + " = " + fmt(e, 2) + " (IC 95 % " + fmt(lo, 2) + " à " + fmt(hi, 2) + "), " + fP(r.p) + "."),
      no && h("p", { class: "petit sous", style: "margin-top:4px" }, "Les données restent compatibles avec un écart allant de " + su(r.lo, q) + " à " + su(r.hi, q) + u + " : elles ne démontrent ni une différence, ni son absence."));
  }
  function wear(gs, ds) { var t = gs.map(function (q) { var s = new Set(q.ids), per = []; byPart(ds.filter(function (d) { return s.has(d.participant); })).forEach(function (x) { per.push(Stats.mean(x.map(function (d) { return num(d.duree_port_min); }))); }); return Stats.mean(per); }); var big = Math.max.apply(null, t) - Math.min.apply(null, t) > 0.05 * Stats.mean(t); return h("p", { class: "petit " + (big && !S.norm ? "" : "sous") }, "Durée de port par jour : " + gs.map(function (q, i) { return q.name + " " + hm(t[i]); }).join(", ") + "." + (big && !S.norm ? " L'écart dépasse 5 % : cochez « Ramener à 8 h de port » pour comparer à durée égale." : "")); }
  function weekVals(ds, k) { var m = {}; groupBy(ds.filter(function (d) { return d.semaine_etude !== null && val(d, k) !== null; }), function (d) { return d.participant + "|" + d.semaine_etude; }).forEach(function (x, key) { m[key] = mean(x, k); }); return function (p, w) { var v = m[p + "|" + w]; return v === undefined || !isFinite(v) ? null : v; }; }
  function pageComp(v) {
    var ds = sel(), gr = D.groupements, modes = [["grp", "Comparer des groupes"]].concat(WEEKS.length > 1 ? [["evo", "Suivre l'évolution"]] : [], gr.length ? [["tout", "Toutes les variables"]] : []), mode = P.comp && modes.some(function (m) { return m[0] === P.comp; }) ? P.comp : gr.length && WEEKS.length > 1 ? "evo" : "grp";
    var k = VAR[P.ck] ? P.ck : (P.ck = VAR.temps_sedentaire_min ? "temps_sedentaire_min" : D.variables[0].k), by = P.by && (P.by === "__dow" || gr.indexOf(P.by) >= 0) ? P.by : gr[0] || "__dow";
    var names = function (g) { return groupsOf(g).map(function (q) { return { name: q.name, ids: q.ids.filter(function (p) { return ds.some(function (d) { return d.participant === p; }); }) }; }).filter(function (q) { return q.ids.length; }); };
    add(v, h("div", { class: "rang", style: "margin-bottom:16px" }, choix(modes, mode, function (x) { set("comp", x); }, "Analyse")));
    var bl = h("div", { class: "bloc" }), ctl = h("div", { class: "rang" }); add(v, bl); add(bl, ctl); if (!ds.length) return add(bl, empty("Aucune journée dans la sélection"));
    if (mode !== "tout") add(ctl, varSelect(k, function (x) { set("ck", x); }));

    if (mode === "grp") {
      add(ctl, select("Comparer", gr.map(function (g) { return [g, "les groupes (" + g + ")"]; }).concat([["__dow", "semaine et week-end"]]), by, function (x) { set("by", x); })); add(bl, h("p", { class: "aide", style: "margin-bottom:16px" }, VAR[k].def));
      var gs, paired = by === "__dow", rs = [];
      if (paired) {
        var A = [], B = []; byPart(ds).forEach(function (x, p) { var a = mean(x.filter(function (d) { return DOW.indexOf(d.jour_semaine) < 5; }), k), b = mean(x.filter(function (d) { return DOW.indexOf(d.jour_semaine) >= 5; }), k); if (isFinite(a) && isFinite(b)) { A.push({ id: p, v: a }); B.push({ id: p, v: b }); } });
        if (A.length < 2) return add(bl, empty("Comparaison impossible", "Il faut au moins 2 participants mesurés à la fois en semaine et le week-end." + (gr.length ? "" : " Pour comparer des groupes, renseignez la colonne « groupe » de la fiche des participants.")));
        gs = [{ label: "Semaine", pts: A }, { label: "Week-end", pts: B }]; var r = Stats.paired(B.map(function (x) { return x.v; }), A.map(function (x) { return x.v; })); rs.push(result("Week-end moins semaine (" + r.n + " participants, comparaison appariée)", r, k, "Taille d'effet dz", r.dz, r.dzlo, r.dzhi, true));
      } else {
        var bp = byPart(ds), q = names(by); gs = q.map(function (g) { return { label: g.name, pts: g.ids.map(function (p) { return { id: p, v: mean(bp.get(p), k) }; }).filter(function (x) { return isFinite(x.v); }) }; }).filter(function (g) { return g.pts.length; });
        if (gs.length < 2) return add(bl, empty("Il faut au moins 2 groupes renseignés", "Complétez la fiche des participants ou élargissez les filtres."));
        for (var i = 0; i < gs.length; i++) for (var j = i + 1; j < gs.length; j++) { var w = Stats.welch(gs[i].pts.map(function (x) { return x.v; }), gs[j].pts.map(function (x) { return x.v; })); if (w) rs.push(result(gs[i].label + " moins " + gs[j].label + " (n = " + w.n1 + " et " + w.n2 + ")", w, k, "g de Hedges", w.g, w.glo, w.ghi, gs.length === 2)); else rs.push(h("p", { class: "sous" }, gs[i].label + " et " + gs[j].label + " : au moins 2 participants par groupe sont nécessaires.")); }
        if (gs.length > 2) rs.push(h("p", { class: "aide" }, "Comparaisons deux à deux, sans correction pour comparaisons multiples.")); rs.unshift(wear(q, ds));
      }
      gs.forEach(function (g, i) { var s = Stats.describe(g.pts.map(function (x) { return x.v; })); g.mean = s.mean; g.lo = s.lo; g.hi = s.hi; g.sd = s.sd; g.color = G.SERIES[i % 6]; });
      add(bl, h("div", { class: "colonnes" }, fig({ t: VAR[k].label, nom: "groupes_" + k, c: "Un point clair par participant (moyenne de ses journées). Point plein et trait : moyenne du groupe et IC 95 %." }, function (b) { return G.groups(b, gs, { label: vlab(k), unit: unit(k), paired: paired  }); }), h("div", null, h("h2", null, "Résultat"), rs)));
      add(bl, table([{ t: "", g: 1 }, { t: "n" }, { t: "Moyenne" }, { t: "Écart-type" }, { t: "IC 95 % de la moyenne" }], gs.map(function (g) { return [g.label, g.pts.length, g.mean, g.sd, g.pts.length > 1 ? fmt(g.lo) + " à " + fmt(g.hi) : "–"]; }), { tri: false }));
      return add(bl, h("p", { class: "aide" }, paired ? "Test t apparié ; dz avec IC par la loi t non centrale." : "Test de Welch ; g de Hedges avec IC par la loi t non centrale. Chaque participant compte une fois."));
    }
    var ws = uniq(ds.map(function (d) { return d.semaine_etude; }).filter(function (w) { return w !== null; })).sort(function (a, b) { return a - b; }), a0 = ws.indexOf(Number(P.wa)) >= 0 ? Number(P.wa) : ws.filter(function (w) { return w >= 1; })[0] || ws[0], b0 = ws.indexOf(Number(P.wb)) >= 0 ? Number(P.wb) : ws[ws.length - 1];
    var wsel = function () { add(ctl, [select("Référence", ws.map(function (w) { return [w, wk(w)]; }), a0, function (x) { set("wa", x); }), select("Comparée à", ws.map(function (w) { return [w, wk(w)]; }), b0, function (x) { set("wb", x); })]); };

    if (mode === "evo") {
      var eg = P.eg !== undefined && (P.eg === "" || gr.indexOf(P.eg) >= 0) ? P.eg : gr[0] || ""; if (gr.length) add(ctl, select("Groupes", [["", "ensemble"]].concat(gr.map(function (g) { return [g, "par " + g]; })), eg, function (x) { set("eg", x); })); wsel(); add(bl, h("p", { class: "aide", style: "margin-bottom:16px" }, VAR[k].def));
      var at = weekVals(ds, k), sets = eg ? names(eg) : [{ name: "Ensemble", ids: uniq(ds.map(function (d) { return d.participant; })) }], ch = [], out = [];
      var ser = sets.map(function (g, i) { return { label: g.name, color: G.SERIES[i % 6], st: ws.map(function (w) { return Stats.describe(g.ids.map(function (p) { return at(p, w); })); }), ind: g.ids.map(function (p) { return { id: p, v: ws.map(function (w) { return at(p, w); }) }; }) }; });
      if (a0 !== b0) sets.forEach(function (g) { var x = [], y = []; g.ids.forEach(function (p) { var u = at(p, a0), t = at(p, b0); if (u !== null && t !== null) { x.push(u); y.push(t); } }); ch.push({ g: g, x: x, y: y }); var r = Stats.paired(y, x); out.push(r ? result(g.name + ", " + wk(b0).toLowerCase() + " moins " + wk(a0).toLowerCase() + " (n = " + r.n + ")", r, k, "Taille d'effet dz", r.dz, r.dzlo, r.dzhi) : h("p", { class: "sous" }, g.name + " : au moins 2 participants mesurés aux deux semaines sont nécessaires.")); });
      else out.push(h("p", { class: "sous" }, "Choisissez deux semaines différentes pour mesurer l'évolution."));
      if (ch.length === 2 && ch[0].x.length > 1 && ch[1].x.length > 1) { var an = adj(ch[0], ch[1]); if (an) out.unshift(result(ch[0].g.name + " moins " + ch[1].g.name + ", " + wk(b0).toLowerCase() + " ajustée sur " + wk(a0).toLowerCase() + " (n = " + an.n + ")", an, k, "Différence standardisée", an.g, an.glo, an.ghi, true)); }
      add(bl, h("div", { class: "colonnes" }, fig({ t: VAR[k].label + " par semaine d'étude", nom: "evolution_" + k, c: "Points et traits : moyenne et IC 95 %. Lignes pâles : chaque participant." }, function (b) { return G.lines(b, ws.map(wk), ser, { label: vlab(k), unit: unit(k) }); }), h("div", null, h("h2", null, "Résultat"), eg && wear(sets, ds), out)));
      return add(bl, h("p", { class: "aide" }, "Effet principal d'un essai avant / après avec groupe témoin : analyse de covariance ajustée sur la semaine de référence, rapportée à l'écart-type de cette semaine. La semaine 1 commence à la date d'inclusion (sinon au premier jour mesuré)." + (sets.length > 2 ? " Plus de 2 groupes : filtrez-en deux pour obtenir l'effet ajusté." : "")));
    }

    // toutes les variables
    var tg = gr.indexOf(P.tg) >= 0 ? P.tg : gr[0], bs = P.bs || "niv", two = names(tg); if (gr.length > 1) add(ctl, select("Groupes", gr.map(function (g) { return [g, g]; }), tg, function (x) { set("tg", x); }));
    if (ws.length > 1) { add(ctl, select("Comparer", [["niv", "les moyennes"], ["evo", "les évolutions (ajustées)"]], bs, function (x) { set("bs", x); })); if (bs === "evo") wsel(); }
    add(ctl, h("label", { class: "case" }, h("input", { type: "checkbox", checked: !!P.sec, onchange: function (e) { set("sec", e.target.checked); } }), h("span", null, "Ajouter le recueil, la fiche et les variables secondaires")));
    if (two.length !== 2) return add(bl, empty("Il faut exactement 2 groupes", two.length > 2 ? "Filtrez les participants pour n'en garder que deux." : "Renseignez la colonne « groupe » de la fiche des participants."));
    var bpp = byPart(ds), res = D.variables.filter(function (x) { return P.sec || ["Recueil", "Autres variables", "Participants (fiche)"].indexOf(x.theme) < 0; }).map(function (x) {
      if (bs === "evo") { var t = weekVals(ds, x.k), pr = two.map(function (g) { var o = { x: [], y: [] }; g.ids.forEach(function (p) { var u = t(p, a0), y = t(p, b0); if (u !== null && y !== null) { o.x.push(u); o.y.push(y); } }); return o; }); var an = a0 !== b0 && pr[0].x.length > 1 && pr[1].x.length > 1 ? adj(pr[0], pr[1]) : null; return { v: x, r: an, s: pr.map(function (o) { return Stats.describe(o.y.map(function (y, i) { return y - o.x[i]; })); }) }; }
      var m = two.map(function (g) { return g.ids.map(function (p) { return mean(bpp.get(p), x.k); }); }); return { v: x, r: Stats.welch(m[0], m[1]), s: m.map(Stats.describe) };
    }).filter(function (x) { return x.r && isFinite(x.r.g) && isFinite(x.r.p); });
    var adjp = Stats.bh(res.map(function (x) { return x.r.p; })), rows = [], fr = [], th = null; res.forEach(function (x, i) { if (x.v.theme !== th) { th = x.v.theme; rows.push({ theme: th }); fr.push({ head: true, label: th }); } rows.push([vlab(x.v.k), fu(x.s[0].mean, x.v.unit) + " (" + fu(x.s[0].sd, x.v.unit) + ")", fu(x.s[1].mean, x.v.unit) + " (" + fu(x.s[1].sd, x.v.unit) + ")", su(x.r.diff, x.v.unit) + " [" + fu(x.r.lo, x.v.unit) + " ; " + fu(x.r.hi, x.v.unit) + "]", fmt(x.r.g, 2) + " [" + fmt(x.r.glo, 2) + " ; " + fmt(x.r.ghi, 2) + "]", fP(x.r.p).replace("p\u00a0=\u00a0", "").replace("p\u00a0<", "<"), fP(adjp[i]).replace("p\u00a0=\u00a0", "").replace("p\u00a0<", "<")]); fr.push({ label: x.v.label, g: x.r.g, lo: x.r.glo, hi: x.r.ghi, tip: x.v.label + "\n" + sgn(x.r.diff) + " " + x.v.unit + " (IC 95 % " + fmt(x.r.lo) + " à " + fmt(x.r.hi) + ")\n" + fP(x.r.p) + ", ajusté : " + fP(adjp[i]).replace("p\u00a0=\u00a0", "").replace("p\u00a0<", "<") }); });
    if (!res.length) return add(bl, empty("Pas assez de participants par groupe", "Il en faut au moins 2 dans chaque groupe."));
    var what = bs === "evo" ? "évolution" : "moyenne"; add(bl, h("div", { style: "margin-top:14px" }, wear(two, ds)));
    add(bl, fig({ t: two[0].name + " comparé à " + two[1].name, s: (bs === "evo" ? "Différence standardisée des évolutions, ajustée sur la référence" : "g de Hedges") + " et IC 95 %. En couleur : l'IC exclut 0.", nom: "foret" }, function (b) { return G.forest(b, fr, { label: "Taille d'effet standardisée", left: "Plus élevé : " + two[1].name, right: "Plus élevé : " + two[0].name }); }));
    add(bl, table([{ t: "Variable", g: 1, fixe: 1 }, { t: two[0].name + ", " + what + " (ET)", large: 1 }, { t: two[1].name + ", " + what + " (ET)", large: 1 }, { t: "Différence [IC 95 %]" }, { t: "Taille d'effet [IC 95 %]" }, { t: "p" }, { t: "p ajusté" }], rows, { tri: false }));
    add(bl, h("p", { class: "aide" }, "Analyse exploratoire. Le p ajusté (Benjamini-Hochberg) tient compte du nombre de variables testées ; seul le critère principal fixé avant l'étude permet de conclure."));
  }
  function adj(A, B) {   // analyse de covariance : A − B à la semaine comparée, ajusté sur la référence
    var r = Stats.ancova(A.y.concat(B.y), A.y.map(function () { return 1; }).concat(B.y.map(function () { return 0; })), A.x.concat(B.x)); if (!r) return null;
    var na = A.x.length, nb = B.x.length, s = Math.sqrt(((na - 1) * Math.pow(Stats.sd(A.x), 2) + (nb - 1) * Math.pow(Stats.sd(B.x), 2)) / (na + nb - 2)); if (!(s > 0)) return null; r.g = r.diff / s; r.glo = r.lo / s; r.ghi = r.hi / s; return r;
  }

  // ------------------------------------------------------------------ téléphone contre Axivity
  var AV = [["temps_sedentaire_min", "Temps sédentaire", "min"], ["temps_leger_min", "Temps léger", "min"], ["temps_mvpa_min", "MVPA", "min"], ["pas_total", "Pas", "pas"], ["enmo_moyen_mg", "ENMO moyen", "mg"]];
  function pageAccord(v) {
    var ex = {}; D.jours.forEach(function (d) { if (d.exclu) ex[d.participant + d.date] = 1; }); var dj = {}; D.jours.forEach(function (d) { dj[d.participant + d.date] = d; });
    var all = D.accord.filter(function (a) { return !ex[a.participant + a.date] && dj[a.participant + a.date] && inRange(dj[a.participant + a.date]); }), rows = all.filter(function (a) { return a.retenu; });
    if (!D.accord.length) return add(v, h("div", { class: "bloc" }, h("h2", null, "Aucune journée mesurée par les deux appareils"), h("p", null, "Pour comparer le téléphone à un capteur Axivity porté le même jour :"), h("ol", null, h("li", null, "Renommez le fichier du capteur avec le code du participant, par exemple ABC123.cwa."), h("li", null, "Placez-le dans le dossier des archives, à côté de celles du téléphone."), h("li", null, "Actualisez les données. Les deux mesures restent séparées et sont comparées ici.")), h("p", { class: "sous" }, "Le protocole de validation détaille le déroulé conseillé.")));
    if (!rows.length) return add(v, h("div", { class: "bloc" }, empty("Aucune journée comparable dans la sélection", "Il faut au moins 30 minutes portées sur les deux appareils à la fois.")));
    var i = AV.map(function (x) { return x[0]; }).indexOf(P.ak); if (i < 0) i = 0; var k = AV[i][0], u = AV[i][2], sc = function (a) { return S.norm && k !== "enmo_moyen_mg" ? 480 / a.minutes_communes : 1; };
    var pts = rows.map(function (a) { var y = a.tel[k] * sc(a), x = a.ref[k] * sc(a); return { p: a.participant, x: x, y: y, d: y - x, m: (x + y) / 2, tip: a.participant + ", " + dm(a.date) + "\nTéléphone " + fmt(y) + " " + u + "\nAxivity " + fmt(x) + " " + u + "\nÉcart " + sgn(y - x) + " " + u }; }), b = Stats.blandAltman(pts), ref = Stats.mean(pts.map(function (p) { return p.x; }));
    var lab = AV[i][1] + (S.norm && k !== "enmo_moyen_mg" ? ", pour 8 h de port commun" : ""), txt = [];
    if (b.upper !== undefined) {
      txt.push(h("div", { class: "msg", style: "display:block" }, h("h3", null, "Biais"), h("p", null, "En moyenne, le téléphone mesure ", h("b", null, su(b.bias, u) + " " + u), " par rapport au capteur (IC 95 % " + fu(b.blo, u) + " à " + fu(b.bhi, u) + (ref ? " ; soit " + sgn(100 * b.bias / ref, 0) + " %" : "") + ").")));
      txt.push(h("h3", null, "Limites d'agrément à 95 %"), h("p", null, "De ", h("b", null, fu(b.lower, u) + " à " + su(b.upper, u) + " " + u), " pour une journée d'un participant."), h("p", { class: "petit sous" }, "IC 95 % de la limite basse : " + fu(b.llo, u) + " à " + fu(b.lhi, u) + ". Limite haute : " + fu(b.ulo, u) + " à " + fu(b.uhi, u) + ". À vous de juger, avant l'étude, si cet écart est acceptable pour votre question."));
      if (b.slope) txt.push(h("h3", null, "Biais proportionnel"), h("p", { class: "petit" }, "Pente de l'écart selon la valeur mesurée : " + fmt(b.slope.b, 2) + " (IC 95 % " + fmt(b.slope.lo, 2) + " à " + fmt(b.slope.hi, 2) + ", " + fP(b.slope.p) + ")."));
      if (b.n < 10) txt.push(msg("att", pl(b.n, "participant") + " : les limites sont très imprécises. Une validation en demande plutôt plusieurs dizaines."));
    } else txt.push(msg("att", "Il faut au moins 3 participants mesurés par les deux appareils pour estimer le biais et les limites d'agrément. Il y en a " + b.n + "."));
    var tab = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]; rows.forEach(function (a) { a.croise.forEach(function (r, x) { r.forEach(function (n, y) { tab[x][y] += n; }); }); }); var kp = Stats.kappa(tab), C = ["Sédentaire", "Léger", "MVPA"];
    add(v, h("div", { class: "bloc" }, h("div", { class: "rang", style: "margin-bottom:16px" }, select("Variable", AV.map(function (x) { return [x[0], x[1] + " (" + x[2] + ")"]; }), k, function (x) { set("ak", x); }), h("p", { class: "sous petit", style: "margin:0" }, pl(b.n, "participant") + ", " + pl(rows.length, "journée") + ", " + hm(rows.reduce(function (a, r) { return a + r.minutes_communes; }, 0)) + " portées en commun. Seules les minutes portées sur les deux appareils sont comparées.")),
      h("div", { class: "colonnes" }, fig({ t: "Écart entre les deux mesures", s: lab, nom: "bland_altman_" + k, c: "Bland-Altman : un point par journée. Bandes : IC 95 % du biais et des limites, qui tiennent compte des journées répétées d'un même participant." }, function (bx) { return G.bland(bx, pts, b, { label: "Téléphone − Axivity (" + u + ")", xlabel: "Moyenne des deux mesures (" + u + ")", unit: u }); }), h("div", null, txt))));
    add(v, h("div", { class: "moities" }, h("div", { class: "bloc" }, fig({ t: "Une mesure en fonction de l'autre", s: lab, nom: "accord_" + k, c: "Pointillés : égalité parfaite." }, function (bx) { return G.identity(bx, pts, { label: "Accord", unit: u }); })),
      h("div", { class: "bloc" }, h("h2", null, "Classement minute par minute"), h("p", null, h("b", null, fmt(100 * kp.po, 0) + " %"), " des minutes sont classées de la même façon (kappa de Cohen " + fmt(kp.k, 2) + ")."), table([{ t: "Axivity", g: 1 }].concat(C.map(function (c) { return { t: "Téléphone : " + (c === "MVPA" ? c : c.toLowerCase()), large: 1 }; }), [{ t: "Minutes" }]), tab.map(function (r, x) { var n = r.reduce(function (a, q) { return a + q; }, 0); return [C[x]].concat(r.map(function (q) { return n ? fmt(100 * q / n, 0) + " %" : "–"; }), [n]); }), { tri: false }), h("p", { class: "aide" }, "Lecture : parmi les minutes que l'Axivity classe dans une ligne, part classée par le téléphone dans chaque colonne. Toutes les minutes sont regroupées : valeur descriptive, sans IC."))));
    var sd = all.map(function (a) { return a.participant + "|" + a.date; }), day = sd.indexOf(P.ad) >= 0 ? P.ad : sd[0], pd = day.split("|"), mA = minutes(pd[0], "telephone", pd[1]), mB = minutes(pd[0], "axivity", pd[1]), inf = all[sd.indexOf(day)];
    add(v, h("div", { class: "bloc" }, h("div", { class: "rang", style: "margin-bottom:12px" }, select("Journée superposée", all.map(function (a, j) { return [sd[j], a.participant + ", " + dm(a.date)]; }), day, function (x) { set("ad", x); })), mA && mB && fig({ t: "Les deux signaux, minute par minute", nom: "signaux_" + pd[0] + "_" + pd[1], leg: [["Téléphone", "var(--s1)"], ["Axivity", "var(--s2)"]], c: inf.decalage_min === null ? "Décalage des horloges impossible à estimer." : inf.decalage_min === 0 ? "Horloges d'accord à la minute près (corrélation " + fmt(inf.correlation, 2) + ")." : "Horloges décalées de " + pl(Math.abs(inf.decalage_min), "minute") + " : la comparaison minute par minute est faussée." }, function (bx) { return G.overlay(bx, mA, mB, { label: "ENMO des deux appareils" }); })));
  }

  // ------------------------------------------------------------------ bilan individuel
  function bilan(p, comment) {
    var src = D.jours.some(function (d) { return d.participant === p && d.source === "telephone"; }) ? "telephone" : "axivity", all = D.jours.filter(function (d) { return d.participant === p && d.source === src && !d.exclu; }).sort(function (a, b) { return a.date < b.date ? -1 : 1; }), ds = all.filter(function (d) { return d.jour_valide !== false; });
    var box = h("article", { class: "a4" }, h("h1", null, "Votre activité pendant les journées mesurées"), h("p", { class: "sous" }, "Code " + p + (D.titre ? ", " + D.titre : "")));
    if (!ds.length) return add(box, h("p", { class: "intro" }, "Aucune journée n'a été portée assez longtemps pour établir un bilan (" + fmt(D.reglages.port_min_h) + " h au moins).")), box;
    var c = avgCats(ds.map(cats)), T = CK.reduce(function (a, k) { return a + c[k]; }, 0), sed = c.assis + c.debout + c.sedinc, post = c.assis > 0, mv = c.modere + c.vig, st = Stats.mean(ds.map(function (d) { return num(d.pas_total); })), best = null, hours = {};
    ds.forEach(function (d) { var m = minutes(p, src, d.date); if (!m) return; var r = sedRuns(m)[0]; if (r && (!best || r.n > best.n)) best = { n: r.n, s: r.s, e: r.e, d: d }; });
    D.horaire.forEach(function (r) { if (r.participant === p && r.source === src && r.minutes_portees >= 20 && ds.some(function (d) { return d.date === r.date; })) (hours[r.heure] = hours[r.heure] || []).push(r.pas); });
    var hs = Object.keys(hours).map(Number).sort(function (a, b) { return a - b; }), hst = hs.map(function (x) { return Stats.describe(hours[x]); }), top = hs[hst.map(function (x) { return x.mean; }).indexOf(Math.max.apply(null, hst.map(function (x) { return x.mean; })))];
    var K = function (t, x, s) { return h("div", null, h("dt", null, t), h("dd", null, x, s && h("small", null, " " + s))); }, parts = [["assis", post ? "Assis" : null], ["debout", "Debout sans bouger"], ["sedinc", post ? "Assis ou debout sans bouger" : "Assis ou sans bouger"], ["leger", "Activité légère"], ["modere", "Marche soutenue"], ["vig", "Activité intense"]].filter(function (x) { return c[x[0]] > 0.5 && x[1]; });
    add(box, h("p", { class: "intro" }, "Du " + dm(ds[0].date) + " au " + dm(ds[ds.length - 1].date, true) + ", l'appareil a été porté " + hm(T) + " par jour en moyenne, pendant " + pl(ds.length, "journée") + ". " + (post ? "Vous avez passé " + fmt(100 * c.assis / T, 0) + " % de ce temps assis." : "Vous êtes resté sans bouger " + fmt(100 * sed / T, 0) + " % de ce temps.")));
    add(box, h("dl", { class: "chiffres" }, K(post ? "Assis" : "Sans bouger", hm(post ? c.assis : sed), "par jour"), K("Marche soutenue ou plus", hm(mv), "par jour"), K("Pas", fmt(st, 0), "par jour"), best && K("Plus longue période sans bouger", hm(best.n), djm(best.d) + ", " + G.hhmm(best.s) + " à " + G.hhmm(best.e))));
    add(box, h("section", null, fig({ t: "Votre journée moyenne", exp: false, leg: parts.map(function (x) { return [x[1] + " : " + hm(c[x[0]]), G.CAT[x[0]][1]]; }) }, function (b) { return G.stacked(b, [{ label: "", c: c }], CK, { label: "Journée moyenne", pct: true }); })));
    ds.forEach(function (d) { d._nom = djm(d); d._sous = " "; });
    var sf = strips(ds.slice(-10), function (r) { return fmt(num(r.pas_total), 0) + " pas"; }, true); if (sf) { Array.prototype.forEach.call(sf.querySelectorAll(".nom"), function (e) { var b = e.querySelector("button"); e.textContent = b.textContent; }); add(box, h("section", null, h("h2", null, "Vos journées"), legend([["Sans bouger", "var(--i0)"], ["Activité légère", "var(--i1)"], ["Marche soutenue", "var(--i2)"], ["Activité intense", "var(--i3)"], ["Appareil posé ou non porté", "var(--inp)"]]), sf)); }
    ds.forEach(function (d) { delete d._nom; delete d._sous; });
    if (hs.length > 2) add(box, h("section", null, fig({ t: "À quelles heures marchez-vous le plus ?", s: "Nombre moyen de pas par heure. L'heure la plus active : " + top + " h.", exp: false }, function (b) { return G.columns(b, hs.map(function (x) { return x + " h"; }), hst, { label: "Pas", ci: false, h: 200, tip: function (i) { return hs[i] + " h : " + fmt(hst[i].mean, 0) + " pas"; } }); })));
    if (comment !== false) add(box, h("section", null, h("label", { class: "ch" }, h("h2", null, "Commentaire"), h("textarea", { placeholder: "Texte libre, imprimé avec le bilan s'il est rempli. Il n'est pas enregistré.", oninput: function (e) { e.target.style.height = "auto"; e.target.style.height = e.target.scrollHeight + "px"; } }))));
    add(box, h("p", { class: "note" }, "Ces mesures viennent " + (src === "telephone" ? "de l'accéléromètre d'un téléphone porté sur soi" : "d'un capteur de mouvement") + ". Elles donnent un ordre de grandeur, sans remplacer un avis médical. Quand l'appareil est posé, rien n'est compté." + (all.length > ds.length ? " " + pl(all.length - ds.length, "journée trop courte n'est pas prise en compte", "journées trop courtes ne sont pas prises en compte") + "." : "")));
    return box;
  }
  function pageBilan(v) {
    var one = PARTS.length === 1, p = PARTS.indexOf(P.bp) >= 0 ? P.bp : PARTS[0];
    add(v, h("div", { class: "rang nonimp", style: "margin-bottom:16px" }, !one && select("Participant", PARTS.map(function (x) { return [x, x]; }), p, function (x) { set("bp", x); }), btn("Imprimer ou enregistrer en PDF", function () { print(); }, "", "imp"),
      !one && btn("Imprimer les " + PARTS.length + " bilans", function () { v.textContent = ""; add(v, PARTS.map(function (x) { return bilan(x, false); })); flush(); setTimeout(function () { print(); body(); }, 80); }, "sec")));
    add(v, bilan(p));
  }

  // ------------------------------------------------------------------ tableau
  var MAIN = ["duree_port_min", "duree_sans_donnees_min", "pas_total", "temps_sedentaire_min", "temps_assis_min", "temps_debout_immobile_min", "temps_leger_min", "temps_mvpa_min", "plus_longue_periode_sed_min", "nb_interruptions_sedentarite", "cadence_pic_30min", "enmo_moyen_mg", "intensity_gradient"];
  function pageTable(v) {
    var ds = sel(), lv = P.tl || "day", ks = P.ta ? D.variables.map(function (x) { return x.k; }) : MAIN.filter(function (k) { return VAR[k]; }), gr = D.groupements, id = [{ t: "Code", g: 1, fixe: 1, x: "participant" }].concat(gr.map(function (g) { return { t: cap(g), g: 1, x: g }; })), inf = function (p) { return gr.map(function (g) { return (INFO[p] || {})[g] || ""; }); }, rows;
    if (lv === "day") { id.push({ t: "Date", g: 1, x: "date" }, { t: "Jour", g: 1, x: "jour" }, { t: "État", g: 1, x: "etat" }); rows = ds.map(function (d) { var r = [d.participant].concat(inf(d.participant), [{ v: d.date, t: dm(d.date) }, d.jour_semaine, { v: ST[status(d)][1], t: etat(ST[status(d)][0], ST[status(d)][1]) }], ks.map(function (k) { return val(d, k); })); r.go = function () { go("jour", { p: d.participant, d: d.date, s: d.source }); }; return r; }); }
    else { if (lv === "pw") id.push({ t: "Semaine", x: "semaine" }); id.push({ t: "Journées", x: "nb_jours" }); rows = Array.from(groupBy(ds, function (d) { return d.participant + (lv === "pw" ? "|" + d.semaine_etude : ""); }).values()).map(function (x) { return [x[0].participant].concat(inf(x[0].participant), lv === "pw" ? [x[0].semaine_etude] : [], [x.length], ks.map(function (k) { var m = mean(x, k); return isFinite(m) ? m : null; })); }); }
    rows.sort(function (a, b) { return a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0; });
    var csv = function () { var q = function (x) { x = x && typeof x === "object" ? x.v : x; if (x === null || x === undefined) return ""; if (typeof x === "number") return String(Math.round(x * 1e4) / 1e4).replace(".", ","); x = String(x); if (/^[=+\-@]/.test(x)) x = "'" + x; return /[;"\n]/.test(x) ? '"' + x.replace(/"/g, '""') + '"' : x; }; var sfx = function (k) { return k + (S.norm && VAR[k].norm ? "_pour_8h" : ""); };
      G.save(new Blob(["\ufeff" + [id.map(function (c) { return c.x; }).concat(ks.map(sfx)).join(";")].concat(rows.map(function (r) { return r.map(q).join(";"); })).join("\r\n")], { type: "text/csv;charset=utf-8" }), "acceleroap_" + S.src + "_" + { day: "jours", part: "participants", pw: "participants_semaines" }[lv] + ".csv"); };
    add(v, h("div", { class: "bloc" }, h("div", { class: "rang", style: "margin-bottom:14px" }, select("Une ligne par", [["day", "journée"], ["part", "participant"]].concat(WEEKS.length > 1 ? [["pw", "participant et semaine"]] : []), lv, function (x) { set("tl", x); }), choix([["", "Variables principales"], ["1", "Toutes"]], P.ta ? "1" : "", function (x) { set("ta", x); }, "Colonnes"), h("span", { class: "pousse" }), btn("Enregistrer en CSV", csv, "sec", "bas")),
      rows.length ? table(id.concat(ks.map(function (k) { return { t: vlab(k), large: 1, def: VAR[k].def }; })), rows) : empty("Aucune journée dans la sélection"), h("p", { class: "aide" }, "Cliquez sur un en-tête pour trier" + (lv === "day" ? ", sur une ligne pour ouvrir la journée" : "") + ". Le format « participant et semaine » convient à un modèle mixte dans R ou Jamovi.")));
  }

  // ------------------------------------------------------------------ navigation
  function register(p) { var i = pages.findIndex(function (x) { return x.id === p.id; }); if (i >= 0) pages[i] = Object.assign(pages[i], p); else if (p.avant) pages.splice(pages.findIndex(function (x) { return x.id === p.avant; }), 0, p); else pages.push(p); }
  [{ id: "accueil", t: "Vue d'ensemble", ico: "accueil", grp: "Étude", f: pageHome, sous: headline }, { id: "suivi", t: "Suivi du recueil", ico: "suivi", grp: "Étude", f: pageSuivi, sous: "Ce qui a été reçu, et ce qui demande votre attention.", src: true },
    { id: "jour", t: "Journée", ico: "jour", grp: "Résultats", f: pageJour, sous: "Le détail d'une journée, minute par minute." }, { id: "desc", t: "Description", ico: "desc", grp: "Résultats", f: pageDesc, filtres: true, norm: true, sous: "Répartition du temps, variables et profil horaire." },
    { id: "comp", t: "Groupes et évolution", ico: "comp", grp: "Résultats", f: pageComp, filtres: true, norm: true, sous: "Différences entre groupes et changements au fil des semaines." }, { id: "accord", t: "Téléphone et Axivity", ico: "accord", grp: "Résultats", f: pageAccord, filtres: true, norm: true, source: false, sous: "Les deux appareils mesurent-ils la même chose ?" },
    { id: "bilan", t: "Bilan individuel", ico: "bilan", grp: "Résultats", f: pageBilan, sous: "Une page claire, à remettre au participant." }, { id: "table", t: "Tableau", ico: "table", grp: "Résultats", f: pageTable, filtres: true, norm: true, sous: "Toutes les valeurs, à trier ou à exporter." }].forEach(register);
  function cur() { return pages.filter(function (p) { return p.id === page; })[0]; }
  function canGo(id) { return pages.some(function (p) { return p.id === id; }); }
  function rail() {
    var r = $("rail"), last = ""; r.textContent = "";
    add(r, h("div", { class: "marque", html: '<svg viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="7" fill="#fff" fill-opacity=".1"/><rect x="5" y="13" width="7" height="6" fill="#8fb7e0"/><rect x="13" y="10" width="4" height="12" fill="#f2bd45"/><rect x="18" y="6" width="3" height="20" fill="#f0743a"/><rect x="22" y="13" width="5" height="6" fill="#8fb7e0"/></svg>AccéléroAP' }));
    add(r, h("div", { class: "etude" }, D && D.titre || hooks.titre && hooks.titre() || ""));
    var n = D ? alerts().filter(function (a) { return a.k !== "neu"; }).length : 0;
    pages.forEach(function (p) { var full = !!(D && D.jours.length); if (p.data !== false && !full || p.vide && full) return; if (p.grp !== last) { last = p.grp; add(r, h("div", { class: "groupe" }, p.grp)); } add(r, h("button", { type: "button", "aria-current": p.id === page ? "page" : null, onclick: function () { go(p.id); } }, ico(p.ico), p.t, p.id === "suivi" && n > 0 && h("span", { class: "n", title: "points à vérifier" }, n))); });
    add(r, h("div", { class: "pied" }, D ? "Données du " + D.genere_le : "", h("br"), "Version " + (D ? D.version : hooks.version ? hooks.version() : "")));
  }
  function head() {
    var p = cur(), e = $("tete"); e.textContent = ""; if (!p) return; var s = typeof p.sous === "function" ? p.sous() : p.sous;
    add(e, h("div", { class: "t" }, h("h1", null, p.t), s && h("p", null, s))); var a = h("div", { class: "actions" }); if (p.src && SOURCES.length > 1) add(a, choix(SOURCES.map(function (s) { return [s, SRC[s]]; }), S.src, function (v) { S.src = v; render(); }, "Appareil")); if (hooks.actions) add(a, hooks.actions(p)); add(e, a); document.title = p.t + " – AccéléroAP";
  }
  function body() { var v = $("vue"), y = scrollY, p = cur(); if (!p) return; $("bulle").hidden = true; v.textContent = ""; todraw = []; p.f(v); flush(); if (scrollY !== y) scrollTo(0, y); }
  function render(keep) { rail(); head(); filters(); body(); if (!keep) scrollTo(0, 0); }
  function go(id, params) { if (!canGo(id)) return; if (hooks.quitter && hooks.quitter() === false) return; if (params) Object.assign(P, params); page = id; if (location.hash !== "#/" + id) history.pushState(null, "", "#/" + id); render(); $("vue").focus({ preventScroll: true }); }
  addEventListener("popstate", function () { var id = location.hash.slice(2); if (canGo(id) && id !== page) { page = id; render(); } });

  function start() {   // fichier autonome : données dans la page
    setData(DATA);
    if (VUE === "bilan") { document.body.className = "seul"; pages = pages.filter(function (p) { return p.id === "bilan"; }); page = "bilan"; $("tete").hidden = true; body(); document.title = "Bilan " + PARTS[0]; return; }
    if (!D.jours.length) { $("vue").appendChild(empty("Aucune donnée analysée")); return; }
    if (!D.accord.length) pages = pages.filter(function (p) { return p.id !== "accord"; });
    var id = location.hash.slice(2); page = canGo(id) ? id : "accueil"; render(true);
  }
  return { $: $, h: h, add: add, btn: btn, msg: msg, ico: ico, etat: etat, choix: choix, select: select, table: table, empty: empty, fmt: fmt, pl: pl, dm: dm, djm: djm, say: say, register: register, hooks: hooks, go: go, render: render, body: body, rail: rail, head: head, setData: setData, start: start,
    data: function () { return D; }, page: function () { return page; }, setPage: function (p) { page = p; }, parts: function () { return PARTS; }, params: P };
})();
if (DATA) App.start();
