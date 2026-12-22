"""Point d'entrée du logiciel de bureau (AcceleroAP.exe, ou python -m acceleroap interface).

    --test-auto JOURNAL : crée et analyse l'étude de démonstration, sans fenêtre (code 0 si réussi)
    --test-gui JOURNAL  : ouvre la vraie fenêtre, attend que la page réponde, puis s'arrête
"""
from __future__ import annotations

import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path


class _Silent:
    """Remplace sys.stdout / sys.stderr, absents dans un .exe sans console."""

    def write(self, text):
        return len(text or "")

    def flush(self):
        pass


def _check_demo(log) -> bool:
    from .demo import build
    root = Path(tempfile.mkdtemp(prefix="acceleroap_test_"))
    db = build(root, log=log)
    ok = all(p.exists() for p in (db.with_suffix(".xlsx"), root / "explorateur.html", root / "rapports" / "index.html"))
    log("TEST RÉUSSI" if ok else "TEST ÉCHOUÉ : fichiers manquants")
    return ok


def _check_window(log) -> bool:
    """La fenêtre s'ouvre, la page se charge et se connecte au serveur."""
    from .serveur import run_app
    seen = {"ok": False}

    def ready(url, st):
        def watch():
            end = time.monotonic() + 80
            while time.monotonic() < end:
                if st.clients:
                    seen["ok"] = True
                    time.sleep(1.5)
                    break
                time.sleep(0.2)
            st.clients, st.last_client = 0, time.monotonic() - 60
            st.force_stop = True
        threading.Thread(target=watch, daemon=True).start()
    run_app(on_ready=ready)
    log("FENÊTRE OK" if seen["ok"] else "TEST ÉCHOUÉ : la page ne s'est pas connectée")
    return seen["ok"]


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if sys.stdout is None:
        sys.stdout = _Silent()  # type: ignore[assignment]
    if sys.stderr is None:
        sys.stderr = _Silent()  # type: ignore[assignment]
    if argv and argv[0] in ("--test-auto", "--test-gui"):
        path = Path(argv[1]) if len(argv) > 1 else Path(tempfile.gettempdir()) / "acceleroap_test.log"
        lines: list[str] = []

        def log(m=""):
            lines.append(str(m))
            path.write_text("\n".join(lines), encoding="utf-8")
        try:
            return 0 if (_check_demo if argv[0] == "--test-auto" else _check_window)(log) else 1
        except BaseException:  # noqa: BLE001
            log("TEST ÉCHOUÉ\n" + traceback.format_exc())
            return 1
    from .serveur import run_app
    return run_app()
