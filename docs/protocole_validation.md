# Protocole de validation proposé (avant l'étude)

Les seuils utilisés par défaut ont été établis avec des accéléromètres de recherche
portés à la hanche ou au poignet, pas avec un téléphone en poche. Les paramètres
propres au téléphone (détection des pas, règle « téléphone posé ») ont été réglés sur
des données simulées. Une courte validation est donc nécessaire.

## 1. Session au laboratoire (≈ 45 min par participant, 10–15 participants)

Matériel : un téléphone Android avec l'appli (poche avant), si possible un iPhone
(même poche, côté opposé), un capteur de référence à la hanche (ActiGraph, Axivity
ou GENEActiv), une vidéo ou un comptage manuel des pas.

| Bloc | Durée | Ce qu'on vérifie |
|---|---|---|
| Assis au bureau, téléphone en poche | 10 min | temps sédentaire, posture « assis » |
| Téléphone posé sur la table, participant assis | 10 min | règle « téléphone posé » |
| Debout (tâches au poste) | 5 min | posture « debout », pas = 0 |
| Marche lente / normale / rapide (couloir) | 3 × 3 min | pas (vs comptage), cadence, ENMO |
| Escaliers | 2 min | pas |
| Alternance assis ↔ debout (10 transitions) | 3 min | passages assis → debout |

Analyse : pour chaque variable, biais moyen et limites d'agrément de Bland-Altman avec
leurs IC à 95 %, pour le téléphone contre la référence et pour Android contre iPhone. Avec un
capteur Axivity ou ActiGraph, la page *Analyse comparative* du logiciel fait ce calcul : choisissez
le participant et ajoutez son fichier. Fixez avant l'étude l'écart que vous jugez acceptable, et le
temps comparé (par défaut : les minutes portées sur les deux appareils à la fois).

La comparaison démarre dès 2 minutes communes, mais une journée de 2 minutes compte autant qu'une
journée de 7 heures dans la moyenne d'un participant. Pour des durées inégales, préférez les parts (%)
et les valeurs par heure, ou relevez le minimum de minutes communes et indiquez-le dans le protocole.

## 2. Journée de travail réelle (2–3 jours, mêmes participants)

Téléphone en poche + capteur de référence à la hanche + journal de bord simple
(heures où le téléphone a été posé, réunions, pauses). Vérifie la règle de non-port, la
part du temps réellement portée et l'accord sur le temps sédentaire, la MVPA et les pas.

## 3. Ajustements possibles (fichier de paramètres de l'outil)

* `[pas] seuil_g` si les pas sont sur- ou sous-comptés (marche lente surtout) ;
* `[non_port] pose_facteur`, `pose_max_mg`, `pose_duree_min` selon le journal de bord ;
* `[intensite] jeu_enmo` ou de nouveaux seuils propres au téléphone, calibrés sur la
  session au laboratoire.

Si les paramètres de pas changent, les modifier aussi dans `Processing.kt` (objet
`Params`) pour que l'affichage de l'appli reste identique à l'outil.
