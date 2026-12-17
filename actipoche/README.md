# ActiPoche Lab · logiciel indépendant

[**Téléchargements Android et Windows**](https://github.com/gregmey0/acceleroap/releases/tag/actipoche-lab) · [AccéléroAP (l'autre logiciel du dépôt)](../README.md)

ActiPoche Lab est né d'une copie d'AccéléroAP (branche `codex/acceleroap-v2`). Depuis le
17 décembre 2026, il vit dans ce dossier `actipoche/` comme un logiciel à part entière :

| | ActiPoche Lab (ici) | AccéléroAP (racine du dépôt) |
|---|---|---|
| Dossiers | `actipoche/android`, `actipoche/analyse`, `actipoche/docs` | `android`, `analyse`, `docs` |
| Appli Android | `fr.lapec.actipochelab` | `fr.lapec.acceleroap` |
| Paquet Python | `actipoche` (`python -m actipoche`) | `acceleroap` (`python -m acceleroap`) |
| Logiciel Windows | ActiPoche-Lab.exe | AcceleroAP-Analyse.exe |
| Réglages et résultats par défaut | `%APPDATA%/ActiPocheLab`, `Documents/ActiPocheLab/etude/actipoche_lab.sqlite` | `%APPDATA%/AcceleroAP`, `Documents/AcceleroAP/etude/acceleroap_etude.sqlite` |
| Compilation GitHub | `.github/workflows/actipoche.yml`, version « actipoche-lab » | `android.yml`, `analyse-windows.yml`, versions « apk-test » et « analyse-windows » |

Les deux logiciels ne partagent aucun fichier de code : modifier l'un ne change pas l'autre,
et chacun n'est recompilé que lorsque son propre dossier change. Le **format des archives**
(`AcceleroAP_<code>_….zip`, `meta.json`, `raw_….csv.gz`) est resté le même pour que chaque
outil d'analyse puisse lire les journées de l'autre appli. Conséquence : si les deux applis
envoient dans le **même dossier de dépôt Nextcloud**, chaque outil d'analyse verra les
journées des deux. Pour garder deux études séparées, utilisez deux dossiers de dépôt (ou
des codes participants distincts).

| Essai | Fichier | Première action |
|---|---|---|
| Android | ActiPoche-Lab.apk | Installer à côté d'AccéléroAP. Choisir un code de test inédit, par exemple TST901. |
| Windows | ActiPoche-Lab.exe | Cliquer sur **Essai avec des données simulées**, puis **Qualité et validation** dans l'explorateur. |
| Résultats existants | [Module autonome](analyse/actipoche/static/recherche.html) | Télécharger le fichier brut et l'ouvrir dans un navigateur. Cliquer sur **Ouvrir mon analyse** et choisir l'ancien explorateur.html ou synthese_jours.csv. |

## Récupérer des journées déjà sur le cloud

L'application Windows peut lire les ZIP de l'ancien téléphone. Gardez le dossier de résultats séparé proposé sous Documents/ActiPocheLab. Pour afficher les archives, sélectionnez Nextcloud, indiquez votre adresse WebDAV complète jusqu'au dossier contenant les ZIP et votre identifiant, puis cliquez sur **Voir les ZIP du cloud**. Saisissez le mot de passe d'application de votre compte. La liste ne parcourt pas les sous-dossiers.

Pour traiter les données, **Lancer l'analyse** copie les archives dans archives_recues et met à jour la base locale. Le module HTML lit un instantané des résultats. Il faut relancer l'analyse pour actualiser ces résultats.

## Tester le téléphone sans mélanger les études

Utilisez un dossier de dépôt de test distinct ou laissez l'envoi automatique désactivé et partagez le ZIP localement. Un test de fiabilité contrôle le capteur. Pour produire une vraie journée, utilisez ensuite **Démarrer l'enregistrement**, marchez quelques minutes et arrêtez. L'onglet **Export** permet de récupérer le ZIP. Dans le logiciel, choisissez comme source le dossier local contenant ce ZIP et une destination distincte. Un essai court apparaît dans les contrôles mais reste sous le minimum de 4 h de l'analyse de sensibilité.

Les seuils de posture et de non-port restent expérimentaux. Capteurs de référence : ActiPoche Lab lit les fichiers Axivity `.cwa` et ActiGraph `.gt3x` (module de comparaison téléphone / ceinture).

## Commandes (Python 3.10 ou plus récent)

```bash
cd actipoche/analyse
pip install -r requirements.txt
python -m actipoche interface                 # fenêtre
python -m actipoche simuler donnees_test      # données simulées
python -m actipoche analyser donnees_test -s resultats_test
python -m pytest tests -q && node tests/recherche.cjs
```

Appli Android : ouvrir `actipoche/android` dans Android Studio (ou laisser GitHub la compiler).

Documentation : `docs/essai-v2.md` (module qualité et validation), `docs/atelier-1.1.md`
(atelier de recherche), `docs/format_export.md`, `docs/dictionnaire_variables.md`,
`docs/references.md`, `docs/protocole_validation.md` (copies propres à ActiPoche Lab).
