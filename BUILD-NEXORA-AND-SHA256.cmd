@echo off
setlocal
title Build Nexora v1.0 Installer and create SHA-256
cd /d "%~dp0"

echo This will build the Nexora v1.0 Installer and create its SHA-256 checksum file.
echo The build may take several minutes.
echo.
pause

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Build-Nexora-Setup.ps1"
set "nexoraBuildExit=%errorlevel%"
echo.
if not "%nexoraBuildExit%"=="0" goto build_failed

echo Build and SHA-256 completed.
echo Installer and checksum are in:
echo %~dp0installer
echo.
if exist "%~dp0installer\Nexora v1.0 Installer.exe.sha256" type "%~dp0installer\Nexora v1.0 Installer.exe.sha256"
echo.
start "" "%~dp0installer"
pause
exit /b 0

:build_failed
echo Build did not finish. Read the error above and the log in the build folder.
pause
exit /b %nexoraBuildExit%
