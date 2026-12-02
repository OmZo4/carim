@echo off
if not exist "%~dp0setup\install.ps1" (
  echo.
  echo  Il faut d abord decompresser le dossier :
  echo  clic droit sur le fichier CARim.zip puis "Extraire tout".
  echo.
  pause
  exit /b
)
start "" powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0setup\install.ps1"
