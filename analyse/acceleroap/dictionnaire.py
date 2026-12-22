"""Dictionnaire des variables produites (feuille « dictionnaire » de l'Excel)."""
from __future__ import annotations

import pandas as pd

REFS = {
    "vanhees2013": "van Hees et al. 2013, PLoS One, doi:10.1371/journal.pone.0061691",
    "vanhees2014": "van Hees et al. 2014, J Appl Physiol, doi:10.1152/japplphysiol.00421.2014",
    "hildebrand2014": "Hildebrand et al. 2014, Med Sci Sports Exerc, doi:10.1249/MSS.0000000000000289",
    "hildebrand2017": "Hildebrand et al. 2017, Scand J Med Sci Sports, doi:10.1111/sms.12795",
    "vahaypya2015": "Vähä-Ypyä et al. 2015, PLoS One, doi:10.1371/journal.pone.0134813",
    "tudorlocke2019": "Tudor-Locke et al. 2019, IJBNPA, doi:10.1186/s12966-019-0769-6",
    "rowlands2018": "Rowlands et al. 2018, Med Sci Sports Exerc, doi:10.1249/MSS.0000000000001561",
    "rowlands2019": "Rowlands et al. 2019, Sports Med Open, doi:10.1186/s40798-019-0225-9",
    "troiano2008": "Troiano et al. 2008, Med Sci Sports Exerc, doi:10.1249/mss.0b013e31815a51b3",
    "sasaki2011": "Sasaki et al. 2011, J Sci Med Sport, doi:10.1016/j.jsams.2011.04.003",
}


