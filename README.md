# AccéléroAP

Mesure de l'activité physique au travail avec l'accéléromètre du téléphone.

* **`android/`** : l'appli Android. Elle enregistre le signal brut pendant la journée,
  affiche quelques indicateurs au participant et exporte les données.
* **`analyse/`** : l'outil d'analyse sur ordinateur (Python). Il lit les exports et calcule
  les paramètres classiques de l'accélérométrie : ENMO, MAD, non-port, temps par intensité,
  bouts, sédentarité, pas, cadence, intensity gradient, MX, posture et counts (facultatif).
  Il produit des tableaux CSV et Excel ainsi qu'un rapport HTML par participant.
* **`docs/`** : format des fichiers, dictionnaire des variables, références des seuils,
  protocole de validation.

L'appli et l'outil utilisent **les mêmes algorithmes** (rééchantillonnage à 30 Hz, détection
des pas, ENMO, MAD) : les chiffres vus par le participant correspondent à ceux de l'analyse.
Un test automatique le vérifie (`analyse/tests`).

---

## 1. L'appli Android

### Ce qu'elle fait

| Onglet | Contenu |
|---|---|
| Aujourd'hui | bouton Démarrer/Arrêter ; pas (avec objectif), minutes actives, temps immobile, plus longue immobilité, pauses actives, pas par heure |
| Historique | les jours enregistrés |
| Export | choix des jours, création d'une archive .zip envoyée par courriel, Drive, etc. ; effacement des jours exportés |
| Réglages | identifiant, emplacement du téléphone, objectif, arrêt automatique, **mode étude** (masque les résultats), rappel quotidien, optimisation de batterie |

Pendant l'enregistrement, un service au premier plan (type « santé ») lit l'accéléromètre
à 50 Hz, même écran éteint, et affiche une notification permanente. Il écrit le signal brut,
un fichier par heure, et calcule les minutes au fil de l'eau. Il note aussi le podomètre
intégré du téléphone pour comparaison. L'enregistrement s'arrête seul après la durée choisie
(11 h par défaut).

### Installer l'appli

**Option A : Android Studio.** Ouvrez le dossier `android/`, attendez la synchronisation
Gradle, branchez le téléphone (débogage USB activé) et cliquez sur *Run*.

**Option B : sans rien installer, avec GitHub.** Déposez ce dossier dans un dépôt GitHub.
Le fichier `.github/workflows/android.yml` compile l'appli automatiquement. Dans l'onglet
*Actions*, ouvrez la dernière exécution et téléchargez *AcceleroAP-apk*. Installez ensuite le
fichier `app-debug.apk` sur le téléphone (il faut autoriser l'installation d'applications de
cette source).

### Consignes pour les participants

1. Dans *Réglages*, saisir l'identifiant, choisir l'emplacement du téléphone et retirer
   AccéléroAP de l'optimisation de batterie.
2. En arrivant au travail : *Démarrer l'enregistrement*. L'arrêt est automatique, ou se fait
   avec *Arrêter*, ou depuis la notification.
3. Garder le téléphone sur soi, de préférence dans la poche avant du pantalon.
4. En fin d'étude : *Export*, puis envoyer l'archive au chercheur.

Les données restent sur le téléphone, dans `Android/data/fr.lapec.acceleroap/files/donnees`
(accessible en USB). Elles ne sont envoyées nulle part sans action du participant.

---

## 2. L'outil d'analyse

### Installation (une fois)

Python 3.10 ou plus récent :

```bash
cd analyse
pip install -r requirements.txt
```

### Essai sur des données simulées

```bash
python -m acceleroap simuler donnees_test --participants 2 --jours 3
python -m acceleroap analyser donnees_test -s resultats_test
```

Ouvrez ensuite `resultats_test/rapports/index.html`.

### Analyse d'une étude

1. Placez toutes les archives reçues (.zip) dans un dossier, par exemple `exports/`.
   Plusieurs archives d'un même participant sont fusionnées.
