@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem Le jeu tourne souvent en administrateur : le bot doit l'être aussi, sinon Windows bloque ses clics.
net session >nul 2>&1
if errorlevel 1 (
    echo Demande des droits administrateur...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

set PY=python
where python >nul 2>&1 || set PY=py
%PY% --version >nul 2>&1
if errorlevel 1 (
    echo Python est introuvable. Installe-le depuis https://www.python.org/downloads/
    echo en cochant "Add python.exe to PATH", puis relance ce fichier.
    pause
    exit /b 1
)

rem Pillow sert à reconnaître les mondes au démarrage et aux captures d'écran des anomalies.
%PY% -c "import PIL" >nul 2>&1 || %PY% -m pip install --user pillow

echo.
echo BSPBot : mets BlockStarPlanet au premier plan, en plein écran, sur la liste des mondes.
echo F8 = pause / reprise    F9 maintenue = arrêt
echo.
%PY% bsp_bot.py
pause