def dictionary_frame(cfg: dict) -> pd.DataFrame:
    jeu = cfg["intensite"]["jeu_enmo"]
    s = cfg["seuils_enmo"][jeu]
    sl = cfg["bouts"]["sed_long_min"]
    ep = cfg["epoques"]["classification_s"]
    rows = [
        ("participant", "", "Identifiant saisi dans l'appli", ""),
        ("date", "AAAA-MM-JJ", "Jour (heure locale du fuseau enregistré par l'appli)", ""),
        ("appareil", "", "Origine des données : « téléphone » (appli AccéléroAP) ou modèle et n° du capteur apparié (Axivity, ActiGraph). "
         f"Pour un capteur porté à la {cfg['axivity']['emplacement']}, les seuils ENMO sont ceux du jeu "
         f"« {cfg['axivity']['seuils_poignet'] if cfg['axivity']['emplacement'] == 'poignet' else cfg['axivity']['seuils_hanche']} », "
         "sans règle « téléphone posé » ni posture", ""),
        ("duree_enregistree_min", "min", "Minutes avec données dans la période analysée", ""),
        ("duree_sans_donnees_min", "min", "Minutes sans données exploitables (moins de la moitié des mesures attendues) pendant les enregistrements lancés par le participant, y compris quand le téléphone a fermé l'appli avant sa reprise ; le temps entre un arrêt volontaire et un nouveau démarrage n'est pas compté", ""),
        ("duree_port_min", "min", "Minutes portées (données présentes, hors non-port, dans la période)", ""),
        ("duree_non_port_min", "min", "Minutes classées non portées : fenêtres de 60 min où, sur au moins 2 axes, étendue < 50 mg et écart-type < 13 mg (règle de GGIR)", "vanhees2013"),
        ("duree_telephone_pose_min", "min", "Dont minutes « téléphone posé » : écart-type proche du bruit du capteur pendant ≥ 10 min (règle propre au téléphone, à valider)", ""),
        ("pct_port", "%", "Part du temps enregistré qui est porté", ""),
        ("debut / fin", "HH:MM", "Première et dernière minute enregistrées dans la période", ""),
        ("jour_valide", "booléen", f"Durée de port ≥ {cfg['jour_valide']['port_min_h']} h", ""),
        ("enmo_moyen_mg", "mg", "Accélération moyenne : norme euclidienne moins 1 g, valeurs négatives ramenées à 0 (temps porté)", "vanhees2013"),
        ("mad_moyen_mg", "mg", "Déviation absolue moyenne de la norme, époques de 6 s, moyenne par minute (temps porté)", "vahaypya2015"),
        ("temps_sedentaire_min", "min", f"ENMO < {s['leger']} mg (jeu « {jeu} », époques de {ep} s)", "hildebrand2017"),
        ("temps_leger_min", "min", f"{s['leger']} ≤ ENMO < {s['modere']} mg", "hildebrand2014"),
        ("temps_modere_min", "min", f"{s['modere']} ≤ ENMO < {s['vigoureux']} mg", "hildebrand2014"),
        ("temps_vigoureux_min", "min", f"ENMO ≥ {s['vigoureux']} mg", "hildebrand2014"),
        ("temps_mvpa_min", "min", "Modéré + vigoureux (ENMO)", "hildebrand2014"),
        ("pct_sedentaire", "%", "Temps sédentaire / temps porté", ""),
        ("pct_leger", "%", "Part du temps porté en activité légère", ""),
        ("pct_mvpa", "%", "Part du temps porté en activité modérée à vigoureuse (MVPA)", ""),
        ("mvpa_en_bouts_min", "min", f"MVPA par périodes d'au moins {cfg['bouts']['mvpa_min']} min d'affilée (≥ {int(cfg['bouts']['mvpa_tolerance']*100)} % d'époques MVPA dans la période) ; les périodes plus courtes ne sont pas comptées", ""),
        ("nb_bouts_mvpa", "n", "Nombre de ces bouts", ""),
        ("mad_temps_modere_min / vigoureux / mvpa", "min", f"Classes MAD : modéré ≥ {cfg['seuils_mad']['modere']} mg (3 MET), vigoureux ≥ {cfg['seuils_mad']['vigoureux']} mg (6 MET)", "vahaypya2015"),
        ("nb_periodes_sedentaires", "n", "Nombre de périodes sédentaires continues (minutes sédentaires consécutives, temps porté)", ""),
        ("duree_moy_periode_sed_min", "min", "Durée moyenne de ces périodes", ""),
        ("plus_longue_periode_sed_min", "min", "Plus longue période sédentaire continue", ""),
        (f"temps_sed_periodes_{sl}min_plus", "min", f"Temps sédentaire accumulé dans des périodes ≥ {sl} min", ""),
        (f"nb_periodes_sed_{sl}min_plus", "n", f"Nombre de périodes sédentaires ≥ {sl} min", ""),
        ("nb_interruptions_sedentarite", "n", "Passages d'une minute sédentaire à une minute active (porté)", ""),
        ("interruptions_par_heure_sed", "n/h", "Interruptions par heure de temps sédentaire", ""),
        ("pas_total", "pas", "Pas détectés par l'algorithme commun appli/outil (séquences ≥ 4 pas)", ""),
        ("pas_compteur_telephone", "pas", "Pas du podomètre intégré du téléphone (Android), pour comparaison", ""),
        ("pas_calcules_par_appli", "pas", "Pas calculés en temps réel par l'appli (contrôle de cohérence avec pas_total)", ""),
        ("pas_par_heure_port", "pas/h", "Pas par heure de port", ""),
        ("cadence_pic_1min", "pas/min", "Minute la plus active", "tudorlocke2019"),
        ("cadence_pic_30min", "pas/min", "Cadence des 30 min les plus actives : moyenne des pas/min des 30 minutes où le participant a fait le plus de pas, consécutives ou non", "tudorlocke2019"),
        ("cadence_a_b_min", "min", "Minutes portées par bande de cadence", "tudorlocke2019"),
        ("cadence_temps_modere_min / vigoureux / mvpa", "min", f"Cadence ≥ {cfg['cadence']['modere']} (≈ 3 MET) et ≥ {cfg['cadence']['vigoureux']} pas/min (≈ 6 MET)", "tudorlocke2019"),
        ("intensity_gradient", "", "Pente de log(temps) en fonction de log(intensité), classes de 25 mg, époques de 5 s (plus négative = profil moins intense)", "rowlands2018"),
        ("intensity_gradient_ordonnee / r2", "", "Ordonnée à l'origine et R² de cette droite", "rowlands2018"),
        ("MX_mg", "mg", "Seuil atteint pendant X min : le participant a cumulé X minutes (consécutives ou non) au-dessus de cette accélération ; ce n'est pas une moyenne (M30 ≥ 69 mg = au moins 30 min de MVPA)", "rowlands2019"),
        ("temps_assis_min / temps_debout_marche_min", "min", f"Seulement si téléphone en poche avant : grand axe incliné de plus de {cfg['posture']['inclinaison_assis_deg']}° (cuisse horizontale) = assis", ""),
        ("temps_sed_assis_min", "min", "Assis avec une intensité sédentaire (poche avant) : part assise du temps sédentaire", ""),
        ("temps_non_porte_total_min", "min", "Minutes enregistrées dans la période mais exclues (non porté ou téléphone posé)", ""),
        ("temps_debout_immobile_min", "min", f"Debout sans bouger : posture debout et intensité sédentaire (ENMO < {s['leger']} mg). Compté dans temps_sedentaire_min, alors que ce n'est pas un comportement sédentaire au sens strict (assis ou allongé)", ""),
        ("nb_passages_assis_debout", "n", "Transitions assis → debout (résolution 1 min)", ""),
        ("counts_vm3_moyen_cpm", "counts/min", "Counts ActiGraph (paquet agcounts), norme des 3 axes", "sasaki2011"),
        ("sasaki_modere_min / vigoureux", "min", "VM3 ≥ 2690 / ≥ 6167 counts/min", "sasaki2011"),
        ("troiano_sedentaire / modere / vigoureux_min", "min", "Composante verticale (projection sur la gravité) < 100 ; ≥ 2020 ; ≥ 5999 counts/min", "troiano2008"),
        ("optimisation_batterie_retiree", "booléen", "Appli dispensée de l'optimisation de batterie au début de l'enregistrement (appli 1.2 et suivantes)", ""),
        ("reglages_marque_coches", "n/N", "Réglages propres à la marque cochés dans l'onglet Fiabilité", ""),
        ("dernier_test_reussi / dernier_test_couverture_pct", "booléen, %", "Résultat du dernier test de fiabilité fait sur ce téléphone (≥ 10 min, ≥ 95 % du temps couvert, aucune interruption > 2 min)", ""),
        ("relances_capteur", "n", "Relances automatiques du capteur (plus aucune mesure depuis 1 min) pendant la journée", ""),
        ("reprises_apres_fermeture", "n", "Enregistrements repris après une fermeture de l'appli par le téléphone", ""),
        ("frequence_brute_hz", "Hz", "Fréquence médiane du capteur du téléphone avant rééchantillonnage à 30 Hz", ""),
        ("nb_interruptions_signal", "n", "Trous de plus de 1 s dans le signal", ""),
    ]
    df = pd.DataFrame(rows, columns=["variable", "unite", "definition", "reference"])
    df["reference"] = df["reference"].map(lambda k: REFS.get(k, ""))
    return df