2. Facultatif : créez un fichier de paramètres et modifiez-le (seuils, période de travail,
   règles de non-port, etc.). Il est commenté en français.
   ```bash
   python -m acceleroap config mon_etude.toml
   ```
3. Lancez :
   ```bash
   python -m acceleroap analyser exports -s resultats --config mon_etude.toml
   ```

### Ce qui est produit

| Fichier | Contenu |
|---|---|
| `synthese_jours.csv` | une ligne par participant et par jour (≈ 60 variables) |
| `synthese_participants.csv` | moyenne des jours valides par participant |
| `profil_horaire.csv` | pas, ENMO, MVPA, sédentarité par heure |
| `synthese.xlsx` | les trois tableaux, plus une feuille « dictionnaire » qui définit chaque variable |
| `participants/<id>/minutes_<date>.csv` | données minute par minute (classe d'intensité, non-port, pas, posture…) |
| `participants/<id>/qualite.json` | calibration, bruit du capteur, messages |
| `rapports/` | rapport HTML par participant : tableau par jour, profil horaire, frise de chaque journée |
| `parametres_utilises.json` | paramètres et version, pour la traçabilité |

### Étapes de l'analyse

1. Lecture et fusion des exports. Les fichiers interrompus par un arrêt brutal sont
   récupérés.
2. Rééchantillonnage sur une grille commune à 30 Hz, sans interpolation à travers les trous
   de plus de 1 s.
3. Autocalibration sur la gravité (van Hees 2014), appliquée seulement si elle améliore
   l'erreur.
4. Détection des pas : passe-bande 0,5–3 Hz, pics, séquences d'au moins 4 pas.
5. Époques de 5 s, 6 s (MAD) et 60 s : ENMO, MAD, inclinaison du téléphone.
6. Non-port selon la règle de van Hees (GGIR), plus une règle propre au téléphone : *posé
   sur une table*, il ne mesure plus que le bruit de son capteur.
7. Classes d'intensité : ENMO (Hildebrand, hanche, par défaut), MAD (Vähä-Ypyä) et cadence
   (Tudor-Locke). Ensuite : bouts de MVPA (≥ 10 min, 80 %), périodes sédentaires,
   interruptions de la sédentarité, bandes de cadence, intensity gradient et MX (Rowlands),
   posture assis/debout si le téléphone est en poche avant, counts ActiGraph si le paquet
   `agcounts` est installé.

Les seuils et leurs références sont dans `docs/references.md`. Chaque variable est définie
dans `docs/dictionnaire_variables.md`.

### Tests

```bash
cd analyse
python -m pytest tests -q
```

---

## 3. Limites à garder en tête

* **Le téléphone doit être porté.** Posé sur une table, il ne mesure plus rien. Ces minutes
  sont exclues (règle « téléphone posé »), ce qui réduit la durée de port. Elles ne doivent
  pas être comptées comme sédentaires.
* **Les seuils publiés viennent de capteurs de recherche** portés à la hanche ou au poignet,
  pas d'un téléphone en poche. La détection des pas et la règle « téléphone posé » ont été
  réglées sur des données simulées. Une validation est nécessaire avant l'étude : voir
  `docs/protocole_validation.md`.
* **Fabricants et batterie.** Certaines marques arrêtent les applis en arrière-plan malgré le
  service au premier plan. D'où le réglage d'optimisation de batterie, et le contrôle de la
  durée enregistrée chaque jour dans l'analyse.
* **Counts ActiGraph.** Ils dépendent du paquet `agcounts`, qui fonctionne avec Python ≤ 3.12
  à ce jour. Cette partie n'a pas pu être testée.

## 4. Suite prévue

* Appli iPhone : enregistrement par `CMSensorRecorder` (jusqu'à 12 h, récupération en fin
  de journée), avec le même format d'export (`docs/format_export.md`) et les mêmes calculs.
* Ajustement des paramètres propres au téléphone après la validation.
