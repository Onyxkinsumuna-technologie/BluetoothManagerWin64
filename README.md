# Bluetooth Manager Win64

Diagnostic et gestion Bluetooth pour Windows 10 (1709+) / 11 64 bits. Python 3.11/3.12 64 bits, tkinter, bleak, pyserial.

## Commandes (cmd.exe, à la racine du projet)

    py -3.12 -m venv .venv
    .venv\Scripts\activate
    python -m pip install --upgrade pip
    pip install -r requirements-dev.txt
    python -m unittest discover -s tests -v
    python src\main.py
    build\build_exe.bat
    "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" installer\setup_win64.iss

Résultats : `dist\BluetoothManager\BluetoothManager.exe` puis `dist_installer\BluetoothManager_Setup_x64.exe`.
Logs : `%LOCALAPPDATA%\BluetoothManagerWin64\logs\btmanager.log`.

## Limites vis-à-vis des pilotes (Windows 10 x64)

1. L'application n'installe, ne remplace ni ne répare aucun pilote. Elle lit l'état du pilote et des services et affiche des diagnostics.
2. Elle s'appuie sur la pile Bluetooth de Microsoft (bthserv, BTHPORT, BTHUSB). Avec une pile tierce (BlueSoleil, Widcomm, Toshiba), le scan BLE et l'appairage peuvent ne pas fonctionner.
3. Le BLE exige un adaptateur Bluetooth 4.0+ avec un pilote prenant en charge le mode LE, et Windows 10 build 16299 minimum.
4. Windows 10 x64 refuse les pilotes noyau non signés : aucun logiciel utilisateur ne peut contourner cela. Un pilote manquant, corrompu (codes 28/31/39/52) ou propre à un clone de clé USB nécessite le pilote du fabricant.
5. Les pilotes 32 bits ne fonctionnent pas sous Windows 64 bits.
6. Le scan couvre le BLE. Les appareils Bluetooth classiques (casques, SPP) ne sont pas découverts ni appairés par l'application : appairez-les dans Paramètres Windows. Ils apparaissent ensuite dans « Appareils Windows » et, pour le SPP, dans « Ports série » (ports COM BTHENUM).
7. Démarrer/arrêter un service exige les droits administrateur (bouton « Relancer en administrateur »).
8. Un appareil BLE déjà connecté à un autre hôte (téléphone) peut ne pas annoncer : le scan ne le verra pas.
