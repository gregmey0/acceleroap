# Format des fichiers exportés (version 1)

Ce format est commun à l'appli Android et à la future appli iPhone. L'outil
d'analyse ne dépend que de lui.

## Archive

Envoi automatique vers le dépôt Nextcloud : une archive par jour,
`AcceleroAP_<participant>_<date>_<AAAAMMJJ-HHMMSS de l'envoi>.zip`.
Partage manuel : `AcceleroAP_<participant>_<premier-jour>_<dernier-jour>.zip`.
Le contenu est le même dans les deux cas :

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
| `participant` | `P07` | identifiant saisi dans l'appli |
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

Une même minute peut apparaître deux fois (pas confirmés après sa clôture) : il faut alors
additionner les pas. L'outil recalcule tout à partir du signal brut et n'utilise ce
fichier que pour vérifier la cohérence (`pas_calcules_par_appli`).

## pas_compteur.csv

`t_ms,cumul` : valeur du compteur de pas du système (cumul depuis le démarrage du
téléphone) à chaque événement. L'outil en déduit les pas par minute.

## session_<debut_ms>.json

Début, fin (vide si l'appli a été arrêtée brutalement), capteur utilisé, utilisation
d'un verrou de réveil, décalage d'horloge, liste des fichiers bruts.
