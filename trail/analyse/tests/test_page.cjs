// Ouvre la page construite dans Chromium, charge une sortie simulée, parcourt les onglets
// et fait des captures. Échoue sur toute erreur JavaScript.
//   node test_page.cjs dossier_simule dossier_captures [--gpx]
const path = require('path');
const fs = require('fs');
let chromium;
try { ({ chromium } = require('playwright')); } catch (e) { ({ chromium } = require(require('child_process').execSync('npm root -g').toString().trim() + '/playwright')); }

(async () => {
  const [dossier, captures] = process.argv.slice(2);
  fs.mkdirSync(captures, { recursive: true });
  const nav = await chromium.launch();
  const page = await nav.newPage({ viewport: { width: 1360, height: 900 }, deviceScaleFactor: 1 });
  const erreurs = [];
  global.__erreurs = erreurs;
  page.on('pageerror', (e) => erreurs.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/tile\.openstreetmap|ERR_|Failed to load resource/.test(m.text())) erreurs.push(m.text()); });
  await page.goto('file://' + path.resolve(__dirname, '../TrailPoche_Analyse.html'));
  await page.screenshot({ path: path.join(captures, '0_accueil.png') });
  const zip = fs.readdirSync(dossier).find((f) => f.endsWith('.zip'));
  await page.setInputFiles('#f-zip', path.join(dossier, zip));
  await page.waitForSelector('#vue:not(.hidden)', { timeout: 60000 });
  if (process.argv.includes('--gpx')) {
    await page.setInputFiles('#f-gpx', path.join(dossier, 'montre.gpx'));
    await page.waitForTimeout(1500);
  }
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(captures, '1_profil.png'), fullPage: true });
  // zoom sur la 2e ligne du tableau (première montée)
  await page.click('#onglets button[data-o=segments]');
  await page.screenshot({ path: path.join(captures, '2_segments.png'), fullPage: true });
  await page.click('#t-segments tbody tr:nth-child(2)');
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(captures, '3_zoom_montee.png'), fullPage: true });
  await page.click('input[name=axe][value=distance]');
  await page.waitForTimeout(300);
  await page.click('#onglets button[data-o=pente]');
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(captures, '4_pente.png'), fullPage: true });
  await page.selectOption('#s-var', 'vz');
  await page.waitForTimeout(200);
  await page.click('#onglets button[data-o=carte]');
  await page.waitForTimeout(800);
  await page.screenshot({ path: path.join(captures, '5_carte.png') });
  await page.click('#onglets button[data-o=reglages]');
  await page.screenshot({ path: path.join(captures, '6_reglages.png'), fullPage: true });
  await page.fill('input[name=denivele_min_m]', '25');
  await page.click('#b-recalc');
  await page.waitForTimeout(1500);
  await page.click('#onglets button[data-o=exports]');
  const dl = page.waitForEvent('download');
  await page.click('[data-ex=segments]');
  const f = await dl;
  const contenu = fs.readFileSync(await f.path(), 'utf8');
  if (!contenu.includes('montée')) erreurs.push('export CSV vide');
  // vue téléphone
  await page.setViewportSize({ width: 400, height: 860 });
  await page.click('#onglets button[data-o=profil]');
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(captures, '7_mobile.png'), fullPage: true });
  await nav.close();
  if (erreurs.length) { console.error('Erreurs :\n' + erreurs.join('\n')); process.exit(1); }
  console.log('Page OK, captures dans ' + captures);
})().catch((e) => { console.error(e); console.error('Erreurs de la page :\n' + (global.__erreurs || []).join('\n')); process.exit(2); });
