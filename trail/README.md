# TrailPoche · analyse fine des montées et des descentes

[**Téléchargements (APK + logiciel PC)**](https://github.com/gregmey0/acceleroap/releases/tag/trailpoche) · [AccéléroAP](../README.md) · [ActiPoche Lab](../actipoche/README.md)

TrailPoche reprend la chaîne d'AccéléroAP / ActiPoche (accéléromètre brut, horodatage, fichiers
`.csv.gz` vidés toutes les 5 s, service au premier plan) pour un usage personnel en trail :
le téléphone reste dans la poche arrière ou dans le sac à la poitrine, et on obtient après coup
une lecture précise de chaque montée et de chaque descente.

Logiciel indépendant, dans son propre dossier : il ne partage aucun fichier avec AccéléroAP ni
ActiPoche, et son appli (`fr.lapec.trailpoche`) s'installe à côté des deux autres.

| | |
|---|---|
| `android/` | l'appli : enregistre accéléromètre (100 Hz), baromètre (25 Hz) et GPS (1 s), affiche les valeurs en direct, liste les sorties, les analyse sur place et les partage en ZIP |
| `analyse/` | le moteur d'analyse (JavaScript) et le logiciel PC : **une seule page HTML** (`TrailPoche_Analyse.html`), hors ligne, sans installation |
| `docs/format.md` | format des fichiers d'une sortie |

**Un seul moteur.** L'appli affiche la même page que le logiciel PC (vue intégrée) : les chiffres
sont identiques sur le téléphone et sur l'ordinateur. Pas de serveur, pas de compte, rien n'est
envoyé sur Internet (seul le fond de carte OpenStreetMap se charge, si on est connecté).

## Pourquoi c'est plus fin qu'une montre

