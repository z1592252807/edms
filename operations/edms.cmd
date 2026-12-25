@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0edms.ps1" %*
set "EDMS_EXIT_CODE=%ERRORLEVEL%"
if not "%EDMS_EXIT_CODE%"=="0" pause
exit /b %EDMS_EXIT_CODE%
