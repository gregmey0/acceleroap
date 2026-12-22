<# :
@echo off
rem  Cree la cle de signature privee de l'appli AcceleroAP, sur cet ordinateur (aucun Java requis).
rem  Double-cliquez sur ce fichier et suivez les instructions.
setlocal
title Cle de signature AcceleroAP
set "CLE_SCRIPT=%~f0"
powershell -NoProfile -Sta -ExecutionPolicy Bypass -Command "& ([ScriptBlock]::Create([IO.File]::ReadAllText($env:CLE_SCRIPT, [Text.Encoding]::UTF8)))"
set "CODE=%ERRORLEVEL%"
if not defined CLE_TEST_MDP pause
exit /b %CODE%
#>
# --- Partie PowerShell. La clé et le mot de passe ne sont envoyés nulle part par ce programme. ---
$ErrorActionPreference = 'Stop'
$depot   = 'https://github.com/gregmey0/acceleroap'
$dossier = if ($env:CLE_DOSSIER) { $env:CLE_DOSSIER } else { Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'AcceleroAP_cle' }
$fichier = Join-Path $dossier 'acceleroap-cle-privee.p12'
$essai   = [bool]$env:CLE_TEST_MDP          # essai automatique : ni question, ni navigateur

function Titre($t) { Write-Host ''; Write-Host $t -ForegroundColor Cyan }
function EnClair($s) { (New-Object Net.NetworkCredential('', $s)).Password }

function Lire-MotDePasse([bool]$nouveau) {
    if ($essai) { return ConvertTo-SecureString $env:CLE_TEST_MDP -AsPlainText -Force }
    while ($true) {
        $a = Read-Host 'Mot de passe (rien ne s''affiche pendant la saisie)' -AsSecureString
        if (-not $nouveau) { return $a }
        if ((EnClair $a) -cnotmatch '^[A-Za-z0-9_.!-]{12,}$') {
            Write-Host '12 caractères au moins : lettres sans accent, chiffres et _ . ! -' -ForegroundColor Yellow; continue
        }
        $b = Read-Host 'Le même mot de passe, encore une fois' -AsSecureString
        if ((EnClair $a) -cne (EnClair $b)) { Write-Host 'Les deux saisies diffèrent. Recommencez.' -ForegroundColor Yellow; continue }
        return $a
    }
}

