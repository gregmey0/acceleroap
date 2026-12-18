// Assemble la page d'analyse en un seul fichier HTML autonome (hors ligne) :
//   node construire.mjs
// Écrit TrailPoche_Analyse.html (logiciel PC) et la copie embarquée dans l'appli Android.
import { readFileSync, writeFileSync, mkdirSync, existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const ici = dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const lire = (p) => readFileSync(p, 'utf8');
const dep = (paquet, fichier) => lire(join(dirname(require.resolve(paquet + '/package.json')), fichier));
const sansFinScript = (s) => s.replace(/<\/script/gi, '<\\/script');

let page = lire(join(ici, 'src/page.html'));
const morceaux = {
  '/*UPLOT_CSS*/': dep('uplot', 'dist/uPlot.min.css'),
  '/*LEAFLET_CSS*/': dep('leaflet', 'dist/leaflet.css'),
  '/*STYLE*/': lire(join(ici, 'src/style.css')),
  '/*UPLOT_JS*/': sansFinScript(dep('uplot', 'dist/uPlot.iife.min.js')),
  '/*LEAFLET_JS*/': sansFinScript(dep('leaflet', 'dist/leaflet.js')),
  '/*MOTEUR*/': sansFinScript(lire(join(ici, 'src/moteur.js'))),
  '/*UI*/': sansFinScript(lire(join(ici, 'src/ui.js'))),
};
for (const [cle, val] of Object.entries(morceaux)) {
  if (!page.includes(cle)) throw new Error('Repère absent : ' + cle);
  page = page.split(cle).join(val);
}
const sorties = [join(ici, 'TrailPoche_Analyse.html'), join(ici, '../android/app/src/main/assets/analyse.html')];
for (const s of sorties) {
  if (!existsSync(dirname(s))) mkdirSync(dirname(s), { recursive: true });
  writeFileSync(s, page);
}
console.log(`Page construite (${(page.length / 1024).toFixed(0)} ko) :\n  ${sorties.join('\n  ')}`);
