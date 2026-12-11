"""Ligne de commande AccéléroAP.

    python -m acceleroap analyser <exports> [-s resultats] [-c config.toml]
    python -m acceleroap config mon_etude.toml
    python -m acceleroap simuler donnees_test [--participants 2] [--jours 3]
"""
from __future__ import annotations

import argparse
import sys


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="acceleroap",
                                 description="Analyse des exports de l'appli AccéléroAP")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("analyser", help="analyser un dossier d'exports (.zip ou dossiers)")
    a.add_argument("exports", help="dossier contenant les exports, ou un fichier .zip")
    a.add_argument("-s", "--sortie", default="resultats_acceleroap", help="dossier de sortie")
    a.add_argument("-c", "--config", default=None, help="fichier de paramètres .toml")

    c = sub.add_parser("config", help="écrire un fichier de paramètres modifiable")
    c.add_argument("fichier", nargs="?", default="parametres_acceleroap.toml")

    s = sub.add_parser("simuler", help="générer des exports simulés pour tester l'outil")
    s.add_argument("dossier", nargs="?", default="donnees_simulees")
    s.add_argument("--participants", type=int, default=2)
    s.add_argument("--jours", type=int, default=3)
    s.add_argument("--graine", type=int, default=1)

    args = ap.parse_args(argv)
    if args.cmd == "config":
        from .config import write_default
        print(f"Paramètres écrits dans {write_default(args.fichier)}")
        return 0
    if args.cmd == "simuler":
        from .simulation import simulate
        out = simulate(args.dossier, args.participants, args.jours, args.graine)
        print(f"Exports simulés écrits dans {out}")
        return 0
    from .analyse import run_analysis
    from .config import load_config
    cfg = load_config(args.config)
    run_analysis(args.exports, args.sortie, cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