function Ouvrir-Cle($mdp) {
    # EphemeralKeySet : la clé est lue sans être enregistrée dans Windows
    New-Object Security.Cryptography.X509Certificates.X509Certificate2($fichier, $mdp, [Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet)
}

function Creer-Cle($mdp) {
    $S = 'Security.Cryptography'
    $p = New-Object "$S.CngKeyCreationParameters"
    $p.ExportPolicy = 'AllowExport, AllowPlaintextExport'
    $p.KeyCreationOptions = 'OverwriteExistingKey'
    $p.Parameters.Add((New-Object "$S.CngProperty"('Length', [BitConverter]::GetBytes(4096), 'None')))
    # Le nom de la clé devient son « alias » dans le fichier : c'est celui qu'attend la compilation.
    $cng = [Security.Cryptography.CngKey]::Create([Security.Cryptography.CngAlgorithm]::Rsa, 'acceleroap', $p)
    try {
        $rsa = New-Object "$S.RSACng" $cng
        $req = New-Object "$S.X509Certificates.CertificateRequest"('CN=AcceleroAP', $rsa, [Security.Cryptography.HashAlgorithmName]::SHA256, [Security.Cryptography.RSASignaturePadding]::Pkcs1)
        $cert = $req.CreateSelfSigned([DateTimeOffset]::UtcNow.AddDays(-1), [DateTimeOffset]::UtcNow.AddYears(30))
        New-Item -ItemType Directory -Force $dossier | Out-Null
        [IO.File]::WriteAllBytes($fichier, $cert.Export('Pfx', $mdp))
    } finally { $cng.Delete() }              # seul le fichier protégé par mot de passe reste
}

function Copier($texte) {
    # Hors de l'historique du presse-papiers (Windows + V) et de sa synchronisation
    Add-Type -AssemblyName System.Windows.Forms
    $o = New-Object Windows.Forms.DataObject
    $o.SetText($texte)
    foreach ($f in 'CanIncludeInClipboardHistory', 'CanUploadToCloudClipboard') {
        $o.SetData($f, (New-Object IO.MemoryStream(, [byte[]](0, 0, 0, 0))))
    }
    [Windows.Forms.Clipboard]::SetDataObject($o, $true)
}

try {
    Write-Host 'CLÉ DE SIGNATURE D''ACCÉLÉROAP' -ForegroundColor Green
    if (Test-Path $fichier) {
        Titre 'Une clé existe déjà : elle est conservée.'
        Write-Host $fichier
        Write-Host 'Saisissez son mot de passe pour la vérifier.'
        $mdp = Lire-MotDePasse $false
    } else {
        Titre '1. Choisissez un mot de passe'
        Write-Host 'Notez-le dans votre gestionnaire de mots de passe : il ne peut pas être retrouvé.'
        $mdp = Lire-MotDePasse $true
        Write-Host 'Création de la clé (quelques secondes)...'
        Creer-Cle $mdp
    }
    try { $c = Ouvrir-Cle $mdp } catch { throw 'Mot de passe incorrect, ou fichier abîmé.' }
    if (-not $c.HasPrivateKey) { throw 'Le fichier ne contient pas de clé privée.' }
    Write-Host "Clé vérifiée, valable jusqu'en $($c.NotAfter.Year)." -ForegroundColor Green
    Write-Host "Fichier : $fichier"
    Write-Host "Empreinte SHA-256 : $(([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($c.RawData))).Replace('-','').ToLower())"
    $base64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes($fichier))

    if ($essai) {
        try { Copier 'essai'; Write-Host "PRESSE-PAPIERS $(Get-Clipboard)" } catch { Write-Host "PRESSE-PAPIERS indisponible ici : $($_.Exception.Message)" }
        exit 0
    }

    Titre '2. Faites une copie du fichier'
    Write-Host 'Copiez-le sur une clé USB ou dans un endroit sûr. Perdu, il ne se remplace pas :'
    Write-Host 'il faudrait réinstaller l''appli sur tous les téléphones. Ne l''envoyez à personne.'
    Start-Process explorer.exe "/select,`"$fichier`""
    Read-Host 'Appuyez sur Entrée quand c''est fait' | Out-Null

    Titre '3. Premier secret sur GitHub'
    Write-Host 'La page GitHub va s''ouvrir (connectez-vous si besoin).'
    Copier 'ACCELEROAP_KEYSTORE_BASE64'
    Start-Process "$depot/settings/secrets/actions/new"
    Write-Host 'Case « Name » : collez (Ctrl + V) ACCELEROAP_KEYSTORE_BASE64'
    Read-Host 'Revenez ici et appuyez sur Entrée' | Out-Null
    Copier $base64
    Write-Host 'Case « Secret » : collez (Ctrl + V), puis « Add secret ».'
    Read-Host 'Revenez ici et appuyez sur Entrée' | Out-Null

    Titre '4. Second secret'
    Copier 'ACCELEROAP_KEYSTORE_MDP'          # remplace aussi la clé dans le presse-papiers
    Start-Process "$depot/settings/secrets/actions/new"
    Write-Host 'Case « Name » : collez (Ctrl + V) ACCELEROAP_KEYSTORE_MDP'
    Write-Host 'Case « Secret » : tapez votre mot de passe, puis « Add secret ».'
    Read-Host 'Revenez ici et appuyez sur Entrée' | Out-Null

    Titre 'C''est terminé.'
    Write-Host 'La prochaine compilation de l''appli sera signée par votre clé.'
    Write-Host "Pour la lancer : $depot/actions/workflows/android.yml puis « Run workflow »."
} catch {
    Write-Host ''
    Write-Host "Arrêt : $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
