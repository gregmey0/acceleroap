# Dictionnaire des variables journalières

Généré à partir des paramètres par défaut (les seuils cités changent si vous modifiez le fichier de paramètres ; la feuille « dictionnaire » de synthese.xlsx est toujours à jour).

| Variable | Unité | Définition | Référence |
|---|---|---|---|
| `participant` |  | Identifiant saisi dans l'appli |  |
| `date` | AAAA-MM-JJ | Jour (heure locale du fuseau enregistré par l'appli) |  |
| `appareil` |  | Origine des données : « téléphone » (appli AccéléroAP) ou modèle et n° du capteur apparié (Axivity, ActiGraph). Pour un capteur, les seuils ENMO suivent l'emplacement déclaré (`[axivity]`), sans règle « téléphone posé » ni posture |  |
| `duree_enregistree_min` | min | Minutes avec données dans la période analysée |  |
| `duree_sans_donnees_min` | min | Minutes sans données exploitables (moins de la moitié des mesures attendues) pendant les enregistrements lancés par le participant, y compris quand le téléphone a fermé l'appli avant sa reprise ; le temps entre un arrêt volontaire et un nouveau démarrage n'est pas compté |  |
| `duree_port_min` | min | Minutes portées (données présentes, hors non-port, dans la période) |  |
| `duree_non_port_min` | min | Minutes classées non portées : fenêtres de 60 min où, sur au moins 2 axes, étendue < 50 mg et écart-type < 13 mg (règle de GGIR) | van Hees et al. 2013, PLoS One, doi:10.1371/journal.pone.0061691 |
| `duree_telephone_pose_min` | min | Dont minutes « téléphone posé » : écart-type proche du bruit du capteur pendant ≥ 10 min (règle propre au téléphone, à valider) |  |
| `pct_port` | % | Part du temps enregistré qui est porté |  |
| `debut / fin` | HH:MM | Première et dernière minute enregistrées dans la période |  |
| `jour_valide` | booléen | Durée de port ≥ 4.0 h |  |
| `enmo_moyen_mg` | mg | Accélération moyenne : norme euclidienne moins 1 g, valeurs négatives ramenées à 0 (temps porté) | van Hees et al. 2013, PLoS One, doi:10.1371/journal.pone.0061691 |
| `mad_moyen_mg` | mg | Déviation absolue moyenne de la norme, époques de 6 s, moyenne par minute (temps porté) | Vähä-Ypyä et al. 2015, PLoS One, doi:10.1371/journal.pone.0134813 |
| `temps_sedentaire_min` | min | ENMO < 47.4 mg (jeu « hanche_hildebrand », époques de 60 s) | Hildebrand et al. 2017, Scand J Med Sci Sports, doi:10.1111/sms.12795 |
| `temps_leger_min` | min | 47.4 ≤ ENMO < 69.1 mg | Hildebrand et al. 2014, Med Sci Sports Exerc, doi:10.1249/MSS.0000000000000289 |
| `temps_modere_min` | min | 69.1 ≤ ENMO < 258.7 mg | Hildebrand et al. 2014, Med Sci Sports Exerc, doi:10.1249/MSS.0000000000000289 |
| `temps_vigoureux_min` | min | ENMO ≥ 258.7 mg | Hildebrand et al. 2014, Med Sci Sports Exerc, doi:10.1249/MSS.0000000000000289 |
| `temps_mvpa_min` | min | Modéré + vigoureux (ENMO) | Hildebrand et al. 2014, Med Sci Sports Exerc, doi:10.1249/MSS.0000000000000289 |
| `pct_sedentaire` | % | Temps sédentaire / temps porté |  |
| `pct_leger` | % | Part du temps porté en activité légère |  |
| `pct_mvpa` | % | Part du temps porté en activité modérée à vigoureuse (MVPA) |  |
| `mvpa_en_bouts_min` | min | MVPA par périodes d'au moins 10 min d'affilée (≥ 80 % d'époques MVPA dans la période) ; les périodes plus courtes ne sont pas comptées |  |
| `nb_bouts_mvpa` | n | Nombre de ces bouts |  |
| `mad_temps_modere_min / vigoureux / mvpa` | min | Classes MAD : modéré ≥ 91.0 mg (3 MET), vigoureux ≥ 414.0 mg (6 MET) | Vähä-Ypyä et al. 2015, PLoS One, doi:10.1371/journal.pone.0134813 |
| `nb_periodes_sedentaires` | n | Nombre de périodes sédentaires continues (minutes sédentaires consécutives, temps porté) |  |
| `duree_moy_periode_sed_min` | min | Durée moyenne de ces périodes |  |
| `plus_longue_periode_sed_min` | min | Plus longue période sédentaire continue |  |
| `temps_sed_periodes_30min_plus` | min | Temps sédentaire accumulé dans des périodes ≥ 30 min |  |
| `nb_periodes_sed_30min_plus` | n | Nombre de périodes sédentaires ≥ 30 min |  |
| `nb_interruptions_sedentarite` | n | Passages d'une minute sédentaire à une minute active (porté) |  |
| `interruptions_par_heure_sed` | n/h | Interruptions par heure de temps sédentaire |  |
| `pas_total` | pas | Pas détectés par l'algorithme commun appli/outil (séquences ≥ 4 pas) |  |
| `pas_compteur_telephone` | pas | Pas du podomètre intégré du téléphone (Android), pour comparaison |  |
| `pas_calcules_par_appli` | pas | Pas calculés en temps réel par l'appli (contrôle de cohérence avec pas_total) |  |
| `pas_par_heure_port` | pas/h | Pas par heure de port |  |
| `cadence_pic_1min` | pas/min | Minute la plus active | Tudor-Locke et al. 2019, IJBNPA, doi:10.1186/s12966-019-0769-6 |
| `cadence_pic_30min` | pas/min | Cadence des 30 min les plus actives : moyenne des pas/min des 30 minutes où le participant a fait le plus de pas, consécutives ou non | Tudor-Locke et al. 2019, IJBNPA, doi:10.1186/s12966-019-0769-6 |
| `cadence_a_b_min` | min | Minutes portées par bande de cadence | Tudor-Locke et al. 2019, IJBNPA, doi:10.1186/s12966-019-0769-6 |
| `cadence_temps_modere_min / vigoureux / mvpa` | min | Cadence ≥ 100 (≈ 3 MET) et ≥ 130 pas/min (≈ 6 MET) | Tudor-Locke et al. 2019, IJBNPA, doi:10.1186/s12966-019-0769-6 |
| `intensity_gradient` |  | Pente de log(temps) en fonction de log(intensité), classes de 25 mg, époques de 5 s (plus négative = profil moins intense) | Rowlands et al. 2018, Med Sci Sports Exerc, doi:10.1249/MSS.0000000000001561 |
| `intensity_gradient_ordonnee / r2` |  | Ordonnée à l'origine et R² de cette droite | Rowlands et al. 2018, Med Sci Sports Exerc, doi:10.1249/MSS.0000000000001561 |
| `MX_mg` | mg | Seuil atteint pendant X min : le participant a cumulé X minutes (consécutives ou non) au-dessus de cette accélération ; ce n'est pas une moyenne (M30 ≥ 69 mg = au moins 30 min de MVPA) | Rowlands et al. 2019, Sports Med Open, doi:10.1186/s40798-019-0225-9 |
| `temps_assis_min / temps_debout_marche_min` | min | Seulement si téléphone en poche avant : grand axe incliné de plus de 45.0° (cuisse horizontale) = assis |  |
| `temps_sed_assis_min` | min | Assis avec une intensité sédentaire (poche avant) : part assise du temps sédentaire |  |
| `temps_non_porte_total_min` | min | Minutes enregistrées dans la période mais exclues (non porté ou téléphone posé) |  |
| `temps_debout_immobile_min` | min | Debout sans bouger : posture debout et intensité sédentaire (ENMO < 47.4 mg). Compté dans temps_sedentaire_min, alors que ce n'est pas un comportement sédentaire au sens strict (assis ou allongé) |  |
| `nb_passages_assis_debout` | n | Transitions assis → debout (résolution 1 min) |  |
| `counts_vm3_moyen_cpm` | counts/min | Counts ActiGraph (paquet agcounts), norme des 3 axes | Sasaki et al. 2011, J Sci Med Sport, doi:10.1016/j.jsams.2011.04.003 |
| `sasaki_modere_min / vigoureux` | min | VM3 ≥ 2690 / ≥ 6167 counts/min | Sasaki et al. 2011, J Sci Med Sport, doi:10.1016/j.jsams.2011.04.003 |
| `troiano_sedentaire / modere / vigoureux_min` | min | Composante verticale (projection sur la gravité) < 100 ; ≥ 2020 ; ≥ 5999 counts/min | Troiano et al. 2008, Med Sci Sports Exerc, doi:10.1249/mss.0b013e31815a51b3 |
| `optimisation_batterie_retiree` | booléen | Appli dispensée de l'optimisation de batterie au début de l'enregistrement (appli 1.2 et suivantes) |  |
| `reglages_marque_coches` | n/N | Réglages propres à la marque cochés dans l'onglet Fiabilité |  |
| `dernier_test_reussi / dernier_test_couverture_pct` | booléen, % | Résultat du dernier test de fiabilité fait sur ce téléphone (≥ 10 min, ≥ 95 % du temps couvert, aucune interruption > 2 min) |  |
| `relances_capteur` | n | Relances automatiques du capteur (plus aucune mesure depuis 1 min) pendant la journée |  |
| `reprises_apres_fermeture` | n | Enregistrements repris après une fermeture de l'appli par le téléphone |  |
| `frequence_brute_hz` | Hz | Fréquence médiane du capteur du téléphone avant rééchantillonnage à 30 Hz |  |
| `nb_interruptions_signal` | n | Trous de plus de 1 s dans le signal |  |
