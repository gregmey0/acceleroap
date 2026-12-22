/* Graphiques d'AccéléroAP : SVG dessiné sans dépendance, lisible à l'écran, à l'impression et à
 * l'export (SVG, PNG 300 ppp). Chaque marque porte son explication (survol et lecteurs d'écran). */
var G = (function () {
  "use strict";
  var NS = "http://www.w3.org/2000/svg";
  var CAT = {
    assis: ["Assis", "var(--p1)"], debout: ["Debout immobile", "var(--p2)"], sedinc: ["Sédentaire, posture inconnue", "var(--i0)"],
    leger: ["Léger", "var(--i1)"], modere: ["Modéré", "var(--i2)"], vig: ["Vigoureux", "var(--i3)"],
    nonporte: ["Non porté", "var(--inp)"], sansdon: ["Sans données", "var(--trait2)"]
  };
  // codes de minute : 0-3 intensité, 4 non porté, 5 téléphone posé, 6 incomplète, 255 rien
  var CODE = { 0: "var(--i0)", 1: "var(--i1)", 2: "var(--i2)", 3: "var(--i3)", 4: "var(--inp)", 5: "var(--ipo)", 6: "var(--trait)" };
  var CODE_TXT = { 0: "sédentaire", 1: "léger", 2: "modéré", 3: "vigoureux", 4: "non porté", 5: "téléphone posé", 6: "minute incomplète", 255: "aucune donnée" };
  var SERIES = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)", "var(--s6)"];

  function s(tag, at, txt) {
    var e = document.createElementNS(NS, tag);
    for (var k in at) if (at[k] !== null && at[k] !== undefined) e.setAttribute(k, at[k]);
    if (txt !== undefined) e.textContent = txt;
    return e;
  }
  function fmt(v, dec) {
    if (v === null || v === undefined || !isFinite(v)) return "–";
    if (dec === undefined) { var a = Math.abs(v); dec = Math.abs(v - Math.round(v)) < 1e-9 || a >= 100 ? 0 : a >= 10 ? 1 : 2; }
    var t = Number(v).toLocaleString("fr-FR", { minimumFractionDigits: dec, maximumFractionDigits: dec });
    return t.replace(/^-(?=[0,\s]*$)/, "").replace("-", "−");
  }
  // nombre de décimales selon l'unité : inutile d'écrire 4,43 min ou 312,6 pas
  function fu(v, u) { return fmt(v, u === "pas" || u === "n" && Math.abs(v) >= 10 ? 0 : u === "min" ? (Math.abs(v) < 10 ? 1 : 0) : undefined); }
  function ticks(lo, hi, n) {
    if (!(hi > lo)) hi = lo + 1;
    var raw = (hi - lo) / (n || 5), p = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / p;
    var st = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p, out = [];
    for (var v = Math.floor(lo / st) * st; v <= hi + st * 0.999; v += st) out.push(Math.abs(v) < st * 1e-9 ? 0 : v);
    return out;
  }
  function tk1(tk) { var st = Math.abs(tk[1] - tk[0]) || 1, d = st >= 1 && Math.abs(st - Math.round(st)) < 1e-9 ? 0 : st >= 0.1 ? 1 : 2; if (st === 2.5 || st === 0.25) d = st > 1 ? 1 : 2; return function (v) { return fmt(v, d); }; }
  function domain(all) {
    all = all.filter(function (v) { return v !== null && isFinite(v); }); if (!all.length) return [0, 1];
    var lo = Math.min.apply(null, all), hi = Math.max.apply(null, all);
    if (lo >= 0 && lo < 0.45 * hi || lo < 0 && hi > 0) return [Math.min(0, lo), hi];
    var pad = (hi - lo) * 0.12 || Math.abs(hi) * 0.05 || 1; return [lo - pad, hi + pad];
  }
  function noZero(g, tk, x, y) { if (tk[0] > 0) g.appendChild(text(x, y, "L'axe ne commence pas à 0", { a: "end", s: 12, b: "auto", c: "var(--encre3)" })); }
  function lin(d0, d1, r0, r1) { var k = (r1 - r0) / ((d1 - d0) || 1); return function (v) { return r0 + (v - d0) * k; }; }
  function text(x, y, t, o) {
    o = o || {};
    return s("text", { x: x, y: y, "text-anchor": o.a || "start", "font-size": o.s || 13, "font-weight": o.w || 400,
      fill: o.c || "var(--encre2)", "dominant-baseline": o.b || "middle", transform: o.r ? "rotate(" + o.r + " " + x + " " + y + ")" : null }, t);
  }
  function measure(t, size) { return String(t).length * (size || 13) * 0.6; }
  function svg(w, h, label) { return s("svg", { class: "g", viewBox: "0 0 " + w + " " + h, width: w, height: h, role: "img", "aria-label": label || "" }); }
  function tip(e, t) { e.setAttribute("data-tip", t); return e; }
  function width(box, min) { return Math.max(min || 320, Math.round(box.clientWidth || box.parentElement && box.parentElement.clientWidth || 800)); }
  function hline(x0, x1, y, c, d) { return s("line", { x1: x0, x2: x1, y1: y, y2: y, stroke: c || "var(--trait2)", "stroke-width": d ? 1.5 : 1, "stroke-dasharray": d || null }); }
  function vline(x, y0, y1, c, d) { return s("line", { x1: x, x2: x, y1: y0, y2: y1, stroke: c || "var(--trait2)", "stroke-width": d ? 1.5 : 1, "stroke-dasharray": d || null }); }
  function dot(x, y, r, c, o) { o = o || {}; return s("circle", { cx: x, cy: y, r: r, fill: c, stroke: o.ring === false ? "none" : "var(--surface)", "stroke-width": o.ring === false ? 0 : 2, "fill-opacity": o.op || null }); }
  function ci(g, horizontal, pos, a, b, c) {   // intervalle de confiance
    if (!isFinite(a) || !isFinite(b)) return;
    g.appendChild(horizontal ? s("line", { x1: a, x2: b, y1: pos, y2: pos, stroke: c, "stroke-width": 3, "stroke-linecap": "round" })
      : s("line", { x1: pos, x2: pos, y1: a, y2: b, stroke: c, "stroke-width": 3, "stroke-linecap": "round" }));
  }

  // axe vertical avec grille
  function yaxis(g, y, tk, L, R, label, H0, H1) {
    var f = tk1(tk); tk.forEach(function (v) { g.appendChild(hline(L, R, y(v), v === 0 ? "var(--encre3)" : "var(--trait2)")); g.appendChild(text(L - 8, y(v), f(v), { a: "end" })); });
    if (label) g.appendChild(text(L - 8, H0 - 16, label, { a: "start", b: "auto" })).setAttribute("x", 0);
  }

  /* Une ligne par participant : jours en points clairs, moyenne en point plein, IC 95 %. */
  function dotRows(box, rows, o) {
    var W = width(box), rh = 26, L = Math.min(190, Math.max.apply(null, rows.map(function (r) { return measure(r.label, 14); })) + 18), Rm = 62, T = 8, H = T + rows.length * rh + 48;
    var all = []; rows.forEach(function (r) { all = all.concat(r.vals.map(function (v) { return v.v; }), [r.mean]); });
    var dm = domain(all), tk = ticks(dm[0], dm[1], 6), x = lin(tk[0], tk[tk.length - 1], L, W - Rm), g = svg(W, H, o.label);
    tk.forEach(function (v) { g.appendChild(vline(x(v), T, H - 42, v === 0 ? "var(--encre3)" : "var(--trait2)")); g.appendChild(text(x(v), H - 31, tk1(tk)(v), { a: "middle" })); });
    g.appendChild(text((L + W - Rm) / 2, H - 5, o.label, { a: "middle", b: "auto" }));
    rows.forEach(function (r, i) {
      var y = T + rh * (i + 0.5);
      g.appendChild(text(L - 12, y, r.label, { a: "end", s: 14, c: "var(--encre)" }));
      if (isFinite(r.lo)) ci(g, true, y, Math.max(L, x(Math.max(r.lo, tk[0]))), Math.min(W - Rm, x(Math.min(r.hi, tk[tk.length - 1]))), "color-mix(in srgb, " + r.color + " 35%, white)");
      r.vals.forEach(function (v) { g.appendChild(tip(dot(x(v.v), y, 4, r.color, { ring: false, op: 0.4 }), v.tip)); });
      g.appendChild(tip(dot(x(r.mean), y, 6.5, r.color), r.tip));
      g.appendChild(text(W - Rm + 12, y, fmt(r.mean), { s: 14, w: 600, c: "var(--encre)" }));
    });
    return g;
  }

  /* Groupes : participants en points, moyenne et IC 95 %. Appariés : segments reliant la même personne. */
  function groups(box, gs, o) {
    var W = Math.min(width(box), 240 + gs.length * 170), H = 330, L = 58, R = 16, T = 34, B = 38;
    var all = []; gs.forEach(function (q) { all = all.concat(q.pts.map(function (p) { return p.v; }), [q.lo, q.hi].filter(isFinite)); });
    var dm = domain(all), tk = ticks(dm[0], dm[1], 5), y = lin(tk[0], tk[tk.length - 1], H - B, T), g = svg(W, H, o.label);
    yaxis(g, y, tk, L, W - R, o.label, T); noZero(g, tk, W - R, T - 16); g.style.maxWidth = W + "px";
    var bw = (W - L - R) / gs.length, cx = function (i) { return L + bw * (i + 0.5); };
    if (o.paired) {
      for (var i = 0; i + 1 < gs.length; i++) {
        var nxt = {}; gs[i + 1].pts.forEach(function (p) { nxt[p.id] = p.v; });
        gs[i].pts.forEach(function (p) { if (nxt[p.id] !== undefined) g.appendChild(s("line", { x1: cx(i) - 14, y1: y(p.v), x2: cx(i + 1) - 14, y2: y(nxt[p.id]), stroke: "var(--encre3)", "stroke-opacity": 0.45, "stroke-width": 1.5 })); });
      }
    }
    gs.forEach(function (q, i) {
      var n = q.pts.length;
      q.pts.forEach(function (p, j) { var dx = o.paired ? -14 : -30 + (n > 1 ? 32 * ((j * 7) % n) / n : 16); g.appendChild(tip(dot(cx(i) + dx, y(p.v), 4.5, q.color, { ring: false, op: 0.5 }), p.id + " : " + fmt(p.v) + (o.unit ? " " + o.unit : ""))); });
      ci(g, false, cx(i) + 20, y(q.lo), y(q.hi), q.color);
      g.appendChild(tip(dot(cx(i) + 20, y(q.mean), 7, q.color), q.label + "\nmoyenne " + fmt(q.mean) + "\nIC 95 % " + fmt(q.lo) + " à " + fmt(q.hi) + "\nn = " + n));
      g.appendChild(text(cx(i) + 32, y(q.mean), fmt(q.mean), { s: 14, w: 600, c: "var(--encre)" }));
      g.appendChild(text(cx(i), H - 20, q.label, { a: "middle", s: 14, c: "var(--encre)" }));
      g.appendChild(text(cx(i), H - 4, "n = " + n, { a: "middle", b: "auto", s: 12.5 }));
    });
    return g;
  }

  /* Évolution : moyennes et IC 95 % par semaine, trajectoires individuelles en filigrane. */
  function lines(box, xs, series, o) {
    var W = width(box), H = 340, L = 58, T = 34, B = 34, R = 20 + Math.min(150, Math.max.apply(null, series.map(function (q) { return measure(q.label, 14); })) + 16);
    var all = []; series.forEach(function (q) { q.st.forEach(function (d) { if (d.n) all.push(d.mean); if (d.n > 1) all.push(d.lo, d.hi); }); (q.ind || []).forEach(function (p) { all = all.concat(p.v.filter(function (v) { return v !== null; })); }); });
    var dm = domain(all), tk = ticks(dm[0], dm[1], 5), y = lin(tk[0], tk[tk.length - 1], H - B, T), g = svg(W, H, o.label);
    yaxis(g, y, tk, L, W - R, o.label, T); noZero(g, tk, W - R, T - 16);
    var x = function (i) { return xs.length > 1 ? L + 34 + (W - L - R - 60) * i / (xs.length - 1) : (L + W - R) / 2; };
    xs.forEach(function (t, i) { g.appendChild(text(x(i), H - 14, t, { a: "middle" })); });
    var path = function (vals) { var d = "", pen = false; vals.forEach(function (v, i) { if (v === null || !isFinite(v)) return; d += (pen ? "L" : "M") + x(i).toFixed(1) + " " + y(v).toFixed(1); pen = true; }); return d; };
    series.forEach(function (q) { (q.ind || []).forEach(function (p) { g.appendChild(s("path", { d: path(p.v), fill: "none", stroke: q.color, "stroke-opacity": 0.22, "stroke-width": 1.5 })); }); });
    var ends = [];
    series.forEach(function (q, k) {
      var dx = (k - (series.length - 1) / 2) * 9;
      g.appendChild(s("path", { d: path(q.st.map(function (d) { return d.n ? d.mean : null; })), fill: "none", stroke: q.color, "stroke-width": 2.5, "stroke-linejoin": "round", transform: "translate(" + dx + " 0)" }));
      var last = null;
      q.st.forEach(function (d, i) {
        if (!d.n) return; last = y(d.mean);
        if (d.n > 1) ci(g, false, x(i) + dx, y(d.lo), y(d.hi), q.color);
        g.appendChild(tip(dot(x(i) + dx, y(d.mean), 6, q.color), q.label + ", " + xs[i] + "\nmoyenne " + fmt(d.mean) + (o.unit ? " " + o.unit : "") + (d.n > 1 ? "\nIC 95 % " + fmt(d.lo) + " à " + fmt(d.hi) : "") + "\nn = " + d.n));
      });
      if (last !== null) ends.push({ y: last, q: q });
    });
    ends.sort(function (a, b) { return a.y - b.y; });
    for (var i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 18) ends[i].y = ends[i - 1].y + 18;
    ends.forEach(function (e) { g.appendChild(text(W - R + 10, e.y, e.q.label, { s: 14, w: 600, c: "var(--encre)" })); });
    return g;
  }

  /* Forêt : tailles d'effet et IC 95 % pour de nombreuses variables. */
  function forest(box, rows, o) {
    var W = width(box, 560), rh = 24, L = Math.min(W * 0.4, Math.max.apply(null, rows.map(function (r) { return measure(r.label, 13.5); })) + 16), Rm = 128, T = 26, H = T + rows.length * rh + 40;
    var m = 1; rows.forEach(function (r) { if (!r.head) m = Math.max(m, Math.min(3, Math.abs(r.lo)), Math.min(3, Math.abs(r.hi))); });
    m = Math.ceil(m * 2) / 2; var x = lin(-m, m, L, W - Rm), g = svg(W, H, o.label);
    ticks(-m, m, 6).filter(function (v) { return Math.abs(v) <= m + 1e-9; }).forEach(function (v) { g.appendChild(vline(x(v), T - 4, H - 34, v === 0 ? "var(--encre2)" : "var(--trait2)")); g.appendChild(text(x(v), H - 22, fmt(v), { a: "middle" })); });
    g.appendChild(text((L + W - Rm) / 2, H - 4, o.label, { a: "middle", b: "auto" }));
    g.appendChild(text(x(0) - 10, 10, o.left, { a: "end" })); g.appendChild(text(x(0) + 10, 10, o.right));
    rows.forEach(function (r, i) {
      var y = T + rh * (i + 0.5);
      if (r.head) { g.appendChild(text(0, y, r.label, { s: 13.5, w: 700, c: "var(--encre)" })); return; }
      g.appendChild(text(L - 12, y, r.label, { a: "end", s: 13.5, c: "var(--encre)" }));
      if (!isFinite(r.g)) { g.appendChild(text(W - Rm + 10, y, "–")); return; }
      var col = r.lo > 0 || r.hi < 0 ? "var(--accent)" : "var(--encre3)";
      ci(g, true, y, x(Math.max(-m, r.lo)), x(Math.min(m, r.hi)), col);
      g.appendChild(tip(dot(x(Math.max(-m, Math.min(m, r.g))), y, 5.5, col), r.tip));
      g.appendChild(text(W - Rm + 10, y, fmt(r.g, 2) + " [" + fmt(r.lo, 1) + " ; " + fmt(r.hi, 1) + "]", { s: 13 }));
    });
    return g;
  }

  /* Répartition du temps : une barre par ligne. */
  function stacked(box, rows, keys, o) {
    var W = width(box), rh = rows.length > 14 ? 26 : 34, bh = rh - 8, L = Math.min(210, Math.max.apply(null, rows.map(function (r) { return measure(r.label, 14); })) + 18), Rm = 70, T = 4, H = T + rows.length * rh + 26;
    var tot = rows.map(function (r) { return keys.reduce(function (a, k) { return a + (r.c[k] || 0); }, 0); }), mx = o.pct ? 100 : Math.max.apply(null, tot) || 1, g = svg(W, H, o.label);
    var x = lin(0, mx, L, W - Rm);
    (o.pct ? [0, 25, 50, 75, 100] : ticks(0, mx / 60, 6).filter(function (v) { return v * 60 <= mx * 1.001; })).forEach(function (v) { var q = o.pct ? v : v * 60; g.appendChild(vline(x(q), T, H - 22)); g.appendChild(text(x(q), H - 9, o.pct ? v + " %" : fmt(v) + " h", { a: "middle" })); });
    rows.forEach(function (r, i) {
      var y = T + rh * i + 4, c = x(0), t = tot[i];
      g.appendChild(text(L - 12, y + bh / 2, r.label, { a: "end", s: 14, c: "var(--encre)" }));
      keys.forEach(function (k) {
        var v = r.c[k] || 0; if (!v || !t) return; var w = x(o.pct ? 100 * v / t : v) - x(0);
        if (w > 0.6) g.appendChild(tip(s("rect", { x: c, y: y, width: Math.max(0.6, w - (w > 5 ? 2 : 0)), height: bh, rx: w > 8 ? 3 : 0, fill: CAT[k][1] }), r.label + "\n" + CAT[k][0] + " : " + hm(v) + " (" + fmt(100 * v / t, 0) + " %)"));
        if (w > 58) { var light = k === "leger" || k === "nonporte" || k === "sansdon"; g.appendChild(text(c + 7, y + bh / 2 + 0.5, o.pct ? fmt(100 * v / t, 0) + " %" : hm(v), { s: 12.5, w: 600, c: light ? "var(--encre)" : "#fff" })); }
        c += w;
      });
      g.appendChild(text(W - Rm + 10, y + bh / 2, hm(t), { s: 13.5 }));
    });
    return g;
  }
  function donut(box, c, keys, center) {
    var S = 230, g = svg(S, S, "Répartition du temps"), t = keys.reduce(function (a, k) { return a + (c[k] || 0); }, 0), a0 = -Math.PI / 2, R = 108, r = 70;
    keys.forEach(function (k) {
      var v = c[k] || 0; if (!v) return; var a1 = a0 + 2 * Math.PI * Math.min(0.99999, v / t), big = a1 - a0 > Math.PI ? 1 : 0, P = function (a, q) { return (S / 2 + q * Math.cos(a)).toFixed(2) + " " + (S / 2 + q * Math.sin(a)).toFixed(2); };
      g.appendChild(tip(s("path", { d: "M" + P(a0, R) + "A" + R + " " + R + " 0 " + big + " 1 " + P(a1, R) + "L" + P(a1, r) + "A" + r + " " + r + " 0 " + big + " 0 " + P(a0, r) + "Z", fill: CAT[k][1], stroke: "var(--surface)", "stroke-width": 2 }), CAT[k][0] + " : " + hm(v) + " (" + fmt(100 * v / t, 0) + " %)"));
      a0 = a1;
    });
    g.appendChild(text(S / 2, S / 2 - 8, center || hm(t), { a: "middle", s: 24, w: 700, c: "var(--encre)" })); g.appendChild(text(S / 2, S / 2 + 16, "par jour", { a: "middle" }));
    g.style.maxWidth = S + "px"; return g;
  }

  /* Colonnes par heure avec IC, ou une ligne par série. */
  function columns(box, xs, st, o) {
    var W = width(box), H = o.h || 280, L = 58, R = 12, T = 34, B = 26, vals = st.map(function (d) { return d.n ? d.mean : 0; }), hi = Math.max.apply(null, vals.concat(st.map(function (d) { return d.n > 2 && o.ci !== false ? Math.min(d.hi, 2 * Math.max.apply(null, vals)) : 0; })));
    var tk = ticks(0, hi || 1, 4), y = lin(0, tk[tk.length - 1], H - B, T), g = svg(W, H, o.label), bw = (W - L - R) / xs.length, w = Math.min(28, bw * 0.66);
    yaxis(g, y, tk, L, W - R, o.label, T);
    xs.forEach(function (t, i) {
      var cx = L + bw * (i + 0.5), d = st[i], h = H - B - y(vals[i]);
      if (h > 0.5) { var rr = Math.min(4, h, w / 2); g.appendChild(tip(s("path", { d: "M" + (cx - w / 2) + " " + (H - B) + "v" + -(h - rr) + "q0 " + -rr + " " + rr + " " + -rr + "h" + (w - 2 * rr) + "q" + rr + " 0 " + rr + " " + rr + "v" + (h - rr) + "z", fill: o.color || "var(--accent)" }), o.tip ? o.tip(i) : t + " : " + fmt(d.mean) + (o.unit ? " " + o.unit : "") + (d.n > 1 ? "\nIC 95 % " + fmt(d.lo) + " à " + fmt(d.hi) + "\nn = " + d.n : ""))); }
      if (d.n > 2 && o.ci !== false) g.appendChild(s("line", { x1: cx, x2: cx, y1: y(Math.max(0, d.lo)), y2: Math.max(T, y(d.hi)), stroke: "var(--encre)", "stroke-width": 1.5 }));
      if (bw > 26 || i % 2 === 0) g.appendChild(text(cx, H - 10, t, { a: "middle", s: 12.5 }));
    });
    return g;
  }

  /* Bland-Altman : écart (téléphone − Axivity) selon la moyenne des deux mesures. */
  function bland(box, pts, b, o) {
    var W = width(box), H = 360, L = 62, R = 150, T = 34, B = 44;
    var ys = pts.map(function (p) { return p.d; }).concat([0]); if (isFinite(b.upper)) ys.push(b.llo, b.uhi);
    var xs = pts.map(function (p) { return p.m; }), ty = ticks(Math.min.apply(null, ys), Math.max.apply(null, ys), 5), lo = Math.min.apply(null, xs), hi = Math.max.apply(null, xs), tx = ticks(lo, hi, 5);
    var y = lin(ty[0], ty[ty.length - 1], H - B, T), x = lin(tx[0], tx[tx.length - 1], L + 8, W - R - 8), g = svg(W, H, o.label);
    yaxis(g, y, ty, L, W - R, o.label, T);
    tx.forEach(function (v) { g.appendChild(text(x(v), H - B + 16, tk1(tx)(v), { a: "middle" })); });
    g.appendChild(text((L + W - R) / 2, H - 6, o.xlabel, { a: "middle", b: "auto" }));
    if (isFinite(b.upper)) {
      [[b.llo, b.lhi], [b.blo, b.bhi], [b.ulo, b.uhi]].forEach(function (q, i) { g.appendChild(s("rect", { x: L, width: W - R - L, y: y(q[1]), height: Math.max(1, y(q[0]) - y(q[1])), fill: i === 1 ? "var(--s1)" : "var(--encre3)", "fill-opacity": i === 1 ? 0.13 : 0.1 })); });
      var ly = [b.upper, b.bias, b.lower].map(y);                          // étiquettes : jamais l'une sur l'autre
      ly[0] = Math.min(ly[0], ly[1] - 36); ly[2] = Math.max(ly[2], ly[1] + 36);
      if (ly[2] > H - 12) { ly[2] = H - 12; ly[1] = Math.min(ly[1], ly[2] - 36); ly[0] = Math.min(ly[0], ly[1] - 36); }
      if (ly[0] < 14) { ly[0] = 14; ly[1] = Math.max(ly[1], ly[0] + 36); ly[2] = Math.max(ly[2], ly[1] + 36); }
      [["Limite haute", b.upper, 1], ["Biais", b.bias, 0], ["Limite basse", b.lower, 1]].forEach(function (q, i) {
        g.appendChild(hline(L, W - R, y(q[1]), q[2] ? "var(--encre2)" : "var(--s1)", q[2] ? "6 4" : null)).setAttribute("stroke-width", q[2] ? 1.5 : 2);
        g.appendChild(text(W - R + 10, ly[i] - 7, q[0], { s: 13 })); g.appendChild(text(W - R + 10, ly[i] + 9, (q[1] > 0 ? "+" : "") + fu(q[1], o.unit), { s: 14, w: 700, c: "var(--encre)" }));
      });
    }
    pts.forEach(function (p) { g.appendChild(tip(dot(x(p.m), y(p.d), 5.5, "var(--s1)"), p.tip)); });
    return g;
  }
  function identity(box, pts, o) {
    var W = Math.min(width(box), 420), H = W * 0.9, L = 58, R = 14, T = 34, B = 44, all = []; pts.forEach(function (p) { all.push(p.x, p.y); });
    var dm = domain(all), tk = ticks(dm[0], dm[1], 5), x = lin(tk[0], tk[tk.length - 1], L, W - R), y = lin(tk[0], tk[tk.length - 1], H - B, T), g = svg(W, H, o.label);
    yaxis(g, y, tk, L, W - R, (o.yname || "Téléphone") + (o.unit ? " (" + o.unit + ")" : ""), T);
    tk.forEach(function (v) { g.appendChild(vline(x(v), T, H - B)); g.appendChild(text(x(v), H - B + 16, tk1(tk)(v), { a: "middle" })); });
    g.appendChild(text((L + W - R) / 2, H - 6, (o.xname || "Capteur") + (o.unit ? " (" + o.unit + ")" : ""), { a: "middle", b: "auto" }));
    g.style.maxWidth = W + "px";
    g.appendChild(s("line", { x1: x(tk[0]), y1: y(tk[0]), x2: x(tk[tk.length - 1]), y2: y(tk[tk.length - 1]), stroke: "var(--encre2)", "stroke-width": 1.5, "stroke-dasharray": "6 4" }));
    pts.forEach(function (p) { g.appendChild(tip(dot(x(p.x), y(p.y), 5.5, "var(--s1)"), p.tip)); });
    return g;
  }
  // nuage de points autour de zéro (contrôle d'un modèle)
  function scatter(box, pts, o) {
    var W = width(box), H = 280, L = 62, R = 14, T = 34, B = 44, xs = pts.map(function (p) { return p.x; }), ys = pts.map(function (p) { return p.y; }), m = Math.max.apply(null, ys.map(Math.abs)) || 1, ty = ticks(-m, m, 5), tx = ticks(Math.min.apply(null, xs), Math.max.apply(null, xs), 5), y = lin(ty[0], ty[ty.length - 1], H - B, T), x = lin(tx[0], tx[tx.length - 1], L + 8, W - R - 8), g = svg(W, H, o.label);
    yaxis(g, y, ty, L, W - R, o.label, T); tx.forEach(function (v) { g.appendChild(text(x(v), H - B + 16, tk1(tx)(v), { a: "middle" })); }); g.appendChild(text((L + W - R) / 2, H - 6, o.xlabel, { a: "middle", b: "auto" }));
    pts.forEach(function (p) { g.appendChild(tip(dot(x(p.x), y(p.y), 4.5, "var(--s1)", { op: 0.75 }), p.tip)); }); return g;
  }
  /* Deux appareils le même jour : une bande d'intensité chacun, puis les deux signaux superposés.
   * d : {s, n, tel, ref} ; o : {k: "enmo"|"mad"|"pas", unit, a, b: minutes comparées, why(i), sel(début, fin)}. */
  function pair(box, d, o) {
    var W = width(box), L = 84, R = 12, y1 = 78, H = 330, B = 26, k = o.k, used = d.n ? [d.n, 0] : [0, 1], i, mx = k === "pas" ? 60 : 60;
    for (i = 0; i < d.n; i++) if (d.tel.code[i] < 6 || d.ref.code[i] < 6) { used[0] = Math.min(used[0], i); used[1] = i + 1; }
    if (o.zoom) { var z = [d.n, 0]; for (i = 0; i < d.n; i++) if (o.a[i] || o.b[i]) { z[0] = Math.min(z[0], i); z[1] = i + 1; } if (z[1] > z[0]) used = [Math.max(used[0], z[0] - 10), Math.min(used[1], z[1] + 10)]; }
    var i0 = used[0], i1 = used[1], st = d.s + i0, en = d.s + i1, vals = []; for (i = i0; i < i1; i++) [d.tel, d.ref].forEach(function (q) { if (q.code[i] < 6) vals.push(q[k][i]); });
    vals.sort(function (a, b) { return a - b; }); mx = Math.max(mx, (vals[Math.floor(vals.length * 0.998)] || 0) * 1.08);
    var tk = ticks(0, mx, 4), top = tk[tk.length - 1], y = lin(0, top, H - B, y1 + 20), x = lin(st, en, L, W - R), g = svg(W, H, o.label);
    [["Téléphone", d.tel, 4], ["Capteur", d.ref, 30]].forEach(function (q) {
      g.appendChild(text(L - 8, q[2] + 11, q[0], { a: "end" })); g.appendChild(s("rect", { x: L, y: q[2], width: W - R - L, height: 22, fill: "var(--isd)" }));
      runs(i1 - i0, function (j) { return q[1].code[i0 + j]; }).forEach(function (r) { if (r[2] !== 255) g.appendChild(s("rect", { x: x(st + r[0]), y: q[2], width: x(st + r[1]) - x(st + r[0]) + 0.3, height: 22, fill: CODE[r[2]] })); });
    });
    runs(i1 - i0, function (j) { return !(o.a[i0 + j] || o.b[i0 + j]); }).forEach(function (r) { if (r[2]) g.appendChild(s("rect", { x: x(st + r[0]), y: y1 + 20, width: x(st + r[1]) - x(st + r[0]) + 0.3, height: H - B - y1 - 20, fill: "var(--trait2)" })); });
    yaxis(g, y, tk, L, W - R, null, y1); g.appendChild(text(0, y1 + 4, o.name, { b: "auto" })); hours(g, st, en, x, H - B, H - 8);
    [[d.ref, o.b, "var(--s2)"], [d.tel, o.a, "var(--s1)"]].forEach(function (q) {
      [false, true].forEach(function (on) {
        var p = "", pen = false; for (var j = i0; j < i1; j++) { if (q[0].code[j] >= 6 || !!q[1][j] !== on) { pen = false; continue; } var X = x(d.s + j + 0.5).toFixed(1), Y = y(Math.min(q[0][k][j], top)).toFixed(1); p += pen ? "L" + X + " " + Y : "M" + X + " " + Y + "h0.01"; pen = true; }
        g.appendChild(s("path", { d: p, fill: "none", stroke: q[2], "stroke-width": on ? 1.8 : 1.2, "stroke-opacity": on ? 1 : 0.35, "stroke-linejoin": "round", "stroke-linecap": "round" }));
      });
    });
    var band = s("rect", { y: 0, height: H - B, fill: "var(--ale)", "fill-opacity": 0.18, visibility: "hidden" }), cur = vline(0, 0, H - B, "var(--encre)"); cur.setAttribute("visibility", "hidden"); g.appendChild(band); g.appendChild(cur);
    var hit = s("rect", { x: L, y: 0, width: W - L - R, height: H - B, fill: "transparent", style: o.sel ? "cursor:crosshair;touch-action:pan-y" : null }), from = null;
    var at = function (e) { var b = g.getBoundingClientRect(), v = Math.floor(((e.clientX - b.left) * W / b.width - L) / (W - L - R) * (i1 - i0)); return i0 + Math.max(0, Math.min(i1 - i0 - 1, v)); };
    hit._tip = function (e) {
      var j = at(e), xx = x(d.s + j + 0.5); cur.setAttribute("visibility", "visible"); cur.setAttribute("x1", xx); cur.setAttribute("x2", xx);
      if (from !== null) { var a = Math.min(from, j), b = Math.max(from, j); return "De " + hhmm(d.s + a) + " à " + hhmm(d.s + b + 1) + "\nRelâchez pour retirer cette plage"; }
      var t = function (n, q) { return n + (q.code[j] < 6 ? " : " + fmt(q[k][j], k === "pas" ? 0 : 1) + " " + o.unit + ", " + CODE_TXT[q.code[j]] : " : " + CODE_TXT[q.code[j]]); };
      return hhmm(d.s + j) + "\n" + t("Téléphone", d.tel) + "\n" + t("Capteur", d.ref) + "\n" + o.why(j);
    };
    hit._out = function () { cur.setAttribute("visibility", "hidden"); };
    if (o.sel) {
      var draw = function (j) { var a = Math.min(from, j), b = Math.max(from, j); band.setAttribute("visibility", "visible"); band.setAttribute("x", x(d.s + a)); band.setAttribute("width", x(d.s + b + 1) - x(d.s + a)); };
      hit.addEventListener("pointerdown", function (e) { if (e.button) return; hit.setPointerCapture(e.pointerId); from = at(e); draw(from); });
      hit.addEventListener("pointermove", function (e) { if (from !== null) draw(at(e)); });
      hit.addEventListener("pointercancel", function () { from = null; band.setAttribute("visibility", "hidden"); });
      hit.addEventListener("pointerup", function (e) { if (from === null) return; var j = at(e), a = Math.min(from, j), b = Math.max(from, j); from = null; if (b - a >= 1) o.sel(d.s + a, d.s + b); else band.setAttribute("visibility", "hidden"); });
    }
    g.appendChild(hit); return g;
  }
  function hours(g, st, en, x, y0, yt, grid) {
    var stp = en - st > 900 ? 180 : en - st > 720 ? 120 : 60;
    for (var m = Math.ceil(st / stp) * stp; m <= en; m += stp) { g.appendChild(vline(x(m), grid || y0, y0 + 4, "var(--trait)")); if (x(m) > 0) g.appendChild(text(x(m), yt, Math.floor(m / 60) % 24 + " h", { a: "middle", s: 12.5 })); }
  }
  function hhmm(m) { m = Math.floor(m) % 1440; return String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0"); }
  function hm(min) { if (!isFinite(min) || min === null) return "–"; var m = Math.round(min); return m < 60 ? m + " min" : Math.floor(m / 60) + " h " + String(m % 60).padStart(2, "0"); }
  function runs(n, f) { var out = [], a = 0; for (var i = 1; i <= n; i++) if (i === n || f(i) !== f(a)) { out.push([a, i, f(a)]); a = i; } return out; }

  /* Frise d'une journée : la bande d'intensité, alignée sur les heures données. */
  function strip(m, st, en, h, simple) {
    var g = s("svg", { viewBox: "0 0 1000 " + (h || 26), preserveAspectRatio: "none", "aria-hidden": "true" }), x = lin(st, en, 0, 1000);
    if (m) runs(m.n, function (i) { return simple && m.code[i] === 5 ? 4 : m.code[i]; }).forEach(function (r) {
      if (r[2] === 255) return;
      g.appendChild(tip(s("rect", { x: x(m.s + r[0]), y: 0, width: Math.max(0.8, x(m.s + r[1]) - x(m.s + r[0])), height: h || 26, fill: CODE[r[2]] }), hhmm(m.s + r[0]) + " à " + hhmm(m.s + r[1]) + "\n" + CODE_TXT[r[2]] + ", " + hm(r[1] - r[0])));
    });
    return g;
  }
  function stripAxis(st, en) {
    var g = document.createElement("div"); g.className = "axe"; g.style.cssText = "position:relative;color:var(--encre2)";
    var stp = en - st > 720 ? 120 : 60;
    for (var m = Math.ceil(st / stp) * stp; m <= en; m += stp) { var t = document.createElement("span"); t.textContent = Math.floor(m / 60) % 24 + " h"; t.style.cssText = "position:absolute;transform:translateX(-50%);left:" + 100 * (m - st) / (en - st) + "%"; g.appendChild(t); }
    return g;
  }

  /* Journée complète : intensité, posture, ENMO avec seuils, pas par minute. */
  function day(box, m, th, o) {
    var W = width(box), L = 70, R = 14, post = false, i; for (i = 0; i < m.n; i++) if (m.post[i] !== 255) { post = true; break; }
    var yI = 4, yP = 32, y0 = post ? 84 : 56, hE = 190, y1 = y0 + hE + 40, hS = 86, H = y1 + hS + 26, st = m.s, en = m.s + m.n, x = lin(st, en, L, W - R), g = svg(W, H, o.label);
    var pw = Math.max(0.7, (W - L - R) / m.n), srt = Array.prototype.slice.call(m.enmo).sort(function (a, b) { return a - b; }), top = Math.min(800, Math.max(110, (srt[Math.floor(srt.length * 0.995)] || 0) * 1.1));
    var ty = ticks(0, top, 4), y = lin(0, ty[ty.length - 1], y0 + hE, y0), mxs = 0; for (i = 0; i < m.n; i++) mxs = Math.max(mxs, m.steps[i]);
    var ts = ticks(0, Math.max(60, mxs), 2), ys = lin(0, ts[ts.length - 1], y1 + hS, y1);
    hours(g, st, en, x, y1 + hS, H - 8, yI);
    g.appendChild(text(L - 8, yI + 11, "Intensité", { a: "end" }));
    runs(m.n, function (i) { return m.code[i]; }).forEach(function (r) { if (r[2] !== 255) g.appendChild(s("rect", { x: x(st + r[0]), y: yI, width: x(st + r[1]) - x(st + r[0]) + 0.3, height: 22, fill: CODE[r[2]] })); });
    if (post) {
      g.appendChild(text(L - 8, yP + 11, "Posture", { a: "end" }));
      runs(m.n, function (i) { return m.post[i] === 255 ? -1 : m.post[i] === 1 ? 1 : m.code[i] === 0 ? 2 : 3; }).forEach(function (r) { if (r[2] > 0) g.appendChild(s("rect", { x: x(st + r[0]), y: yP, width: x(st + r[1]) - x(st + r[0]) + 0.3, height: 22, fill: "var(--p" + r[2] + ")" })); });
    }
    ty.forEach(function (v) { g.appendChild(hline(L, W - R, y(v), v ? "var(--trait2)" : "var(--encre3)")); g.appendChild(text(L - 8, y(v), fmt(v), { a: "end" })); }); g.appendChild(text(0, y0 - 12, "ENMO (mg)", { b: "auto" }));
    ts.forEach(function (v) { g.appendChild(hline(L, W - R, ys(v), v ? "var(--trait2)" : "var(--encre3)")); g.appendChild(text(L - 8, ys(v), fmt(v), { a: "end" })); }); g.appendChild(text(0, y1 - 12, "Pas par minute", { b: "auto" }));
    var paths = {}, sp = "";
    for (i = 0; i < m.n; i++) {
      var c = m.code[i], xx = x(st + i).toFixed(2);
      if (c !== 255 && m.enmo[i] > 0) { var yy = Math.max(y0, y(m.enmo[i])); (paths[c] = paths[c] || []).push("M" + xx + " " + (y0 + hE) + "V" + yy.toFixed(1) + "h" + pw.toFixed(2) + "V" + (y0 + hE)); }
      if (m.steps[i]) sp += "M" + xx + " " + (y1 + hS) + "V" + ys(m.steps[i]).toFixed(1) + "h" + pw.toFixed(2) + "V" + (y1 + hS);
    }
    Object.keys(paths).forEach(function (c) { g.appendChild(s("path", { d: paths[c].join(""), fill: CODE[c] })); });
    g.appendChild(s("path", { d: sp, fill: "var(--accent)" }));
    [["modéré", th.modere], ["léger", th.leger]].forEach(function (q, k) { if (!q[1] || q[1] > ty[ty.length - 1]) return; g.appendChild(hline(L, W - R, y(q[1]), "var(--encre2)", "6 4")); var lab = "Seuil " + q[0] + " : " + fmt(q[1], 1) + " mg", bx = W - R - measure(lab, 12.5) - 8, by = y(q[1]) + (k ? 9 : -9); g.appendChild(s("rect", { x: bx, y: by - 8, width: measure(lab, 12.5) + 8, height: 16, fill: "var(--surface)", "fill-opacity": 0.85 })); g.appendChild(text(W - R - 4, by, lab, { a: "end", s: 12.5 })); });
    var cur = vline(0, yI, y1 + hS, "var(--encre)"); cur.setAttribute("visibility", "hidden"); g.appendChild(cur);
    var hit = s("rect", { x: L, y: 0, width: W - L - R, height: y1 + hS, fill: "transparent" });
    hit._tip = function (e) {
      var b = g.getBoundingClientRect(), px = (e.clientX - b.left) * W / b.width, k = Math.floor((px - L) / (W - L - R) * m.n); if (k < 0 || k >= m.n) return null;
      cur.setAttribute("visibility", "visible"); cur.setAttribute("x1", x(st + k + 0.5)); cur.setAttribute("x2", x(st + k + 0.5)); var c = m.code[k];
      return hhmm(st + k) + ", " + CODE_TXT[c] + (m.post[k] === 1 ? ", assis" : m.post[k] === 0 ? (c === 0 ? ", debout immobile" : ", en mouvement") : "") + (c !== 255 ? "\nENMO " + m.enmo[k] + " mg, " + m.steps[k] + " pas" : "");
    };
    hit._out = function () { cur.setAttribute("visibility", "hidden"); };
    g.appendChild(hit); return g;
  }

  // ------------------------------------------------------------------ export des figures
  function resolved(node) {
    var c = node.cloneNode(true), css = getComputedStyle(document.documentElement);
    var sub = function (v) { for (var i = 0; i < 3 && v.indexOf("var(") >= 0; i++) v = v.replace(/var\((--[\w-]+)\)/g, function (_, n) { return css.getPropertyValue(n).trim() || "#000"; }); return v; };
    [c].concat(Array.prototype.slice.call(c.querySelectorAll("*"))).forEach(function (e) {
      Array.prototype.slice.call(e.attributes).forEach(function (a) {
        if (a.name.indexOf("data-") === 0) e.removeAttribute(a.name);
        else if (a.value.indexOf("var(") >= 0) {
          var v = sub(a.value), mix = /color-mix\(in srgb, (#\w{6}) (\d+)%, white\)/.exec(v);
          if (mix) { var q = mix[2] / 100; v = "#" + [1, 3, 5].map(function (k) { return Math.round(parseInt(mix[1].slice(k, k + 2), 16) * q + 255 * (1 - q)).toString(16).padStart(2, "0"); }).join(""); }
          e.setAttribute(a.name, v);
        }
      });
      if (e.getAttribute("visibility") === "hidden" || e.getAttribute("fill") === "transparent") e.setAttribute("display", "none");
    });
    c.setAttribute("xmlns", NS); c.setAttribute("font-family", "'Atkinson Hyperlegible Next', Arial, sans-serif"); c.removeAttribute("class"); c.removeAttribute("style");
    var vb = c.getAttribute("viewBox").split(" "); c.insertBefore(s("rect", { x: 0, y: 0, width: vb[2], height: vb[3], fill: "#fff" }), c.firstChild);
    return c;
  }
  function save(blob, name) { var a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000); }
  function exportFig(node, name, kind) {
    var x = new XMLSerializer().serializeToString(resolved(node)), vb = node.getAttribute("viewBox").split(" ").map(Number);
    if (kind === "svg") return save(new Blob(['<?xml version="1.0" encoding="UTF-8"?>\n' + x], { type: "image/svg+xml" }), name + ".svg");
    var im = new Image(), k = 3.125;    // 96 ppp × 3,125 = 300 ppp
    im.onload = function () { var c = document.createElement("canvas"); c.width = vb[2] * k; c.height = vb[3] * k; var t = c.getContext("2d"); t.scale(k, k); t.drawImage(im, 0, 0, vb[2], vb[3]); c.toBlob(function (b) { save(b, name + ".png"); }); };
    im.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(x);
  }

  // ------------------------------------------------------------------ bulle d'aide
  var bulle = document.getElementById("bulle"), last = null;
  function place(e, t) { bulle.textContent = t; bulle.hidden = false; var w = bulle.offsetWidth, h = bulle.offsetHeight; bulle.style.left = Math.min(innerWidth - w - 8, e.clientX + 14) + "px"; bulle.style.top = (e.clientY + 18 + h > innerHeight ? e.clientY - h - 12 : e.clientY + 18) + "px"; }
  document.addEventListener("pointermove", function (e) {
    var q = e.target && e.target.closest ? e.target.closest("[data-tip]") : null, t = q ? q.getAttribute("data-tip") : e.target && e.target._tip ? e.target._tip(e) : null;
    if (last && last !== e.target && last._out) last._out(); last = e.target;
    if (t) place(e, t); else bulle.hidden = true;
  });

  return { CAT: CAT, CODE: CODE, SERIES: SERIES, fmt: fmt, fu: fu, hm: hm, hhmm: hhmm, dotRows: dotRows, groups: groups, lines: lines, forest: forest, stacked: stacked, donut: donut,
    columns: columns, bland: bland, identity: identity, pair: pair, scatter: scatter, CODE_TXT: CODE_TXT, strip: strip, stripAxis: stripAxis, day: day, runs: runs, exportFig: exportFig, save: save };
})();
