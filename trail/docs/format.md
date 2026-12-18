# Format d'une sortie TrailPoche

Une sortie = un dossier `Android/data/fr.lapec.trailpoche/files/sorties/<AAAAMMJJ-HHMMSS>/`,
partagé en ZIP (`TrailPoche_<id>.zip`, mêmes fichiers à plat).

## Fichiers de mesures (`.csv.gz`)

Texte compressé gzip, vidé toutes les 5 s (un arrêt brutal ne fait perdre que les dernières
secondes ; l'analyse lit un fichier tronqué jusqu'à la coupure). Après une fermeture par le
système, l'enregistrement reprend dans de nouveaux fichiers (nouveau `t0`).

```
# trailpoche <type> v1 t0_ms=<heure UTC du premier point, ms> <infos>
<en-tête>
<t_ms relatif à t0>,<valeurs>
```

| Fichier | En-tête | Unités |
|---|---|---|
| `acc_<t0>.csv.gz` (un par heure) | `t_ms,x,y,z` | mg, axes du téléphone, entiers |
| `baro_<t0>.csv.gz` | `t_ms,p_hpa` | hPa, 4 décimales |
| `gps_<t0>.csv.gz` | `t_ms,lat,lon,alt,precision_h,vitesse,cap,precision_v` | degrés, m, m, m/s (Doppler), degrés, m ; champ vide si inconnu |

Horodatage : horloge des capteurs (`elapsedRealtimeNanos`) convertie en heure UTC au démarrage,
commune aux trois fichiers. Altitude GPS : au-dessus du niveau de la mer si le téléphone sait la
convertir (Android 14 et plus), sinon au-dessus de l'ellipsoïde (voir `session.json`).

## `session.json`

```json
{
  "format": "trailpoche-1", "id": "20261218-074000",
  "debut_ms": 1766040000000, "fin_ms": 1766047473620,
  "emplacement": "poche_arriere",            // sac_poitrine, poche_avant, ceinture, autre
  "appareil": {"fabricant": "...", "modele": "...", "android": 34},
  "capteurs": {"acc": {"nom": "...", "hz_demande": 100, "hz_max": 500, "relances": 0},
               "baro": {"nom": "...", "resolution_hpa": 0.0016, "hz_demande": 25}},
  "gps": {"intervalle_s": 1, "altitude": "msl"},   // ou "ellipsoide" ; intervalle 0 = GPS coupé
  "reperes": [{"t_ms": 1766045000000, "nom": "Repère 1"}],
  "resume": {"distance_m": 16200, "dplus_m": 860, "dmoins_m": 856, "duree_s": 7473},
  "fichiers": ["acc_….csv.gz", "baro_….csv.gz", "gps_….csv.gz"]
}
```

`resume` vient du calcul en direct (indicatif) ; les valeurs de référence sont celles du moteur
d'analyse.
