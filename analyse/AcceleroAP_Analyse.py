"""Point d'entrée de l'exécutable Windows AcceleroAP-Analyse.exe (PyInstaller)."""
import sys

from acceleroap.interface import main

if __name__ == "__main__":
    sys.exit(main())
