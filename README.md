# AccéléroAP

> Ce dépôt contient deux logiciels indépendants : **AccéléroAP** (ce document, dossiers
> `android/`, `analyse/`, `docs/`) et **ActiPoche Lab** (dossier [`actipoche/`](actipoche/README.md)).
> Ils ne partagent aucun fichier : une modification de l'un ne change pas l'autre.

Mesure de l'activité physique et de la sédentarité au travail avec l'accéléromètre du téléphone.

* **L'appli Android** (`android/`) enregistre le signal pendant la journée et l'envoie.
* **Le logiciel PC** (`analyse/`) réunit les journées, vérifie leur qualité, analyse, compare et
  imprime les bilans. Il peut confronter le téléphone à un capteur Axivity ou ActiGraph.
* **`docs/`** : format des fichiers, variables, références, protocole de validation, publication.

![Vue d'ensemble de l'étude](docs/logiciel/vue_ensemble.png)

## Les étapes d'une étude

**Une fois**
1. Sur Nextcloud, créez un dossier de dépôt et un lien de partage en mode « Dépôt de fichiers »,
   avec mot de passe et date d'expiration.
2. Téléchargez **AcceleroAP-Analyse.exe** (page *Releases*) et ouvrez-le. *Créer une étude*, puis
   *Réglages* : adresse WebDAV du dossier et identifiant Nextcloud, ou un dossier de l'ordinateur.
3. *Participants* : ajoutez-les. Chacun reçoit un code d'anonymat (3 lettres + 3 chiffres).
4. *Préparer les téléphones* : collez le lien de dépôt, choisissez les réglages, imprimez les codes QR.

**Pour chaque participant (5 minutes)**

5. Installez `AcceleroAP.apk` (page *Releases*), ouvrez l'appli, touchez *Scanner mon code*.
   L'accueil guidé explique chaque autorisation, puis propose le test de fiabilité de 30 minutes.

**Chaque jour de mesure**

6. Le participant touche *Démarrer la mesure* en arrivant. Elle s'arrête seule et la journée part.

**Quand vous voulez**

7. Dans le logiciel, *Actualiser les données*.

---

## 1. L'appli Android

| Onglet | Contenu |
|---|---|
| Aujourd'hui | démarrer, terminer ou reprendre la mesure ; frise de la journée ; pas et mouvements si l'étude les montre ; alerte si des mesures manquent |
| Journées | état de chaque journée (envoyée, en attente, refusée, sur ce téléphone seulement), envoi, partage d'une archive, effacement |
| Explorer | graphiques détaillés pour les curieux : une journée minute par minute, ou l'évolution d'une journée à l'autre |
| Réglages | rappel, emplacement du téléphone, fiabilité, conseils, **espace investigateur** |

L'**espace investigateur**, protégé par un code si vous en choisissez un, regroupe ce que le
participant n'a pas à toucher : code d'anonymat, lien d'envoi et son test, mode étude, durée.

Garanties sur les données :
* une journée garde le code de la personne mesurée, même si le code de l'appli change ensuite ;
* une journée ne peut être effacée que si le serveur a confirmé l'avoir reçue, ou si la personne a
  confirmé qu'une archive partagée est bien arrivée ;
* une mesure reprise après l'envoi remet la journée « à envoyer » ;
* en mode étude, la frise montre seulement que la mesure fonctionne, et l'onglet *Explorer* disparaît.

L'onglet **Explorer** se calcule sur le téléphone, sans rien envoyer, à partir des journées qui y sont
encore (70 au plus) et de la seule personne dont le code est réglé.

| Vue | Graphiques |
|---|---|
| Une journée | minute par minute (mouvement ou pas), répartition du temps, pas cumulés comparés aux autres journées, assis / debout (poche avant), moments sans bouger, allure de marche |
| Dans le temps | par jour ou par semaine, au choix ramené à 8 h de mesure ; heures actives ; journée type ; repères personnels |

Pendant la mesure, un service au premier plan (type « santé ») lit l'accéléromètre à 50 Hz, même
écran éteint. Il écrit le signal brut, calcule les minutes au fil de l'eau et note le podomètre du
téléphone pour comparaison. Les données restent dans `Android/data/fr.lapec.acceleroap/files/donnees`.
Rien n'est transmis sans lien d'envoi réglé ou partage volontaire.

