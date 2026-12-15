@echo off
setlocal
if not "%~1"=="" if /i not "%~1"=="-Simulation" exit /b 2
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0migration.ps1" %~1
exit /b %errorlevel%
