# Publier l'appli avec votre propre clé

Android n'accepte une mise à jour que si elle est signée par la même clé que l'appli installée. Le dépôt
est public et contient une clé de **test** : n'importe qui peut donc signer une fausse mise à jour. Sans
risque pour des essais, à éviter avec des participants. À faire **avant** la première installation : changer
de clé ensuite oblige à désinstaller l'appli, donc à perdre les journées non envoyées.

## Sous Windows (5 minutes)

Téléchargez `android/cle/Creer-ma-cle.cmd` et double-cliquez dessus. Le programme :
1. vous demande un mot de passe (12 caractères au moins) et crée la clé dans
   *Documents / AcceleroAP_cle / acceleroap-cle-privee.p12* ;
2. vous laisse en faire une copie de sauvegarde ;
3. ouvre la page GitHub où coller les deux secrets, `ACCELEROAP_KEYSTORE_BASE64` et `ACCELEROAP_KEYSTORE_MDP`.

Il n'envoie rien lui-même. Relancé, il garde la clé existante.

Ensuite, sur GitHub : onglet *Actions*, *Appli Android*, *Run workflow*. L'APK publiée est désormais signée
par votre clé.

## Sur Mac ou Linux (avec Java)

```
keytool -genkeypair -keystore acceleroap-cle-privee.p12 -storetype PKCS12 -alias acceleroap -keyalg RSA -keysize 4096 -validity 10950
base64 < acceleroap-cle-privee.p12
```
Puis sur GitHub : *Settings*, *Secrets and variables*, *Actions*, *New repository secret*, avec les deux mêmes noms.

## À retenir

* Gardez le fichier et son mot de passe en lieu sûr, avec une copie. Perdus, ils ne se remplacent pas.
* Ne déposez jamais le fichier dans le dépôt GitHub et ne l'envoyez à personne.
* Tant que les secrets n'existent pas, la compilation utilise la clé de test et l'indique dans son journal.
