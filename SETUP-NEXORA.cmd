@echo off
setlocal
title Nexora - Install source requirements
cd /d "%~dp0"
echo This installs missing Nexora build requirements, OCR and controller support.
echo Windows may ask for administrator permission. You can choose to build afterward.
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Setup-Nexora.ps1" -Install -WithOptionalRuntime
set "nexoraSetupExit=%errorlevel%"
echo.
if not "%nexoraSetupExit%"=="0" goto setup_failed

echo Setup finished successfully.
echo.
echo   1 - Start the build
echo   2 - Exit
echo.
choice /c 12 /n /m "Choose 1 or 2: "
if errorlevel 3 goto choice_failed
if errorlevel 2 exit /b 0
if errorlevel 1 goto start_build
exit /b 0

:start_build
echo.
echo Starting the Nexora build...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Build-Nexora-Setup.ps1"
set "nexoraBuildExit=%errorlevel%"
echo.
if not "%nexoraBuildExit%"=="0" echo Build did not finish. Read the error above.
pause
exit /b %nexoraBuildExit%

:setup_failed
echo Setup did not finish. Read the error above, then retry.
pause
exit /b %nexoraSetupExit%

:choice_failed
echo The selection could not be read. Run this file again when ready.
pause
exit /b 1
