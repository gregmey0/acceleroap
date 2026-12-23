"""Serveur local, réglages d'étude, code QR et bilans individuels."""
import json
import time
import urllib.error
import urllib.request

import pytest

from acceleroap import codeqr, etude
from acceleroap.config import load_config
from acceleroap.serveur import make_server
from acceleroap.simulation import simulate


@pytest.fixture
def app(tmp_path, monkeypatch):
    import threading
    monkeypatch.setenv("APPDATA", str(tmp_path / "profil"))
    srv, token, st = make_server()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"

    def call(route, body=None, jeton=token, host=None):
        h = {"X-Jeton": jeton} if jeton else {}
        if host:
            h["Host"] = host
        req = urllib.request.Request(f"{base}/api/{route}", headers=h, data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"null")
    yield call, st, base
    srv.shutdown()
    srv.server_close()


def wait(st, s=120):
    end = time.time() + s
    while st.job.running and time.time() < end:
        time.sleep(0.05)
    assert not st.job.running and not st.job.error, st.job.view()


def test_acces_protege(app):
    call, _, base = app
    assert call("etat")[0] == 200
    assert call("etat", jeton=None)[0] == 403 and call("etat", jeton="faux")[0] == 403
    assert call("etat", host="site-pirate.example")[0] == 403          # rebinding DNS
    html = urllib.request.urlopen(base + "/").read().decode()
    assert "const DATA = null" in html                                  # la page seule ne contient aucune donnée


def test_parcours_etude(app, tmp_path):
    call, st, _ = app
    data = tmp_path / "archives"
    simulate(data, n_participants=1, n_days=1, seed=2, par_jour=True)
    assert call("donnees")[0] == 422                                    # aucune étude ouverte
    code, s = call("etude/nouvelle", {"titre": "Étude d'essai", "dossier": str(tmp_path / "etude")})
    assert code == 200 and s["etude"]["titre"] == "Étude d'essai"
    assert call("etude/nouvelle", {"titre": "Autre", "dossier": str(tmp_path / "etude")})[0] == 422   # n'écrase rien
    assert call("actualiser", {})[0] == 422                             # origine des données à choisir
    code, _ = call("etude/reglages", {"etude": {"source": "dossier", "dossier": str(data)}, "parametres": {"port_min_h": 5, "periode_mode": "horaires", "periode_debut": "08:30"}})
    assert code == 200
    text = (tmp_path / "etude" / "parametres.toml").read_text(encoding="utf-8")
    cfg = load_config(tmp_path / "etude" / "parametres.toml")
    assert cfg["jour_valide"]["port_min_h"] == 5 and cfg["periode"]["debut"] == "08:30" and "# durée de port minimale" in text
    assert call("etude/reglages", {"parametres": {"periode_mode": "n'importe quoi"}})[0] == 422
    assert load_config(tmp_path / "etude" / "parametres.toml")["periode"]["mode"] == "horaires"
    assert call("actualiser", {})[0] == 200
    wait(st)
    d = call("donnees")[1]
    assert [x["participant"] for x in d["jours"]] == ["P01"] and d["titre"] == "Étude d'essai"
    # fiche : erreurs signalées, puis enregistrée
    row = {"participant": "P01", "groupe": "A", "taille_cm": "17"}
    assert call("participants/enregistrer", {"lignes": [row], "libres": []})[1]["erreurs"]
    assert call("participants/enregistrer", {"lignes": [{**row, "taille_cm": "170", "service": "Accueil"}], "libres": ["service"]})[1] == {"ok": True}
    assert set(call("donnees")[1]["groupements"]) == {"groupe", "service"}
    codes = call("participants/codes", {"nombre": 5})[1]["codes"]
    assert len(set(codes)) == 5 and all(codeqr.CODE_RE.match(c) for c in codes)
    # au lancement suivant, l'étude est proposée, sans être ouverte d'office
    from acceleroap.serveur import Study
    st2 = Study()
    assert st2.db is None and st2.state()["etudes"][0]["chemin"] == str((tmp_path / "etude" / etude.DB_NAME).resolve())


def test_mot_de_passe_jamais_ecrit(app, tmp_path):
    call, st, _ = app
    call("etude/nouvelle", {"titre": "N", "dossier": str(tmp_path / "n")})
    call("etude/reglages", {"etude": {"source": "nextcloud", "webdav": "https://127.0.0.1:9/dav", "utilisateur": "moi"}})
    assert call("actualiser", {})[1]["erreur"] == "MOT_DE_PASSE"
    call("actualiser", {"mdp": "tres-secret-42"})
    end = time.time() + 20
    while st.job.running and time.time() < end:
        time.sleep(0.05)
    assert "injoignable" in st.job.error
    for f in tmp_path.rglob("*"):
        assert not f.is_file() or b"tres-secret-42" not in f.read_bytes(), f


def test_code_qr():
    cfg = {"c": "ABC123", "u": "https://cloud.exemple.fr/index.php/s/AbCd1234", "p": "été & 100 %", "e": 1, "h": 11, "r": "08:15", "j": 1, "l": "poche_avant", "k": "2468", "w": None}
    assert codeqr.check(cfg) == []
    t = codeqr.encode(cfg)
    assert codeqr.decode(t) == {k: v for k, v in cfg.items() if v is not None}
    assert "<svg" in codeqr.svg(t)
    assert codeqr.check({"c": "AB1"}) and codeqr.check({"u": "http://x.fr/s/abc"}) and codeqr.check({"k": "12"})
    # exemple partagé avec le test de l'appli (StudyCodeTest.kt)
    assert codeqr.encode({"c": "ABC123", "u": "https://cloud.exemple.fr/s/AbCd1234", "p": "été", "e": 1, "h": 11, "r": "08:15", "j": 1, "l": "poche_avant", "k": "2468"}) == \
        "ACCELEROAP1:eyJjIjoiQUJDMTIzIiwiZSI6MSwiaCI6MTEsImoiOjEsImsiOiIyNDY4IiwibCI6InBvY2hlX2F2YW50IiwicCI6IsOpdMOpIiwiciI6IjA4OjE1IiwidSI6Imh0dHBzOi8vY2xvdWQuZXhlbXBsZS5mci9zL0FiQ2QxMjM0In0"


def test_bilan_individuel_sans_donnees_des_autres(tmp_path):
    from acceleroap.analyse import run_analysis
    simulate(tmp_path / "d", n_participants=2, n_days=1, seed=5)
    run_analysis(tmp_path / "d", tmp_path / "r", load_config(), log=lambda *_: None)
    one = (tmp_path / "r" / "rapports" / "bilan_P01.html").read_text(encoding="utf-8")
    data = json.loads(one.split("const DATA = ", 1)[1].split(";</script>", 1)[0])
    minutes = data.pop("minutes")
    assert minutes and all(k.startswith("P01|") for k in minutes)
    assert "P01" in json.dumps(data) and "P02" not in json.dumps(data)
