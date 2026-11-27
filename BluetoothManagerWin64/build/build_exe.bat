@echo off
setlocal
REM Se place a la racine du projet, quel que soit le dossier d'appel
cd /d "%~dp0.."

echo [1/5] Verification de Python 64 bits...
py -3.12 -c "import struct,sys; sys.exit(0 if struct.calcsize('P')*8==64 else 1)" 2>nul
if errorlevel 1 (
  py -3.11 -c "import struct,sys; sys.exit(0 if struct.calcsize('P')*8==64 else 1)" 2>nul
  if errorlevel 1 (
    echo ERREUR : installez Python 3.11 ou 3.12 en version 64 bits ^(python.org^).
    exit /b 1
  )
  set PYV=3.11
) else (
  set PYV=3.12
)

echo [2/5] Environnement virtuel .venv ^(Python %PYV%^)...
if not exist .venv py -%PYV% -m venv .venv || exit /b 1
call .venv\Scripts\activate.bat || exit /b 1
python -m pip install --upgrade pip || exit /b 1
pip install -r requirements-dev.txt || exit /b 1

echo [3/5] Tests unitaires...
python -m unittest discover -s tests -v || exit /b 1

echo [4/5] Compilation PyInstaller ^(onedir, sans console^)...
if exist dist rmdir /s /q dist
if exist build\work rmdir /s /q build\work
pyinstaller --noconfirm --clean --windowed --onedir ^
  --name BluetoothManager ^
  --paths src ^
  --workpath build\work ^
  --specpath build ^
  --collect-all bleak ^
  --collect-all winrt ^
  --hidden-import serial.tools.list_ports_windows ^
  src\main.py || exit /b 1

echo [5/5] Termine : dist\BluetoothManager\BluetoothManager.exe
echo Pour l'installateur : "%%ProgramFiles(x86)%%\Inno Setup 6\ISCC.exe" installer\setup_win64.iss
endlocal
