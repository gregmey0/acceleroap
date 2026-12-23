# Format des fichiers exportés (version 1)

Ce format est commun à l'appli Android et à la future appli iPhone. L'outil
d'analyse ne dépend que de lui.

## Archive

Envoi automatique vers le dépôt Nextcloud : une archive par jour,
`AcceleroAP_<participant>_<date>_<AAAAMMJJ-HHMMSS de l'envoi>.zip`.
Partage manuel : `AcceleroAP_<participant>_<premier-jour>_<dernier-jour>.zip`.
Le contenu est le même dans les deux cas. Si le téléphone a servi à plusieurs personnes, l'archive
partagée contient un dossier par personne, chacun avec son `meta.json` :

```
AcceleroAP_<participant>_<...>.zip
└── AcceleroAP_<participant>/
    ├── meta.json
    └── AAAA-MM-JJ/                  un dossier par jour (heure locale)
        ├── raw_<t0_ms>.csv.gz       signal brut, un fichier par heure
        ├── epochs_60s.csv           calculs faits par le téléphone
        ├── pas_compteur.csv         podomètre intégré (Android)
        └── session_<debut_ms>.json  un fichier par enregistrement
```

Tous les temps sont en millisecondes depuis le 1er janvier 1970 (UTC). Le fuseau
horaire du téléphone est dans `meta.json` ; l'outil s'en sert pour découper les
jours et les heures.

## meta.json

| Clé | Exemple | Rôle |
|---|---|---|
| `format_version` | 1 | version de ce format |
| `plateforme` | `android` (`ios` plus tard) | |
| `fabricant`, `modele`, `version_os` | `samsung`, `SM-S911B`, `15` | |
| `participant` | `ABC123` | code de la personne mesurée ces jours-là (noté au début de la mesure) |
| `emplacement_telephone` | `poche_avant` | déclaré par le participant ; active l'estimation de la posture |
| `fuseau` | `Europe/Paris` | |
| `unites` | `mg` | toujours mg |
| `convention_axes` | `android` | posé à plat écran vers le haut : z ≈ +1000 mg |
| `capteur` | nom, fabricant, `reveil`, résolution, plage | |

## raw_<t0_ms>.csv.gz (signal brut)

```
# acceleroap raw v1 t0_ms=1765436400123 unites=mg
t_ms,x,y,z
0,12,-998,45
20,13,-997,44
```

* `t_ms` : temps relatif à `t0_ms` (donné dans le nom du fichier et dans la 1re ligne) ;
* `x`, `y`, `z` : accélération en mg (entiers), axes du téléphone, convention Android
  (l'appli iPhone convertira g → mg et inversera le signe pour respecter cette convention) ;
* fréquence demandée : 50 Hz (l'intervalle réel varie selon le téléphone ; l'outil
  rééchantillonne à 30 Hz) ;
* le flux gzip est vidé toutes les 5 s : un fichier interrompu par un arrêt brutal reste
  lisible jusqu'au dernier vidage.

Volume : environ 8 Mo par journée de 8 h.

## epochs_60s.csv (calculs du téléphone)

| Colonne | Unité | Définition |
|---|---|---|
| `debut_ms` | ms | début de la minute |
| `n` | | échantillons à 30 Hz dans la minute (1800 si complète) |
| `enmo_mg` | mg | moyenne de max(norme − 1 g, 0) |
| `mad_mg` | mg | moyenne des MAD sur 6 s |
| `pas` | | pas détectés (même algorithme que l'outil) |
| `pas_compteur` | | pas du podomètre intégré |
| `inclinaison_deg` | ° | angle entre le grand axe du téléphone et la verticale |
| `ecart_type_max_mg` | mg | plus grand écart-type des trois axes ; repère un téléphone posé dans l'onglet *Explorer* (depuis la version 2.1 de l'appli) |

Une même minute peut apparaître deux fois (pas confirmés après sa clôture) : il faut alors
additionner les pas. L'outil recalcule tout à partir du signal brut et n'utilise ce
fichier que pour vérifier la cohérence (`pas_calcules_par_appli`).

## pas_compteur.csv

`t_ms,cumul` : valeur du compteur de pas du système (cumul depuis le démarrage du
téléphone) à chaque événement. L'outil en déduit les pas par minute.

## session_<debut_ms>.json

Début, fin (vide si l'appli a été arrêtée brutalement), capteur utilisé, utilisation
d'un verrou de réveil, décalage d'horloge, liste des fichiers bruts.

Depuis la version 1.2 de l'appli, le fichier de session est réécrit toutes les 5 minutes
(il reste exploitable si le téléphone ferme l'appli) et contient aussi :

| Champ | Contenu |
|---|---|
| `participant` | code de la personne mesurée (depuis la version 2.0) |
| `reprise_apres_fermeture` | `true` si l'enregistrement a été relancé après une fermeture par le système |
| `etat_telephone` | au début de l'enregistrement : `optimisation_batterie_retiree`, `economie_energie_active`, `restriction_arriere_plan`, `categorie_veille`, `notifications_autorisees`, `podometre_autorise`, `famille_marque`, `reglages_marque_coches` / `reglages_marque_total`, `dernier_test` |
| `fiabilite` | `couverture` (part du temps avec des mesures), `interruptions_sup_1min`, `interruption_max_s`, `temps_sans_mesure_s` |
| `relances_capteur` | relances automatiques du capteur (aucune mesure depuis 1 min) |
| `alarmes_controle` | alarmes de contrôle reçues (toutes les ~5 min) |
| `mise_a_jour_ms` | heure de la dernière écriture du fichier |

`meta.json` contient aussi `etat_telephone`, au moment de l'export.

## Fichiers des capteurs (.cwa, .gt3x)

Le logiciel lit aussi, une fois ajoutés à un participant dans *Analyse comparative*, les fichiers
`.gt3x` des capteurs ActiGraph (enregistrements de type 0 et 26) et les fichiers `.cwa` des capteurs
Axivity AX3 / AX6 (format Open Movement : en-tête « MD », blocs « AX » de 512 octets, codage
compressé 3 × 10 bits ou entiers 16 bits). Ils sont convertis en mg et en temps universel,
puis suivent la même chaîne que les archives (`analyse/acceleroap/axivity.py`, `actigraph.py`). Dans la
base, la colonne `source` distingue les deux mesures d'une même personne : `telephone`, ou `axivity`
pour un capteur, quelle que soit sa marque.

## Code QR de réglage

Créé par le logiciel, lu par l'appli. Description et exemple : `analyse/acceleroap/codeqr.py`.

