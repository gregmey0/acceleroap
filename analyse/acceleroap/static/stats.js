/* Statistiques d'AccéléroAP (sans dépendance).
 * Moyenne, écart-type, IC 95 % (loi de Student), test de Welch, test apparié, g de Hedges et dz
 * avec IC par la loi t non centrale, analyse de covariance, correction de Benjamini-Hochberg,
 * Bland-Altman avec mesures répétées (IC des limites : méthode MOVER, Zou 2013), kappa, ICC(A,1)
 * avec IC (McGraw & Wong 1996), modèle linéaire mixte à ordonnée aléatoire (REML).
 * Vérifiées contre scipy, pingouin, statsmodels et par simulation (tests/test_statistiques.py). */
var Stats = (function () {
  "use strict";

  function clean(xs) { return xs.filter(function (v) { return v !== null && v !== undefined && isFinite(v); }); }
  function mean(xs) { xs = clean(xs); if (!xs.length) return NaN; var s = 0; xs.forEach(function (v) { s += v; }); return s / xs.length; }
  function sd(xs) {
    xs = clean(xs); var n = xs.length; if (n < 2) return NaN;
    var m = mean(xs), s = 0; xs.forEach(function (v) { s += (v - m) * (v - m); });
    return Math.sqrt(s / (n - 1));
  }
  function median(xs) {
    xs = clean(xs).slice().sort(function (a, b) { return a - b; }); var n = xs.length;
    if (!n) return NaN; return n % 2 ? xs[(n - 1) / 2] : (xs[n / 2 - 1] + xs[n / 2]) / 2;
  }

  // ln Γ (Lanczos)
  function lgamma(x) {
    var c = [76.18009172947146, -86.50532032941677, 24.01409824083091,
      -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    var y = x, tmp = x + 5.5; tmp -= (x + 0.5) * Math.log(tmp);
    var ser = 1.000000000190015;
    for (var j = 0; j < 6; j++) ser += c[j] / ++y;
    return -tmp + Math.log(2.5066282746310005 * ser / x);
  }
  // fraction continue de la fonction bêta incomplète (Numerical Recipes)
  function betacf(a, b, x) {
    var MAXIT = 300, EPS = 3e-14, FPMIN = 1e-300;
    var qab = a + b, qap = a + 1, qam = a - 1, c = 1, d = 1 - qab * x / qap;
    if (Math.abs(d) < FPMIN) d = FPMIN; d = 1 / d; var h = d;
    for (var m = 1; m <= MAXIT; m++) {
      var m2 = 2 * m, aa = m * (b - m) * x / ((qam + m2) * (a + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d; h *= d * c;
      aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d; var del = d * c; h *= del;
      if (Math.abs(del - 1) < EPS) break;
    }
    return h;
  }
  // bêta incomplète régularisée I_x(a, b)
  function ibeta(x, a, b) {
    if (x <= 0) return 0; if (x >= 1) return 1;
    var bt = Math.exp(lgamma(a + b) - lgamma(a) - lgamma(b) + a * Math.log(x) + b * Math.log(1 - x));
    return x < (a + 1) / (a + b + 2) ? bt * betacf(a, b, x) / a : 1 - bt * betacf(b, a, 1 - x) / b;
  }
  // fonction de répartition de Student
  function tcdf(t, df) {
    var x = df / (df + t * t), p = 0.5 * ibeta(x, df / 2, 0.5);
    return t >= 0 ? 1 - p : p;
  }
  function tp2(t, df) { return ibeta(df / (df + t * t), df / 2, 0.5); }  // p bilatéral
  function tq(p, df) {  // quantile de Student (dichotomie)
    var lo = -1e3, hi = 1e3;
    for (var i = 0; i < 200; i++) { var mid = (lo + hi) / 2; if (tcdf(mid, df) < p) lo = mid; else hi = mid; }
    return (lo + hi) / 2;
  }

  // gamma incomplète régularisée P(a, x), puis lois normale et du khi-deux
  function gammap(a, x) {
    if (x <= 0) return 0;
    var g = lgamma(a), i;
    if (x < a + 1) {
      var ap = a, sum = 1 / a, del = sum;
      for (i = 0; i < 1000; i++) { ap++; del *= x / ap; sum += del; if (Math.abs(del) < Math.abs(sum) * 1e-15) break; }
      return sum * Math.exp(-x + a * Math.log(x) - g);
    }
    var b = x + 1 - a, c = 1e300, d = 1 / b, h = d;
    for (i = 1; i < 1000; i++) {
      var an = -i * (i - a); b += 2; d = an * d + b; if (Math.abs(d) < 1e-300) d = 1e-300;
      c = b + an / c; if (Math.abs(c) < 1e-300) c = 1e-300; d = 1 / d; var e = d * c; h *= e; if (Math.abs(e - 1) < 1e-15) break;
    }
    return 1 - Math.exp(-x + a * Math.log(x) - g) * h;
  }
  function ncdf(z) { var p = 0.5 * gammap(0.5, z * z / 2); return z >= 0 ? 0.5 + p : 0.5 - p; }
  function chi2q(p, df) {
    var lo = 0, hi = df + 40 * Math.sqrt(2 * df) + 40;
    for (var i = 0; i < 200; i++) { var mid = (lo + hi) / 2; if (gammap(df / 2, mid / 2) < p) lo = mid; else hi = mid; }
    return (lo + hi) / 2;
  }
  // fonction de répartition de la loi t non centrale (Lenth 1989, AS 243)
  function nctcdf(t, df, nc) {
    if (t < 0) return 1 - nctcdf(-t, df, -nc);
    var x = t * t / (t * t + df), L = nc * nc / 2, s = 0;
    if (x > 0) {
      var j0 = Math.floor(L), side = function (from, stepj) {
        for (var j = from; j >= 0 && j < from + 5000; j += stepj) {
          var lp = -L + (L > 0 ? j * Math.log(L) : (j ? -Infinity : 0));
          var a = Math.exp(lp - lgamma(j + 1)) * ibeta(x, j + 0.5, df / 2);
          var b = nc / Math.SQRT2 * Math.exp(lp - lgamma(j + 1.5)) * ibeta(x, j + 1, df / 2);
          s += (a + b) / 2;
          if (Math.abs(j - j0) > 3 && Math.abs(a) + Math.abs(b) < 1e-14) break;
        }
      };
      side(j0, 1); if (j0 > 0) side(j0 - 1, -1);
    }
    return Math.min(1, Math.max(0, ncdf(-nc) + s));
  }
  // IC du paramètre de non-centralité pour un t observé
  function ncCI(t, df) {
    var w = 12 + Math.abs(t) * 1.5, find = function (p) {
      var lo = t - w, hi = t + w;
      for (var i = 0; i < 80; i++) { var mid = (lo + hi) / 2; if (nctcdf(t, df, mid) > p) lo = mid; else hi = mid; }
      return (lo + hi) / 2;
    };
    return [find(0.975), find(0.025)];
  }

  function describe(xs) {
    xs = clean(xs); var n = xs.length, m = mean(xs), s = sd(xs), se = s / Math.sqrt(n);
    var h = n > 1 ? tq(0.975, n - 1) * se : NaN;
    return { n: n, mean: m, sd: s, se: se, lo: m - h, hi: m + h, median: median(xs),
      min: n ? Math.min.apply(null, xs) : NaN, max: n ? Math.max.apply(null, xs) : NaN };
  }

  // comparaison de deux groupes indépendants (Welch) + g de Hedges
  function welch(a, b) {
    a = clean(a); b = clean(b); var n1 = a.length, n2 = b.length;
    if (n1 < 2 || n2 < 2) return null;
    var m1 = mean(a), m2 = mean(b), v1 = Math.pow(sd(a), 2), v2 = Math.pow(sd(b), 2);
    var se = Math.sqrt(v1 / n1 + v2 / n2), diff = m1 - m2;
    var df = Math.pow(v1 / n1 + v2 / n2, 2) / (Math.pow(v1 / n1, 2) / (n1 - 1) + Math.pow(v2 / n2, 2) / (n2 - 1));
    var t = diff / se, h = tq(0.975, df) * se;
    var sp = Math.sqrt(((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2));
    var d = diff / sp, J = 1 - 3 / (4 * (n1 + n2) - 9), g = J * d;
    var k = Math.sqrt(n1 * n2 / (n1 + n2)), ci = sp > 0 ? ncCI(d * k, n1 + n2 - 2) : [NaN, NaN];
    return { n1: n1, n2: n2, m1: m1, m2: m2, diff: diff, lo: diff - h, hi: diff + h, t: t, df: df,
      p: tp2(t, df), g: g, glo: J * ci[0] / k, ghi: J * ci[1] / k };
  }

  // comparaison appariée (mêmes participants) + dz
  function paired(a, b) {
    var d = [];
    for (var i = 0; i < a.length; i++) if (isFinite(a[i]) && isFinite(b[i]) && a[i] !== null && b[i] !== null) d.push(a[i] - b[i]);
    var n = d.length; if (n < 2) return null;
    var m = mean(d), s = sd(d), se = s / Math.sqrt(n), df = n - 1, t = m / se, h = tq(0.975, df) * se;
    var dz = m / s, ci = s > 0 ? ncCI(t, df) : [NaN, NaN];
    return { n: n, diff: m, lo: m - h, hi: m + h, t: t, df: df, p: tp2(t, df), dz: dz,
      dzlo: ci[0] / Math.sqrt(n), dzhi: ci[1] / Math.sqrt(n) };
  }

  // analyse de covariance : y = b0 + b1·groupe (0/1) + b2·référence ; effet ajusté = b1
  function ancova(y, g, x) {
    var Y = [], X = [];
    for (var i = 0; i < y.length; i++) {
      if ([y[i], g[i], x[i]].every(function (v) { return v !== null && v !== undefined && isFinite(v); })) { Y.push(y[i]); X.push([1, g[i], x[i]]); }
    }
    var n = Y.length, k = 3;
    if (n <= k + 1) return null;
    var A = [[0, 0, 0], [0, 0, 0], [0, 0, 0]], b = [0, 0, 0];
    for (i = 0; i < n; i++) for (var r = 0; r < k; r++) { b[r] += X[i][r] * Y[i]; for (var c = 0; c < k; c++) A[r][c] += X[i][r] * X[i][c]; }
    var M = A.map(function (row, r) { return row.concat([0, 1, 2].map(function (j) { return r === j ? 1 : 0; })); });
    for (var col = 0; col < k; col++) {  // Gauss-Jordan avec pivot partiel
      var piv = col; for (r = col + 1; r < k; r++) if (Math.abs(M[r][col]) > Math.abs(M[piv][col])) piv = r;
      if (Math.abs(M[piv][col]) < 1e-12) return null;
      var tmp = M[col]; M[col] = M[piv]; M[piv] = tmp;
      var d = M[col][col]; for (c = 0; c < 2 * k; c++) M[col][c] /= d;
      for (r = 0; r < k; r++) if (r !== col) { var f = M[r][col]; for (c = 0; c < 2 * k; c++) M[r][c] -= f * M[col][c]; }
    }
    var inv = M.map(function (row) { return row.slice(k); });
    var beta = inv.map(function (row) { return row[0] * b[0] + row[1] * b[1] + row[2] * b[2]; });
    var ssr = 0; for (i = 0; i < n; i++) { var e = Y[i] - (beta[0] + beta[1] * X[i][1] + beta[2] * X[i][2]); ssr += e * e; }
    var df = n - k, s2 = ssr / df, se = Math.sqrt(s2 * inv[1][1]), t = beta[1] / se, h = tq(0.975, df) * se;
    return { n: n, diff: beta[1], lo: beta[1] - h, hi: beta[1] + h, t: t, df: df, p: tp2(t, df), slope: beta[2] };
  }

  // Benjamini-Hochberg : p ajustés pour le taux de fausses découvertes
  function bh(ps) {
    var idx = ps.map(function (p, i) { return i; }).filter(function (i) { return isFinite(ps[i]); });
    idx.sort(function (a, b) { return ps[b] - ps[a]; });
    var out = ps.map(function () { return NaN; }), m = idx.length, min = 1;
    idx.forEach(function (i, r) { min = Math.min(min, ps[i] * m / (m - r)); out[i] = min; });
    return out;
  }

  /* Bland-Altman. rows : [{ p: participant, d: téléphone − référence, m: moyenne des deux }].
   * Plusieurs journées par participant : variance entre participants + variance dans les
   * participants (Bland & Altman 2007) ; IC des limites par la méthode MOVER (Zou 2013). */
  function blandAltman(rows) {
    var by = {}, order = [];
    rows.forEach(function (r) { if (!isFinite(r.d) || !isFinite(r.m)) return; if (!by[r.p]) { by[r.p] = []; order.push(r.p); } by[r.p].push(r); });
    var n = order.length, N = 0, invm = 0, ssw = 0, means = [];
    order.forEach(function (p) {
      var ds = by[p].map(function (r) { return r.d; }), mu = mean(ds); means.push(mu); N += ds.length; invm += 1 / ds.length;
      ds.forEach(function (d) { ssw += (d - mu) * (d - mu); });
    });
    if (n < 3) return { n: n, N: N, bias: n ? mean(means) : NaN };
    var mh = n / invm, vb = Math.pow(sd(means), 2), dfw = N - n, vw = dfw > 0 ? ssw / dfw : 0, c = 1 - 1 / mh;
    var vt = vb + c * vw, st = Math.sqrt(vt), bias = mean(means), z = 1.959963984540054;
    var h = tq(0.975, n - 1) * Math.sqrt(vb / n);
    var b1 = vb * (1 - (n - 1) / chi2q(0.975, n - 1)), b2 = vb * ((n - 1) / chi2q(0.025, n - 1) - 1);
    var w1 = 0, w2 = 0;
    if (dfw > 0 && c > 0) { w1 = c * vw * (1 - dfw / chi2q(0.975, dfw)); w2 = c * vw * (dfw / chi2q(0.025, dfw) - 1); }
    var l = Math.max(0, vt - Math.sqrt(b1 * b1 + w1 * w1)), u = vt + Math.sqrt(b2 * b2 + w2 * w2);
    var se2 = z * z * vb / n, inner = Math.sqrt(se2 + z * z * Math.pow(st - Math.sqrt(l), 2)), outer = Math.sqrt(se2 + z * z * Math.pow(Math.sqrt(u) - st, 2));
    // biais proportionnel : pente de l'écart selon la moyenne, une valeur par participant
    var xs = order.map(function (p) { return mean(by[p].map(function (r) { return r.m; })); }), slope = null;
    if (n >= 4 && sd(xs) > 0) {
      var mx = mean(xs), sxx = 0, sxy = 0; xs.forEach(function (x, i) { sxx += (x - mx) * (x - mx); sxy += (x - mx) * (means[i] - bias); });
      var b = sxy / sxx, sse = 0; xs.forEach(function (x, i) { var e = means[i] - bias - b * (x - mx); sse += e * e; });
      var sb = Math.sqrt(sse / (n - 2) / sxx), hb = tq(0.975, n - 2) * sb; slope = { b: b, lo: b - hb, hi: b + hb, p: tp2(b / sb, n - 2) };
    }
    return { n: n, N: N, bias: bias, blo: bias - h, bhi: bias + h, sd: st,
      lower: bias - z * st, llo: bias - z * st - outer, lhi: bias - z * st + inner,
      upper: bias + z * st, ulo: bias + z * st - inner, uhi: bias + z * st + outer, slope: slope };
  }

  // accord de classement : part de minutes identiques et kappa de Cohen (lignes = référence)
  function kappa(tab) {
    var N = 0, po = 0, r = tab.map(function () { return 0; }), c = r.slice();
    tab.forEach(function (row, i) { row.forEach(function (v, j) { N += v; r[i] += v; c[j] += v; if (i === j) po += v; }); });
    if (!N) return { n: 0, po: NaN, k: NaN };
    var pe = 0; r.forEach(function (x, i) { pe += x * c[i] / (N * N); }); po /= N;
    return { n: N, po: po, k: pe < 1 ? (po - pe) / (1 - pe) : NaN };
  }

  // loi de Fisher : fonction de répartition et quantile
  function fcdf(f, d1, d2) { return f <= 0 ? 0 : ibeta(d1 * f / (d1 * f + d2), d1 / 2, d2 / 2); }
  function fq(p, d1, d2) {
    var lo = 0, hi = 1; while (fcdf(hi, d1, d2) < p && hi < 1e12) hi *= 2;
    for (var i = 0; i < 200; i++) { var mid = (lo + hi) / 2; if (fcdf(mid, d1, d2) < p) lo = mid; else hi = mid; }
    return (lo + hi) / 2;
  }
  /* Accord absolu entre deux mesures, une paire [x, y] par participant : ICC(A,1) (modèle à deux
   * facteurs, IC 95 % de McGraw & Wong 1996), erreur absolue moyenne et racine de l'erreur quadratique. */
  function agreement(pairs) {
    pairs = pairs.filter(function (q) { return q[0] !== null && q[1] !== null && isFinite(q[0]) && isFinite(q[1]); });
    var n = pairs.length, k = 2; if (!n) return { n: 0 };
    var d = pairs.map(function (q) { return q[0] - q[1]; }), out = { n: n, mae: mean(d.map(Math.abs)), rmse: Math.sqrt(mean(d.map(function (v) { return v * v; }))), icc: NaN, lo: NaN, hi: NaN };
    if (n < 3) return out;
    var mx = mean(pairs.map(function (q) { return q[0]; })), my = mean(pairs.map(function (q) { return q[1]; })), g = (mx + my) / 2, ssr = 0, sse = 0;
    pairs.forEach(function (q) { var m = (q[0] + q[1]) / 2; ssr += k * (m - g) * (m - g); sse += Math.pow(q[0] - m - mx + g, 2) + Math.pow(q[1] - m - my + g, 2); });
    var R = ssr / (n - 1), C = n * (Math.pow(mx - g, 2) + Math.pow(my - g, 2)), E = sse / (n - 1), den = R + E + k * (C - E) / n;
    if (!(den > 1e-12)) return out;
    var r = out.icc = (R - E) / den; if (!(E > 0) || r >= 1) return out;
    var a = k * r / (n * (1 - r)), b = 1 + k * r * (n - 1) / (n * (1 - r)), v = Math.pow(a * C + b * E, 2) / (Math.pow(a * C, 2) + Math.pow(b * E, 2) / (n - 1));
    var F1 = fq(0.975, n - 1, v), F2 = fq(0.975, v, n - 1);
    out.lo = n * (R - F1 * E) / (F1 * (k * C + (k * n - k - n) * E) + n * R); out.hi = n * (F2 * R - E) / (k * C + (k * n - k - n) * E + n * F2 * R); return out;
  }
  function pearson(x, y) {
    var X = [], Y = []; x.forEach(function (v, i) { if (v !== null && y[i] !== null && isFinite(v) && isFinite(y[i])) { X.push(v); Y.push(y[i]); } });
    var n = X.length, a = mean(X), b = mean(Y), sxy = 0, sx = 0, sy = 0; X.forEach(function (v, i) { sxy += (v - a) * (Y[i] - b); sx += (v - a) * (v - a); sy += (Y[i] - b) * (Y[i] - b); });
    var r = sx > 0 && sy > 0 ? sxy / Math.sqrt(sx * sy) : NaN, z = Math.atanh(r), h = 1.959963984540054 / Math.sqrt(n - 3);
    return { n: n, r: r, lo: n > 3 ? Math.tanh(z - h) : NaN, hi: n > 3 ? Math.tanh(z + h) : NaN };
  }

  // résolution et inverse d'un petit système symétrique (Gauss-Jordan)
  function invert(A) {
    var k = A.length, M = A.map(function (r, i) { return r.concat(A.map(function (_, j) { return i === j ? 1 : 0; })); }), det = 0;
    for (var c = 0; c < k; c++) {
      var p = c; for (var r = c + 1; r < k; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
      if (Math.abs(M[p][c]) < 1e-12) return null; var t = M[c]; M[c] = M[p]; M[p] = t; var d = M[c][c]; det += Math.log(Math.abs(d));
      for (var j = 0; j < 2 * k; j++) M[c][j] /= d;
      for (r = 0; r < k; r++) if (r !== c) { var f = M[r][c]; for (j = 0; j < 2 * k; j++) M[r][j] -= f * M[c][j]; }
    }
    return { inv: M.map(function (r) { return r.slice(k); }), logdet: det };
  }
  /* Modèle linéaire mixte à ordonnée aléatoire par participant, estimé par REML (vraisemblance
   * profilée sur le rapport des variances). X : lignes de prédicteurs, y : réponses, ids : participants. */
  function mixed(X, y, ids) {
    var n = y.length, p = X[0].length, G = {}, order = []; ids.forEach(function (id, i) { if (!G[id]) { G[id] = []; order.push(id); } G[id].push(i); });
    if (n <= p + 1 || order.length < 3 || !order.some(function (g) { return G[g].length > 1; })) return null;
    var prof = function (L) {   // L = variance entre participants / variance résiduelle
      var A = [], b = [], i, j; for (i = 0; i < p; i++) { A.push(new Array(p).fill(0)); b.push(0); } var yy = 0, ld = 0;
      order.forEach(function (g) {
        var ix = G[g], m = ix.length, w = L / (1 + m * L), sx = new Array(p).fill(0), sy = 0;
        ix.forEach(function (q) { for (var a = 0; a < p; a++) { sx[a] += X[q][a]; b[a] += X[q][a] * y[q]; for (var c = 0; c < p; c++) A[a][c] += X[q][a] * X[q][c]; } sy += y[q]; yy += y[q] * y[q]; });
        for (var a = 0; a < p; a++) { b[a] -= w * sx[a] * sy; for (var c = 0; c < p; c++) A[a][c] -= w * sx[a] * sx[c]; } yy -= w * sy * sy; ld += Math.log(1 + m * L);
      });
      var I = invert(A); if (!I) return null; var beta = I.inv.map(function (r) { return r.reduce(function (s, v, k) { return s + v * b[k]; }, 0); });
      var rss = yy - beta.reduce(function (s, v, k) { return s + v * b[k]; }, 0), s2 = rss / (n - p); if (!(s2 > 1e-12)) return null;
      return { obj: (n - p) * Math.log(s2) + ld + I.logdet, beta: beta, cov: I.inv.map(function (r) { return r.map(function (v) { return v * s2; }); }), s2: s2, su2: L * s2 };
    };
    var best = null, bi = 0, grid = [], i; for (i = 0; i <= 90; i++) grid.push(Math.expm1(i * 0.15));
    grid.forEach(function (L, k) { var r = prof(L); if (r && (!best || r.obj < best.obj - 1e-12)) { best = r; bi = k; } }); if (!best || bi === grid.length - 1) return null;
    var lo = grid[Math.max(0, bi - 1)], hi = grid[bi + 1];
    for (i = 0; i < 120; i++) { var u = lo + (hi - lo) / 3, v = hi - (hi - lo) / 3, a = prof(u), c = prof(v); if (!a || !c) break; if (a.obj < c.obj) hi = v; else lo = u; }
    var f = prof((lo + hi) / 2); if (f && f.obj < best.obj) best = f;
    best.n = n; best.groups = order.length; best.p = p; return best;
  }
  // combinaison linéaire des effets fixes, IC et p par la loi de Student (df degrés de liberté)
  function contrast(m, c, df) {
    var e = 0, v = 0; c.forEach(function (x, i) { e += x * m.beta[i]; c.forEach(function (z, j) { v += x * z * m.cov[i][j]; }); });
    var se = Math.sqrt(v), h = tq(0.975, df) * se; return { est: e, se: se, lo: e - h, hi: e + h, p: tp2(e / se, df), df: df };
  }

  return { fcdf: fcdf, fq: fq, agreement: agreement, pearson: pearson, mixed: mixed, contrast: contrast, ncdf: ncdf, chi2q: chi2q, nctcdf: nctcdf, bh: bh, blandAltman: blandAltman, kappa: kappa, mean: mean, sd: sd, median: median, tcdf: tcdf, tp2: tp2, tq: tq,
    describe: describe, welch: welch, paired: paired, ancova: ancova };
})();
if (typeof module !== "undefined") module.exports = Stats;