Les algorithmes (30 Hz, pas, ENMO, MAD) sont les mêmes que ceux du logiciel : un test compare le
vrai code Kotlin au code Python sur un même signal. Deux différences subsistent, sans effet sur
l'analyse : l'appli ne corrige pas l'étalonnage du capteur (autocalibration) et compte le
téléphone posé comme « sans bouger ». Ses chiffres sont donc indicatifs.

Images de tous les écrans : [`docs/ecrans`](docs/ecrans).

## 2. Le logiciel PC

### Installer

Windows : **AcceleroAP-Analyse.exe**, rien d'autre. Au premier lancement, Windows peut afficher
« Windows a protégé votre ordinateur » : *Informations complémentaires*, puis *Exécuter quand même*.
La fenêtre utilise Edge ou Chrome, déjà présents ; tout reste sur l'ordinateur.

Mac, Linux, ou Windows avec Python 3.10 ou plus récent :

```bash
cd analyse
pip install -r requirements.txt
python -m acceleroap interface
```

### Ce qu'il contient

| Page | Pour quoi faire |
|---|---|
| Vue d'ensemble | dernière journée de chacun, points à vérifier, journée moyenne |
| Participants | fiche (code, groupe, sexe, âge, IMC, colonnes libres), écrite dans `participants.csv` |
| Suivi du recueil | calendrier des journées reçues, valides, incomplètes ou exclues ; réglages des téléphones |
| Journée | intensité, posture, ENMO et pas minute par minute ; **exclusion** d'une journée avec un motif |
| Description | répartition du temps, une variable par participant, profil horaire |
| Groupes et évolution | groupes, semaine / week-end, avant / après, toutes les variables |
| Analyse comparative | étude « Validation du logiciel » : ajouter les fichiers d'un capteur à un participant, puis comparer |
| Analyse poussée | toutes les variables, sensibilité à la durée de port, modèle mixte, classes apprises, autre référence |
| Bilan individuel | une page A4 par participant, à imprimer ou à enregistrer en PDF |
| Tableau | valeurs par journée, participant ou participant × semaine ; export CSV |
| Préparer les téléphones | codes QR de réglage |
| Réglages | origine des données, règles d'analyse, autres études |

Chaque figure s'exporte en PNG (300 ppp) ou en SVG. L'option *Ramener à 8 h de port* rend comparables
des journées de durées différentes.

**Voir la démonstration** crée une étude simulée de 10 participants.

### Statistiques

Chaque participant compte une fois (moyenne de ses journées). Les différences sont données avec leur
IC 95 %, puis la taille d'effet et son IC, puis le p.
* **Groupes** : Welch, g de Hedges. **Avant / après** : test apparié, dz. IC par la loi t non centrale.
* **Essai avec groupe témoin** : analyse de covariance ajustée sur la semaine de référence.
* **Toutes les variables** : p ajustés (Benjamini-Hochberg) ; analyse exploratoire.
* **Accord** : Bland-Altman avec journées répétées par participant, IC des limites par la méthode MOVER ;
  ICC(A,1) et son IC, erreur absolue moyenne, kappa par minute.
* **Modèle mixte** : groupe, semaine et interaction, ordonnée aléatoire par participant, REML.

Ces calculs sont vérifiés contre scipy et par simulation (`analyse/tests/test_statistiques.py`).

### Le dossier d'une étude

| Fichier | Contenu |
|---|---|
| `acceleroap_etude.sqlite` | la base : jours, minutes, profil horaire, qualité, exclusions, archives, capteurs appariés |
| `acceleroap_etude.xlsx` | les mêmes tableaux et le dictionnaire des variables |
| `explorateur.html` | la page de résultats, à consulter ou à transmettre sans rien installer |
| `rapports/bilan_<code>.html` | un bilan par participant, avec ses seules données |
| `participants.csv` | la fiche (données personnelles : à protéger) |
| `etude.json`, `parametres.toml` | réglages de l'étude, jamais de mot de passe |
| `archives_recues/` | copie des archives Nextcloud |
| `classes_apprises/` | grilles d'annotation et résultats de l'apprentissage, si vous l'utilisez |

**La base ne perd pas de journée toute seule.** Si une archive n'est plus dans le dossier choisi, ses
journées restent dans la base et le logiciel le signale. Une journée renvoyée remplace la précédente.
Une base de la version 1 s'ouvre directement : elle est copiée, mise à niveau, puis recalculée.

Placez ce dossier hors du dossier de dépôt, là où vous seul avez accès.

### Comparer le téléphone à un capteur

L'étude ne lit que les archives des téléphones. Un fichier de capteur placé dans le même dossier est
laissé de côté. Pour comparer :

