# Références des paramètres utilisés

| Paramètre | Valeurs par défaut | Référence |
|---|---|---|
| ENMO (norme − 1 g, négatifs ramenés à 0) | — | van Hees et al. 2013, PLoS One. https://doi.org/10.1371/journal.pone.0061691 |
| Autocalibration sur la gravité | fenêtres de 10 s, écart-type < 13 mg | van Hees et al. 2014, J Appl Physiol. https://doi.org/10.1152/japplphysiol.00421.2014 |
| Non-port (règle écart-type / étendue) | fenêtres de 60 min par pas de 15 min ; étendue < 50 mg et écart-type < 13 mg sur ≥ 2 axes | valeurs par défaut de GGIR ; méthode décrite par van Hees (supplément de l'article de 2013) |
| Seuils ENMO hanche, adultes | sédentaire < 47,4 mg ; modéré ≥ 69,1 mg ; vigoureux ≥ 258,7 mg (ActiGraph) | Hildebrand et al. 2014, Med Sci Sports Exerc. https://doi.org/10.1249/MSS.0000000000000289 et Hildebrand et al. 2017, Scand J Med Sci Sports. https://doi.org/10.1111/sms.12795 |
| Seuils ENMO poignet, adultes | 44,8 / 100,6 / 428,8 mg | idem |
| MAD (époques de 6 s, capteur de hanche) | modéré ≥ 91 mg (3 MET) ; vigoureux ≥ 414 mg (6 MET) | Vähä-Ypyä et al. 2015, PLoS One. https://doi.org/10.1371/journal.pone.0134813 |
| Cadence | modéré ≥ 100 pas/min ; vigoureux ≥ 130 pas/min | Tudor-Locke et al. 2019 (CADENCE-Adults), IJBNPA. https://doi.org/10.1186/s12966-019-0769-6 |
| Intensity gradient | classes de 25 mg, régression log-log, époques de 5 s | Rowlands et al. 2018, Med Sci Sports Exerc. https://doi.org/10.1249/MSS.0000000000001561 |
| Métriques MX (M120…M2) | | Rowlands et al. 2019, Sports Med Open. https://doi.org/10.1186/s40798-019-0225-9 |
| Counts, axe vertical | sédentaire < 100 ; modéré ≥ 2020 ; vigoureux ≥ 5999 counts/min | Troiano et al. 2008, Med Sci Sports Exerc. https://doi.org/10.1249/mss.0b013e31815a51b3 |
| Counts, vecteur 3 axes (VM3) | modéré 2690–6166 ; vigoureux ≥ 6167 ; très vigoureux ≥ 9643 counts/min | Sasaki et al. 2011, J Sci Med Sport. https://doi.org/10.1016/j.jsams.2011.04.003 |
| Accord avec mesures répétées | limites = biais ± 1,96 × écart-type total (entre et dans les participants) | Bland & Altman 2007, J Biopharm Stat. https://doi.org/10.1080/10543400701329422 |
| Accord absolu, ICC(A,1) et son IC | deux facteurs, une mesure par appareil et par participant | McGraw & Wong 1996, Psychol Methods. https://doi.org/10.1037/1082-989X.1.1.30 |
| IC des limites d'agrément | méthode MOVER, valeur vraie changeante | Zou 2013, Stat Methods Med Res. https://doi.org/10.1177/0962280211402548 |

Remarques :

* Les valeurs de Hildebrand sont reprises de la documentation de GGIR (vignette
  « Published cut-points ») ; l'article lui-même n'a pas pu être consulté en texte intégral.
  Les valeurs MAD (texte intégral), cadence et VM3 (résumés) ont été vérifiées dans les
  articles. Les seuils de Troiano sont les valeurs habituellement citées ; l'article n'a pas
  été consulté en texte intégral.
* Le seuil de 100 counts/min pour le temps sédentaire est la convention usuelle utilisée
  avec les seuils de Troiano.
* Aucun de ces seuils n'a été établi pour un téléphone en poche : voir
  `protocole_validation.md`.
