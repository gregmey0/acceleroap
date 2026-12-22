/* Statistiques d'AccéléroAP (sans dépendance).
 * Moyenne, écart-type, IC 95 % (loi de Student), test de Welch, test apparié, g de Hedges et dz
 * avec IC par la loi t non centrale, analyse de covariance, correction de Benjamini-Hochberg,
 * Bland-Altman avec mesures répétées (IC des limites : méthode MOVER, Zou 2013), kappa.
 * Vérifiées contre scipy et par simulation (tests/test_statistiques.py). */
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

  return { ncdf: ncdf, chi2q: chi2q, nctcdf: nctcdf, bh: bh, blandAltman: blandAltman, kappa: kappa, mean: mean, sd: sd, median: median, tcdf: tcdf, tp2: tp2, tq: tq,
    describe: describe, welch: welch, paired: paired, ancova: ancova };
})();
if (typeof module !== "undefined") module.exports = Stats;
