# ActiPoche Lab · version d’essai indépendante

[**Téléchargements Android et Windows sur GitHub Actions**](https://github.com/gregmey0/acceleroap/actions/runs/49086095044#artifacts) · [Version originale AccéléroAP](https://github.com/gregmey0/acceleroap/tree/main)

Connectez-vous à GitHub pour télécharger les archives de compilation en bas de page. Extrayez chaque ZIP avant d’ouvrir son contenu. Les fichiers de la rubrique Releases d’AccéléroAP correspondent à l’application originale.

| Essai | Fichier | Première action |
|---|---|---|
| Android | ActiPoche-Lab.apk | Installer à côté d’AccéléroAP. Choisir un code de test inédit, par exemple TST901. |
| Windows | ActiPoche-Lab.exe | Cliquer sur **Essai avec des données simulées**, puis **Qualité et validation** dans l’explorateur. |
| Résultats existants | [Module autonome](analyse/acceleroap/static/recherche.html) | Télécharger le fichier brut et l’ouvrir dans un navigateur. Cliquer sur **Ouvrir mon analyse** et choisir l’ancien explorateur.html ou synthese_jours.csv. |

## Récupérer des journées déjà sur le cloud

L’application Windows peut lire les ZIP de l’ancien téléphone. Gardez le dossier de résultats séparé proposé sous Documents/ActiPocheLab. Pour afficher les archives, sélectionnez Nextcloud, indiquez votre adresse WebDAV complète jusqu’au dossier contenant les ZIP et votre identifiant, puis cliquez sur **Voir les ZIP du cloud**. Saisissez le mot de passe d’application de votre compte. La liste ne parcourt pas les sous-dossiers.

Pour traiter les données, **Lancer l’analyse** copie les archives dans archives_recues et met à jour la base locale. Le module HTML lit un instantané des résultats. Il faut relancer l’analyse pour actualiser ces résultats.

## Tester le téléphone sans mélanger les études

Utilisez un dossier de dépôt de test distinct ou laissez l’envoi automatique désactivé et partagez le ZIP localement. Un test de fiabilité contrôle le capteur. Pour produire une vraie journée, utilisez ensuite **Démarrer l’enregistrement**, marchez quelques minutes et arrêtez. L’onglet **Export** permet de récupérer le ZIP. Dans le logiciel, choisissez comme source le dossier local contenant ce ZIP et une destination distincte. Un essai court apparaît dans les contrôles mais reste sous le minimum de 4 h de l’analyse de sensibilité.

L’identifiant Android est fr.lapec.actipochelab. La base par défaut est actipoche_lab.sqlite. Le format interne des archives est conservé pour la compatibilité. Les seuils de posture et de non-port restent expérimentaux.

---

## Documentation technique de la version d’origine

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

## En bref : les étapes d'une étude

**Une fois, côté laboratoire**
1. Sur cloud.univ-avignon.fr : créer un dossier `AcceleroAP_depot` et un lien de partage en
   mode « Dépôt de fichiers » (avec mot de passe et date d'expiration).
2. Créer un « mot de passe d'application » Nextcloud (Paramètres personnels > Sécurité) pour
   l'outil d'analyse, et noter l'adresse WebDAV du dossier (Fichiers > Paramètres des
   fichiers > WebDAV, + `/AcceleroAP_depot`).
3. Sous Windows : télécharger **AcceleroAP-Analyse.exe** (page Releases) ; rien d'autre à
   installer. Ailleurs : installer Python et l'outil (`pip install -r analyse/requirements.txt`),
   puis écrire un fichier de paramètres (`python -m acceleroap config mon_etude.toml`) avec la
   section `[nextcloud]` remplie.

**Pour chaque participant (5 minutes)**
4. Installer l'APK, puis dans Réglages : identifiant, emplacement du téléphone, lien de
   dépôt + mot de passe, **Tester l'envoi**. Dans l'onglet **Fiabilité** : contrôles,
   réglages de la marque, puis **test de 30 min** à réussir avant la première journée
   (voir le guide d'installation par marque).

**Chaque jour de mesure (participant)**
5. *Démarrer l'enregistrement* en arrivant ; arrêt automatique (ou bouton *Arrêter*).
6. La journée part seule au laboratoire ; l'appli affiche « Journée envoyée au laboratoire ✓ ».

**Quand vous voulez (chercheur)**
7. Dans AcceleroAP-Analyse.exe, *Lancer l'analyse* ; ou, en ligne de commande, une commande
   récupère les nouvelles archives sur Nextcloud et met la base à jour :
   ```bash
   python -m acceleroap base -b etude/acceleroap_etude.sqlite -c mon_etude.toml
   ```
   Résultat : `acceleroap_etude.sqlite`, `acceleroap_etude.xlsx`, `rapports/` et une copie
   locale des archives dans `archives_recues/`.

---

## 1. L'appli Android

### Ce qu'elle fait

| Onglet | Contenu |
|---|---|
| Aujourd'hui | bouton Démarrer/Arrêter ; pas (avec objectif), minutes actives, temps immobile, plus longue immobilité, pauses actives, pas par heure |
| Historique | les jours enregistrés |
| Export | état de chaque jour (envoyé, en attente), **Envoyer au laboratoire**, partage d'une archive .zip (courriel, Drive…), effacement des jours envoyés |
| Fiabilité | contrôles automatiques (optimisation de batterie, économie d'énergie…), réglages propres à la marque du téléphone avec raccourcis, **test de fiabilité** de 10 ou 30 min |
| Réglages | identifiant, emplacement du téléphone, objectif, arrêt automatique, **mode étude** (masque les résultats), rappel quotidien, **lien de dépôt du laboratoire** et test d'envoi, optimisation de batterie |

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

### Centralisation des données (dépôt Nextcloud)

1. Dans votre Nextcloud, créez un dossier (par exemple `AcceleroAP_depot`) et un lien de partage
   en mode **« Dépôt de fichiers » / « File drop »**. Les participants pourront déposer des
   fichiers sans voir le contenu du dossier. Un mot de passe et une date d'expiration sont
   conseillés.
2. Dans l'appli (Réglages > Envoi au laboratoire), collez ce lien et le mot de passe, puis
   touchez **Tester l'envoi** : un petit fichier `test_connexion_….txt` doit apparaître dans le
   dossier.
3. À la fin de chaque enregistrement, l'appli envoie la journée
   (`AcceleroAP_<participant>_<date>_<heure>.zip`). Sans réseau, elle réessaie seule. Le
   participant voit « Journée envoyée au laboratoire ✓ ». Le bouton **Envoyer au laboratoire**
   de l'onglet Export permet aussi de renvoyer des jours choisis.
4. Mettez la base à jour depuis votre ordinateur : l'outil va chercher lui-même les nouvelles
   archives sur Nextcloud (voir 2.).

---

## 2. L'outil d'analyse

### Sous Windows, sans rien installer (le plus simple)

1. Page **Releases** du dépôt GitHub > « AccéléroAP – outil d'analyse pour Windows » >
   télécharger **AcceleroAP-Analyse.exe**.
2. Double-cliquer dessus. Au premier lancement, Windows peut afficher « Windows a protégé
   votre ordinateur » : *Informations complémentaires* > *Exécuter quand même*. L'ouverture
   prend 10 à 20 secondes.
3. Dans la fenêtre :
   * **1. Données** : le dossier qui contient les archives `.zip` (dossier Nextcloud
     synchronisé, téléchargement…), ou directement le dépôt Nextcloud (adresse WebDAV +
     identifiant ; le mot de passe d'application est demandé à chaque lancement) ;
   * **2. Résultats** : le fichier de la base de l'étude (dans un dossier auquel vous seul avez
     accès), ou un dossier pour une analyse ponctuelle ;
   * **3. Paramètres** (facultatif) : un fichier de paramètres, ou *Créer un fichier de
     paramètres…* pour en écrire un commenté à modifier.
4. **Lancer l'analyse**. Les rapports (graphiques par participant et par jour) s'ouvrent dans
   le navigateur ; les boutons du bas ouvrent le tableau Excel et le dossier des résultats.

*Essai avec des données simulées* montre le résultat sans données réelles. La fenêtre fait
exactement la même chose que les commandes ci-dessous (`base` et `analyser`).

### Explorateur des données

Chaque analyse produit aussi `explorateur.html`, à côté de la base (ou dans le dossier des
résultats), ouvert automatiquement dans le navigateur. Il fonctionne hors ligne : aucune
donnée ne quitte l'ordinateur.

* **Filtres** : participants, groupes (si un fichier des participants est fourni), jours
  valides, jours de la semaine, période, semaines d'étude.
* **Répartition du temps** : camembert de la journée moyenne (assis, debout immobile,
  léger, modéré, vigoureux, non porté, sans données), ou un camembert par participant ou par
  jour ; en minutes ou en %.
* **Journée** : un jour choisi, minute par minute : bande d'intensité, bande de posture,
  ENMO avec les seuils, pas par minute ; survol pour le détail d'une minute. Un clic sur une
  barre de *Variables* (par jour) ou une ligne du *Tableau* ouvre ce jour.
* **Variables** : une variable par participant (moyenne de ses jours, IC 95 %) ou par jour,
  avec n, moyenne, écart-type, IC 95 %, médiane, min, max.
* **Comparaisons** : semaine / week-end (apparié, mêmes participants) ou groupes de
  participants (Welch) ; différence avec IC 95 %, taille d'effet (dz ou g de Hedges) avec
  IC 95 %, et p. Chaque participant compte une fois (moyenne de ses jours). Option
  *toutes les variables* : un tableau des groupes sur l'ensemble des variables.
* **Semaines** : évolution semaine par semaine, par groupe (moyenne et IC 95 %) ; entre une
  semaine de référence et une semaine de comparaison : évolution dans chaque groupe (apparié),
  différence des évolutions (Welch) et effet ajusté sur la référence (analyse de covariance),
  le résultat principal d'un essai avant / après avec groupe témoin. Semaine 1 = les 7 jours
  à partir de la date d'inclusion de la fiche (sinon du premier jour mesuré).
* **Profil horaire** : pas, MVPA, sédentarité ou ENMO par heure.
* **Tableau** : par jour, par participant ou par participant × semaine (format attendu par
  R / Jamovi pour un modèle mixte), export CSV pour Excel.

**Fiche des participants** : bouton *Ouvrir la fiche…* dans la fenêtre. Colonnes prévues :
code d'anonymat (3 lettres + 3 chiffres, celui saisi dans l'appli), groupe, sexe, date de
naissance, date d'inclusion, âge (calculé à la date d'inclusion), taille, poids, IMC (calculé),
remarques, et des colonnes libres (*Ajouter une colonne…*). Chaque ligne enregistrée est
écrite dans `participants.csv` à côté de la base (séparateur `;`, s'ouvre dans Excel). La
fiche signale les codes présents dans les données mais absents de la fiche, et inversement.
Dans l'explorateur, groupe, sexe et colonnes libres deviennent des filtres et des critères de
comparaison ; âge, taille, poids et IMC des variables décrivant l'échantillon. La date de
naissance et les remarques ne sont jamais copiées dans l'explorateur. La fiche contient des
données personnelles : gardez-la avec la base, dans un dossier auquel vous seul avez accès.

### Installation avec Python (Windows, Mac, Linux)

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

### Base d'étude centralisée (recommandé)

**Récupération directe sur Nextcloud** (rien à synchroniser) :

```bash
python -m acceleroap base --nextcloud "https://cloud.univ-avignon.fr/remote.php/dav/files/IDENTIFIANT/AcceleroAP_depot" --utilisateur IDENTIFIANT --base "D:/Etude/acceleroap_etude.sqlite"
```

ou, plus court, avec la section `[nextcloud]` remplie dans le fichier de paramètres :

```bash
python -m acceleroap base -b "D:/Etude/acceleroap_etude.sqlite" -c mon_etude.toml
```

Le mot de passe d'application est demandé à chaque lancement. Il n'est écrit nulle part,
sauf si vous le placez vous-même dans la variable d'environnement `ACCELEROAP_MDP` (utile
pour une mise à jour automatique planifiée chaque nuit avec le Planificateur de tâches de
Windows ou cron). Les archives sont copiées dans `archives_recues/` à côté de la base : elles
existent donc en double, sur Nextcloud et sur votre ordinateur.

**Avec un dossier déjà synchronisé** par le client Nextcloud :

```bash
python -m acceleroap base "chemin/vers/Nextcloud/AcceleroAP_depot" --base "D:/Etude/acceleroap_etude.sqlite"
```

* Seuls les participants qui ont de **nouvelles archives** sont recalculés (quelques secondes
  par jour de données). Relancez la commande quand vous voulez, par exemple chaque matin.
* **Pas de doublons** : une ligne par participant et par jour. Si une journée est renvoyée, ou
  si Nextcloud a renommé un renvoi en « … (2).zip », la journée est recalculée et remplacée.
* Si vous modifiez le fichier de paramètres, toute la base est recalculée avec les nouveaux
  paramètres. `--tout` force un recalcul complet.
* À côté de la base sont produits `acceleroap_etude.xlsx` (feuilles jours, participants,
  profil horaire, qualité, archives reçues, dictionnaire) et le dossier `rapports/`.
* La base SQLite (tables `jours`, `minutes`, `profil_horaire`, `qualite`, `fichiers`) s'ouvre
  dans R, Python, DB Browser for SQLite, ou s'importe dans Excel. Placez-la **hors** du dossier
  de dépôt, dans un dossier auquel vous seul avez accès.

### Plusieurs investigateurs

1. Le propriétaire du dossier de dépôt le **partage** avec le compte Nextcloud de l'autre
   investigateur (partage interne, pas le lien de dépôt public). **Lecture seule** suffit :
   l'outil ne fait que lire et télécharger les archives.
2. Chaque investigateur crée **son** mot de passe d'application (Paramètres personnels >
   Sécurité) et prend **son** adresse WebDAV (Fichiers > Paramètres des fichiers > WebDAV) :
   elle contient son propre identifiant. Il y ajoute le chemin du dossier tel qu'il apparaît
   dans **ses** fichiers (par exemple `…/dav/files/SON_ID/AcceleroAP_depot`, ou
   `…/Partagés avec moi/AcceleroAP_depot` selon le serveur ; espaces et accents acceptés).