1. page *Analyse comparative*, **Apparier un participant** ;
2. choisissez un participant déjà mesuré par son téléphone, puis le ou les fichiers du capteur :
   Axivity AX3 / AX6 (`.cwa`) ou ActiGraph (`.gt3x`), quel que soit leur nom ;
3. indiquez s'il était porté à la hanche ou au poignet : les seuils d'intensité en dépendent.

Dès **2 minutes communes**, la journée est comparée et le participant entre dans l'étude « Validation
du logiciel ». Les autres pages de résultats ne changent pas.

| Temps comparé | Minutes retenues |
|---|---|
| **Portés en même temps** (par défaut) | portées sur les deux appareils à la fois ; le temps où un seul enregistre, ou où l'un des deux est posé, est écarté |
| Enregistrés en même temps | enregistrées par les deux, portées ou non |
| Toute la journée de chacun | chaque appareil sur son propre temps de port |

* **Horloges** : leur décalage est estimé à partir de 20 minutes communes ; *Recaler* le corrige.
  L'horloge du capteur ne suit pas les changements d'heure ; le logiciel en tient compte.
* **Retirer une plage** : glissez sur le graphique d'une journée. Le retrait est noté et réversible.
* Le fichier du capteur reste où il est. S'il est déplacé, les mesures déjà calculées sont gardées.
* La règle « téléphone posé » et la posture sont désactivées pour ces capteurs. La détection des pas,
  réglée pour un téléphone en poche, reste plausible à la hanche mais pas au poignet.
* Les fichiers `.cwa` que les versions 1.5 et 2.0 lisaient dans le dossier sont repris : appariés si le
  participant a aussi un téléphone, sinon mis de côté sans être effacés.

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
   dépose l'Excel, `explorateur.html` et les bilans dans un dossier partagé entre vous seuls.
4. La fiche des participants (`participants.csv`) : une seule personne la modifie ; l'autre
   en reçoit une copie (dossier partagé restreint), indiquée dans *Réglages*.

Chaque compte qui a accès au dépôt voit toutes les archives (données de santé) : listez les
investigateurs ayant accès dans le protocole et le registre du DPO, et retirez le partage en
fin d'étude.

### Ligne de commande

```bash
python -m acceleroap base --nextcloud "https://…/remote.php/dav/files/IDENTIFIANT/depot" --utilisateur IDENTIFIANT -b "D:/Etude/acceleroap_etude.sqlite"
python -m acceleroap base "chemin/vers/archives" -b "D:/Etude/acceleroap_etude.sqlite" [-c parametres.toml] [--tout]
python -m acceleroap analyser exports -s resultats        # analyse ponctuelle, tableaux CSV
python -m acceleroap config parametres.toml               # tous les paramètres, commentés
```

Le mot de passe d'application est demandé, ou lu dans la variable d'environnement `ACCELEROAP_MDP`.

### Étapes de l'analyse

1. Lecture et fusion des exports (et des fichiers des capteurs appariés). Les fichiers interrompus
   par un arrêt brutal sont récupérés.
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
cd analyse && python -m pytest tests -q
cd android && ./gradlew testDebugUnitTest
```

---

## 3. Limites à garder en tête

* **Le téléphone doit être porté.** Posé, il ne mesure rien : ces minutes sont exclues, pas comptées
  comme sédentaires.
* **Les seuils publiés viennent de capteurs de recherche** à la hanche ou au poignet, pas d'un téléphone
  en poche. La détection des pas et la règle « téléphone posé » ont été réglées sur des données
  simulées. Une validation est nécessaire avant l'étude : `docs/protocole_validation.md`, page
  *Analyse comparative*.
* **Fabricants et batterie.** La plupart des marques ferment les applis en arrière-plan (un Honor non
  réglé a perdu 58 % d'une journée). D'où les réglages guidés, le test et l'alarme de contrôle.
* **Counts ActiGraph** : dépendent du paquet facultatif `agcounts` ; cette partie n'a pas été testée.
* **Sécurité.** Les archives partent en HTTPS et ne contiennent que le code du participant. Le mot de
  passe du lien de dépôt est dans le code QR et en clair dans les réglages de l'appli : utilisez-en un
  propre à l'étude, et faites valider le circuit par votre DPO. Avant une étude, signez l'appli avec
  votre propre clé : [`docs/publication.md`](docs/publication.md).

## 4. Suite prévue

* Appli iPhone : enregistrement par `CMSensorRecorder`, même format d'export et mêmes calculs.
* Ajustement des paramètres propres au téléphone après la validation.
