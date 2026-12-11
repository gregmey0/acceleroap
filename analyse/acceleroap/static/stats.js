/* Statistiques de l'explorateur AccéléroAP (sans dépendance).
 * Moyenne, écart-type, IC 95 % (loi de Student), test de Welch, test apparié,
 * g de Hedges et dz avec IC approchés. Vérifiées contre scipy (tests/test_explorateur.py). */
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
    var seg = Math.sqrt((n1 + n2) / (n1 * n2) + g * g / (2 * (n1 + n2)));
    return { n1: n1, n2: n2, m1: m1, m2: m2, diff: diff, lo: diff - h, hi: diff + h, t: t, df: df,
      p: tp2(t, df), g: g, glo: g - 1.96 * seg, ghi: g + 1.96 * seg };
  }

  // comparaison appariée (mêmes participants) + dz
  function paired(a, b) {
    var d = [];
    for (var i = 0; i < a.length; i++) if (isFinite(a[i]) && isFinite(b[i]) && a[i] !== null && b[i] !== null) d.push(a[i] - b[i]);
    var n = d.length; if (n < 2) return null;
    var m = mean(d), s = sd(d), se = s / Math.sqrt(n), df = n - 1, t = m / se, h = tq(0.975, df) * se;
    var dz = m / s, sez = Math.sqrt(1 / n + dz * dz / (2 * n));
    return { n: n, diff: m, lo: m - h, hi: m + h, t: t, df: df, p: tp2(t, df), dz: dz,
      dzlo: dz - 1.96 * sez, dzhi: dz + 1.96 * sez };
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

  return { mean: mean, sd: sd, median: median, tcdf: tcdf, tp2: tp2, tq: tq,
    describe: describe, welch: welch, paired: paired, ancova: ancova };
})();
if (typeof module !== "undefined") module.exports = Stats;