3. Chacun tient sa base sur son ordinateur, dans un dossier auquel lui seul a accès. Avec le
   même fichier de paramètres et la même version de l'outil, les résultats sont identiques.
   Ne faites pas écrire deux personnes dans une même base SQLite synchronisée par Nextcloud
   (copies en conflit, base abîmée). Pour partager les résultats, l'un met à jour la base et
   dépose l'Excel, les rapports et l'explorateur dans un dossier partagé entre vous seuls.
4. La fiche des participants (`participants.csv`) : une seule personne la modifie ; l'autre
   en reçoit une copie (dossier partagé restreint), indiquée dans le champ *Participants*.

Chaque compte qui a accès au dépôt voit toutes les archives (données de santé) : listez les
investigateurs ayant accès dans le protocole et le registre du DPO, et retirez le partage en
fin d'étude.

### Analyse ponctuelle d'un dossier d'exports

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
* **Fabricants et batterie.** La plupart des marques mettent en pause ou ferment les applis en
  arrière-plan malgré le service au premier plan (un Honor non réglé a perdu 58 % d'une
  journée). D'où l'onglet Fiabilité (réglages + test), l'alarme de contrôle qui relance le
  capteur ou l'enregistrement, et, dans l'analyse, les minutes sans données et les réglages
  du téléphone notés dans chaque archive.
* **Counts ActiGraph.** Ils dépendent du paquet `agcounts`, qui fonctionne avec Python ≤ 3.12
  à ce jour. Cette partie n'a pas pu être testée.

* **Sécurité du dépôt.** Les archives sont envoyées en HTTPS vers votre Nextcloud et ne
  contiennent que l'identifiant du participant (pas de nom). Le mot de passe du lien de dépôt
  est conservé en clair dans les réglages de l'appli : utilisez un mot de passe propre à
  l'étude, et faites valider le circuit par votre DPO.

## 4. Suite prévue

* Appli iPhone : enregistrement par `CMSensorRecorder` (jusqu'à 12 h, récupération en fin
  de journée), avec le même format d'export (`docs/format_export.md`) et les mêmes calculs.
* Ajustement des paramètres propres au téléphone après la validation.
