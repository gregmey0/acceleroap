# Publier l'appli avec votre propre clé

Android n'accepte une mise à jour que si elle est signée par la même clé que l'appli installée. Le dépôt
est public et contient une clé de **test** : n'importe qui peut donc signer une fausse mise à jour. Sans
risque pour des essais, à éviter avec des participants. À faire **avant** la première installation : changer
de clé ensuite oblige à désinstaller l'appli, donc à perdre les journées non envoyées.

1. Sur un ordinateur avec Java (il est fourni avec Android Studio), créez la clé et choisissez un mot de passe :
   ```
   keytool -genkeypair -keystore acceleroap-prive.jks -alias acceleroap -keyalg RSA -keysize 4096 -validity 10000
   ```
2. Gardez `acceleroap-prive.jks` et son mot de passe en lieu sûr, avec une copie. Perdue, elle ne se remplace
   pas. Ne la déposez jamais dans le dépôt GitHub.
3. Convertissez-la en texte. Windows (PowerShell) :
   ```
   [Convert]::ToBase64String([IO.File]::ReadAllBytes("acceleroap-prive.jks")) | Set-Clipboard
   ```
4. Sur GitHub : *Settings*, *Secrets and variables*, *Actions*, *New repository secret* :
   * `ACCELEROAP_KEYSTORE_BASE64` : collez le texte ;
   * `ACCELEROAP_KEYSTORE_MDP` : le mot de passe.
5. Onglet *Actions*, *Appli Android*, *Run workflow*. L'APK publiée est désormais signée par votre clé.

Tant que ces secrets n'existent pas, la compilation utilise la clé de test et l'indique dans son journal.
