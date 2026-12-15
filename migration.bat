@echo off
setlocal
set "destination=D:\"
set "source=%~dp0."

if not exist "%destination%." (
    echo Le lecteur D: est inaccessible.
    exit /b 1
)

if /i "%~dp0"=="%destination%" (
    echo Le script doit etre lance depuis un autre dossier que D:\.
    exit /b 1
)

set "files=code.py intelligence.py telemetry.py settings.py settings.toml utils.py servo.py available_musics.py"
for %%F in (%files%) do (
    if not exist "%~dp0%%F" (
        echo Fichier source manquant : %%F
        exit /b 1
    )
)

robocopy "%source%" "%destination%." %files% /IS /IT /R:2 /W:1
if errorlevel 8 exit /b 1

@REM if exist "%source%\lib\" (
@REM     robocopy "%source%\lib" "%destination%lib" /E /IS /IT /XJ /R:2 /W:1
@REM     if errorlevel 8 exit /b 1
@REM )

if not exist "%destination%lib\wumons\" mkdir "%destination%lib\wumons"
robocopy "%source%\lib\wumons" "%destination%lib\wumons" __init__.py /IS /IT /R:2 /W:1
if errorlevel 8 exit /b 1

exit /b 0
