# AccéléroAP V2 · Essai hors ligne

Cette branche développe une version expérimentale. Le format des archives Android, les règles de classification, les seuils de production et le dépôt Nextcloud restent inchangés.

## Essai de trois minutes

1. Télécharger le [module HTML autonome](../analyse/actipoche/static/recherche.html) avec le bouton de téléchargement du fichier brut. Ouvrir le fichier enregistré dans Firefox, Edge ou Chrome. Aucun serveur requis.
2. En démonstration, conserver « Faible activité ENMO », un jour minimum et 0 % de couverture requise. Vérifier 24 personnes pour 99 journées à 4 h, puis 12 personnes pour 12 journées à 8 h. Deux lignes en doublon, une durée nulle et une valeur absente sont écartées avant filtrage du port.
3. Dans « Validation terrain », cliquer sur Démo pour voir les pas de 12 personnes sur deux jours. Passer à « Classes » et cliquer de nouveau sur Démo. La matrice doit présenter 19 accords sur 24 périodes.
4. Utiliser « Modèle CSV » dans chaque mode pour obtenir un exemple modifiable. Remplacer toutes les lignes simulées avant d’importer des mesures.

## Avec une étude

Dans la V2 de l’analyse, ouvrir le nouvel explorateur et choisir « Qualité et validation ». Le module charge toutes les journées avant les filtres de l’explorateur et ne modifie pas la base. Pour une ancienne analyse, importer synthese_jours.csv dans le fichier autonome. Exporter le journal des décisions et conserver la configuration d’origine avec les résultats. Les codes et les dates peuvent permettre une réidentification. Garder les exports dans l’espace de travail autorisé.

Fixer à l’avance la durée minimale de port, le nombre de jours et la période de travail. Ne pas appliquer une durée prévue unique à des horaires variables. À chaque seuil, les moyennes journalières sont agrégées par personne, puis entre personnes. Le groupe commun contient les personnes encore présentes à 8 h. Les jours absents du fichier restent inconnus. Les données de faible activité ne suffisent pas à établir une posture.

## Validation

Préparer les paires par code et période après synchronisation indépendante des appareils. Employer une seule variable par fichier avec des fenêtres identiques. Une absence de données ne vaut ni zéro ni non-port. Documenter les exclusions de paires en amont.

- Numérique. Chaque méthode est moyennée par personne. Le biais est téléphone moins référence. L’ICC(A,1), les erreurs et les limites d’accord portent sur ces moyennes. Ne pas les extrapoler à une mesure isolée. Vérifier les écarts sur le graphique et fixer la tolérance avant l’analyse.
- Catégories. Utiliser des fenêtres de durée constante et des libellés identiques. Les lignes représentent la référence, les colonnes la prédiction du téléphone. Les métriques sont regroupées par période. Une longue observation contribue davantage. Pour évaluer la posture, disposer d’une référence de posture indépendante. Le module ne transforme pas un signal brut en vérité terrain.

## Android et tests

Pendant un enregistrement ordinaire, l’accueil montre l’ancienneté du dernier échantillon et la couverture. Après 60 s sans échantillon récent ou sous 95 % de couverture disponible, il propose de contrôler la fiabilité. Ces repères d’interface ne changent aucune décision d’inclusion. Vérifier sur téléphone réel, écran éteint puis rallumé, y compris avec réception différée par lots. Ne pas désinstaller une application contenant des journées non exportées pour essayer un APK de test.

Depuis le dossier analyse, exécuter `node tests/recherche.cjs` puis `python -m pytest tests -q` après installation des dépendances de test. Le workflow .github/workflows/actipoche.yml prévoit des artefacts Android et Windows séparés des releases. Le module n’a pas été validé sur une cohorte réelle.
