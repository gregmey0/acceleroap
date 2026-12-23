"""Ligne de commande AccéléroAP.

    python -m acceleroap base <dossier_depot> [-b etude.sqlite] [-c config.toml] [--tout]
    python -m acceleroap base --nextcloud <adresse_webdav> --utilisateur <id> [-b etude.sqlite]
    python -m acceleroap analyser <exports> [-s resultats] [-c config.toml]
    python -m acceleroap config mon_etude.toml
    python -m acceleroap simuler donnees_test [--participants 2] [--jours 3]
    python -m acceleroap interface        (logiciel, sans ligne de commande)
"""
from __future__ import annotations

import argparse
import sys


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="acceleroap",
                                 description="Analyse des exports de l'appli AccéléroAP")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("analyser", help="analyser un dossier d'exports (.zip, dossiers ou .cwa Axivity)")
    a.add_argument("exports", help="dossier contenant les exports, ou un fichier .zip ou .cwa")
    a.add_argument("-s", "--sortie", default="resultats_acceleroap", help="dossier de sortie")
    a.add_argument("-c", "--config", default=None, help="fichier de paramètres .toml")
    a.add_argument("--axivity", choices=["hanche", "poignet"], default=None,
                   help="emplacement des capteurs Axivity (.cwa) ; sinon [axivity] de la configuration")

    b = sub.add_parser("base", help="mettre à jour la base d'étude à partir du dossier de dépôt")
    b.add_argument("depot", nargs="?", default=None,
                   help="dossier contenant les archives (dossier Nextcloud synchronisé) ; "
                        "avec --nextcloud : dossier de la copie locale")
    b.add_argument("--nextcloud", default=None,
                   help="adresse WebDAV du dossier de dépôt : récupère directement les archives")
    b.add_argument("--utilisateur", default=None, help="identifiant Nextcloud")
    b.add_argument("-b", "--base", default="acceleroap_etude.sqlite",
                   help="fichier de la base (créé s'il n'existe pas)")
    b.add_argument("-c", "--config", default=None, help="fichier de paramètres .toml")
    b.add_argument("--tout", action="store_true", help="tout recalculer")
    b.add_argument("--axivity", choices=["hanche", "poignet"], default=None,
                   help="emplacement des capteurs Axivity (.cwa) ; sinon [axivity] de la configuration")

    c = sub.add_parser("config", help="écrire un fichier de paramètres modifiable")
    c.add_argument("fichier", nargs="?", default="parametres_acceleroap.toml")

    s = sub.add_parser("simuler", help="générer des exports simulés pour tester l'outil")
    s.add_argument("dossier", nargs="?", default="donnees_simulees")
    s.add_argument("--participants", type=int, default=2)
    s.add_argument("--jours", type=int, default=3)
    s.add_argument("--graine", type=int, default=1)

    sub.add_parser("interface", help="ouvrir le logiciel (sans ligne de commande)")

    args = ap.parse_args(argv)
    if args.cmd == "interface":
        from .interface import main as interface_main
        return interface_main([])
    if args.cmd == "config":
        from .config import write_default
        print(f"Paramètres écrits dans {write_default(args.fichier)}")
        return 0
    if args.cmd == "simuler":
        from .simulation import simulate
        out = simulate(args.dossier, args.participants, args.jours, args.graine)
        print(f"Exports simulés écrits dans {out}")
        return 0
    from .config import load_config
    cfg = load_config(args.config)
    if getattr(args, "axivity", None):
        cfg["axivity"]["emplacement"] = args.axivity
    if args.cmd == "base":
        from pathlib import Path
        from .base import update_database
        nc = cfg.get("nextcloud", {})
        url = args.nextcloud or nc.get("webdav", "")
        depot = args.depot or nc.get("copie_locale", "")
        if url:
            from .nextcloud import NextcloudError, get_password, sync_folder
            from .recueil import window
            user = args.utilisateur or nc.get("utilisateur", "") or input("Identifiant Nextcloud : ").strip()
            depot = depot or str(Path(args.base).resolve().parent / "archives_recues")
            try:
                sync_folder(url, user, get_password(user), depot, keep=window(cfg).archive)
            except NextcloudError as e:
                print(f"Récupération impossible : {e}")
                return 1
        if not depot:
            ap.error("indiquez le dossier des archives, ou --nextcloud (ou [nextcloud] dans la configuration)")
        update_database(depot, args.base, cfg, full=args.tout)
        return 0
    from .analyse import run_analysis
    run_analysis(args.exports, args.sortie, cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
