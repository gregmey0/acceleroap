# ActiPoche Lab 1.1 • Atelier APA-S

[Compilation testée et téléchargements](https://github.com/gregmey0/acceleroap/actions/runs/49088731295) · [Code de la version](https://github.com/gregmey0/acceleroap/tree/26fc0b406a0fce7d9dead6c831cf90678546a054)

## Prise en main

1. Installer l’APK de test ActiPoche Lab sur Android ou actualiser ActiPoche Lab 1.0. AccéléroAP conserve son propre identifiant. Ne pas désinstaller une application contenant des journées non envoyées.
2. Sur Windows, lancer ActiPoche Lab et choisir **Essai avec des données simulées**. Dans la fenêtre principale, ouvrir **Atelier APA-S** puis **Essayer tous les outils sur 16 participants simulés**.
3. Lire LIRE.txt et ouvrir bilans/index.html, distribution/figure.pdf et trajectoires/figure.pdf. Les minutes annotées et les journées proviennent de deux simulations indépendantes. Les résultats servent à tester les calculs, pas à estimer une performance de terrain. Le dossier temporaire de démonstration est recréé à chaque nouvel essai. Copier les exemples à conserver.
4. Pour une étude, sélectionner le répertoire des ZIP ou le dossier Nextcloud via WebDAV, puis une destination locale réservée à cette étude. Lancer l’analyse et revenir à la fenêtre principale. Les bilans sont générés automatiquement. Les calculs supplémentaires se lancent dans **Atelier APA-S** et produisent un sous-dossier daté par exécution. Ne pas mélanger les fichiers d’études différentes.

## Entraîner un classificateur

- Créer la grille puis renseigner uniquement la colonne observation à partir d’une observation indépendante synchronisée. Conserver les codes et les dates-heures locales (AAAA-MM-JJ HH:MM). Une ligne représente une minute ayant des données exploitables. Garder les minutes mixtes ou ambiguës vides. Définir les classes avant annotation. Pour évaluer le non-port, inclure des périodes observées téléphone posé et des périodes immobiles téléphone porté. Ne jamais utiliser la classification d’AccéléroAP comme vérité de terrain.
- Charger la grille en CSV UTF-8. Les codes et les horodatages doivent correspondre à l’étude active. Le minimum informatique est de trois personnes annotées et deux classes observées chacune chez au moins deux personnes. Il ne garantit pas la représentativité de l’échantillon.
- Le modèle discriminant linéaire régularisé utilise ENMO, MAD, pas et inclinaison. Les variables sont centrées et réduites sur l’entraînement. Les classes ont le même poids a priori. La covariance intra-classe commune reçoit une pénalisation diagonale de 0,1. Chaque personne annotée est prédite par un modèle qui exclut toutes ses minutes. Les autres personnes sont prédites avec l’ensemble de l’apprentissage.
- predictions.csv indique la provenance des estimations. confusion.csv et performances.csv agrègent les minutes de référence uniquement. accord_individuel.csv donne le taux par personne. modele.json décrit les coefficients finaux. Le logiciel réentraîne à partir de la grille, sans déploiement sur téléphone. Il assigne toujours une classe aux minutes exploitables, même pour un comportement inédit. Il ne modifie aucun résultat initial. Prévoir une validation externe sur d’autres personnes et modèles de téléphone.

## Comparer deux groupes

Préparer une fiche avec une seule ligne par personne et les colonnes participant, groupe, date_inclusion. S1 commence à la date d’inclusion. Saisir exactement le libellé du groupe témoin, les deux semaines qui délimitent la période et le minimum de jours valides requis par semaine. Sélectionner la variable et charger la fiche. Une moyenne est calculée par participant et semaine retenue. Les sujets partiellement observés contribuent aux semaines disponibles. Le contrôle exige au moins deux personnes par groupe observées aux deux extrémités. Ce contrôle ne remplace pas un calcul de puissance.

Le modèle linéaire mixte comprend groupe, temps en semaines centré sur le début et interaction groupe × temps. Il suppose un intercept aléatoire individuel et des erreurs indépendantes conditionnellement à cet intercept. Estimation REML profilée. Les données manquantes ne sont pas imputées. Examiner les motifs d’absence, les résidus, le caractère linéaire de la tendance et la pertinence d’un modèle gaussien pour chaque variable. Prudence avec les petits groupes et les proportions proches des bornes.

- effets.csv donne notamment la différence de pentes hebdomadaires et la différence des évolutions estimées entre les bornes, autre groupe moins référence. Les IC à 95 % et tests de Wald sont asymptotiques. Pour une variable en pourcentage, l’écart est en points de pourcentage.
- inclusions.csv, semaines.csv, effectifs.csv et residus.csv documentent les données utilisées. methode.txt décrit la configuration et les variances. Définir l’indicateur principal avant l’analyse.
- La figure de groupe montre les moyennes observées et les IC de Student entre individus, distincts des IC du modèle. La figure individuelle représente un point par personne, ordonné par sa moyenne. Les sorties comprennent PDF, SVG, PNG à 600 dpi, légende et données sources. Vérifier les consignes de la revue.

## Restitution

Ouvrir **Bilans individuels** puis un code. Le bouton d’impression permet une sortie PDF. Les jours exclus sont signalés. La faible activité mesurée n’établit pas à elle seule une posture assise. Relire le document et vérifier le destinataire avant tout partage. L’index, les archives et les tableaux complets restent réservés aux investigateurs.

Sur Android, les cinq entrées sont Accueil, Jours, Envoi, Signal et Réglages. Contrôler le mode étude et tester le capteur écran éteint sur chaque modèle de téléphone. Les fonctions de recherche s’exécutent sur Windows.