* **Baromètre du téléphone** pour l'altitude (résolution de quelques centimètres), recalé sur
  le GPS : décalage de départ, puis **dérive météo corrigée** (médiane glissante sur 30 min de
  l'écart baromètre – GPS). Les vitesses verticales ne dépendent donc pas du bruit de l'altitude GPS.
* **Accéléromètre à 100 Hz** : pas, cadence, impact vertical à chaque pas, et allure
  (course / marche / arrêt) seconde par seconde. On voit où l'on bascule en marche dans une
  montée, la cadence de la marche rapide, les cm de dénivelé gagnés par pas, l'intensité des
  impacts en descente.
* **Indépendant de l'orientation** : la gravité est estimée (passe-bas 0,3 Hz) et le signal
  projeté sur la verticale. Poche arrière tête en bas, sac à plat contre la poitrine : même calcul.
* **Distance** par intégration de la vitesse Doppler du GPS (pas de cumul du bruit de position).
* **GPS couplable** : on peut couper le GPS du téléphone (batterie) et charger au PC le GPX de
  la montre ; il fournit la position et, s'il est meilleur, l'altitude de référence.

## Utilisation

**Avant la sortie (une fois)** : installer `TrailPoche.apk` (page Releases), ouvrir l'appli,
autoriser la position et la notification, puis *Réglages > Autoriser en arrière-plan* (sinon le
téléphone peut couper l'enregistrement pendant une longue course ; sur Honor / Huawei / Xiaomi,
vérifier aussi les réglages de la marque, comme pour ActiPoche).

**Au départ** : onglet *Course* > choisir l'emplacement du téléphone > *Démarrer*. Écran éteint,
le service continue. Pendant la course : altitude, D+/D−, vitesse verticale sur 1 min, distance,
vitesse et allure, pente, cadence. *Repère* (dans l'appli ou dans la notification) marque un
point : ravitaillement, sommet, chute…

**À l'arrivée** : *Arrêter*. Dans *Sorties* : **Analyser** (sur le téléphone) ou **Partager**
(ZIP par courriel, Drive, câble USB…).

**Sur l'ordinateur** : ouvrir `TrailPoche_Analyse.html` dans Edge, Chrome ou Firefox, glisser le
ZIP. Bouton *Ajouter un GPX de montre* pour coupler une trace. Plusieurs ZIP peuvent être ouverts
pour comparer les sorties.

| Onglet | Contenu |
|---|---|
| Profil | altitude (montées en orange, descentes en bleu, repères), vitesse verticale, vitesse et GAP (ou allure), pente, cadence avec la bande course / marche / arrêt, impacts ; axe en heure ou en distance ; **glisser pour zoomer**, les graphiques suivent, et le bandeau donne Δh, D+, vitesse verticale, vitesse, cadence, longueur de pas, cm par pas, % de course, impacts de la zone affichée |
| Montées et descentes | découpage automatique, tableau triable : durée, distance, Δh, pente moyenne et p90, vitesse verticale (totale et en mouvement), vitesse, allure, GAP, cadence, longueur de pas, cm/pas, impacts (médiane, p95), course / marche / arrêt ; clic sur une ligne = zoom sur le profil |
| Pente → vitesse | votre courbe personnelle : vitesse horizontale, vitesse verticale, GAP, cadence ou % de course par classe de pente de 2,5 % ; 1re contre 2e moitié de la sortie (fatigue) ; autres sorties superposées |
| Carte | trace colorée par pente, vitesse verticale, allure ou segment ; le point suit le curseur des graphiques |
| Réglages | recalage du baromètre, source de position, décalage d'horloge du GPX, seuils de pente et de dénivelé des segments, fenêtres de calcul, seuils de cadence course / marche… (mémorisés) |
| Exports | segments (CSV), données seconde par seconde (CSV), GPX avec l'altitude recalée, courbe pente → vitesse (CSV) ; point-virgule et virgule décimale pour Excel |

## Méthode (résumé)

1. **Altitude** : pression → altitude standard, médiane par seconde, lissage 2 × 5 s ; recalage
   sur l'altitude GPS précise (précision verticale ≤ 15 m) : dérive si ≥ 120 points sur ≥ 30 min,
   sinon décalage constant, sinon altitude de départ saisie. Sans baromètre : altitude GPS lissée.
   Les téléphones antérieurs à Android 14 donnent l'altitude GPS au-dessus de l'ellipsoïde :
   correction de 50 m en France (réglable).
2. **Accéléromètre** : rééchantillonnage 100 (ou 50) Hz, gravité par passe-bas, accélération
   verticale dynamique ; pas = pics du passe-bande 0,7–4 Hz au-dessus d'un seuil adaptatif
   (moyenne de |signal| sur ±2 s, au moins 0,10 g), ≥ 0,25 s entre deux pas, séquences d'au moins
   4 pas ; impact = maximum de l'accélération verticale (passe-bas 20 Hz) autour du pas, en g.
3. **Allure** (fenêtres de 5 à 10 s, vote sur 7 s) : arrêt si cadence < 30 et agitation < 0,05 g ;
   course si cadence ≥ 140 pas/min, ou ≥ 120 avec impacts ≥ 2 g ; sinon marche.
4. **Vitesse verticale** : différence centrée sur 30 s. **Pente** : différence centrée sur 50 m
   de distance. **GAP** : vitesse × coût de Minetti (2002) à cette pente / coût à plat.
5. **Segments** : pente ≥ +5 % = montée, ≤ −5 % = descente (sans GPS : ±150 m/h) ; tronçons de
   moins de 45 s fusionnés ; montées et descentes de moins de 10 m de dénivelé requalifiées en
   plat ; frontières replacées sur les vrais sommets et creux.

## Vérifications

`analyse/tests/simulateur.py` fabrique une sortie de 2 h (16,2 km, 860 m D+, ravitaillement de
3 min) au format de l'appli, avec téléphone de travers dans la poche arrière (ou à plat dans le
sac), dérive météo de −1,5 hPa et GPS bruité. Le moteur retrouve (`tests/test_moteur.cjs`) :
distance à 0,1 % près, D+ à 1 m près, nombre de pas exact, cadence à ±2 pas/min, temps de course /
marche / arrêt à ±1 point, les 6 montées et descentes avec leur dénivelé (±5 m) et leur vitesse
verticale (±4 %). Même résultat avec le GPS du téléphone coupé et le GPX de la montre.
`tests/test_page.cjs` ouvre la page dans Chromium et parcourt tous les onglets. Le calcul en
direct de l'appli a ses tests unitaires (`android/app/src/test`).

```bash
cd trail/analyse
npm install --no-save uplot@1.6.31 leaflet@1.9.4
node construire.mjs                       # reconstruit la page (PC + appli)
python tests/simulateur.py /tmp/sim1 && node tests/test_moteur.cjs /tmp/sim1 --verbeux
```

## Limites à garder en tête

* **Validé sur données simulées seulement.** Les seuils (pas, course / marche, impacts) sont à
  vérifier sur vos propres sorties : comparer cadence et pas à ceux de la montre, et l'allure à
  ce que vous savez de la sortie. Un téléphone qui ballotte dans une poche lâche peut ajouter des
  pics parasites ; poche serrée ou sac bien ajusté donnent le meilleur signal.
* **Impacts** : mesurés là où est le téléphone (bassin ou buste), pas au pied ; à comparer entre
  vos sorties avec le même emplacement, pas avec des valeurs publiées au tibia.
* **Baromètre** : le vent ou une poche fermée hermétiquement peuvent créer de petites variations
  de pression ; la correction de dérive suppose une altitude GPS correcte en moyenne sur 30 min.
* **Batterie** : le GPS chaque seconde est le poste le plus gourmand ; mesurez la consommation
  de votre téléphone sur une sortie de 2 h. Pour un ultra (105 km du Ventoux), GPS toutes les
  5 s, ou GPS coupé + GPX de la montre.
* L'appli n'a pas encore été essayée sur un vrai téléphone : premier essai conseillé sur une
  sortie courte.
