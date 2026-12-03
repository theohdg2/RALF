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

robocopy "%source%" "%destination%." utils.py simulation.py settings.toml settings.py servo.py intelligence.py code_test_show_values.py code.py code.example.py available_musics.py /IS /IT /R:2 /W:1
if errorlevel 8 exit /b 1

@REM if exist "%source%\lib\" (
@REM     robocopy "%source%\lib" "%destination%lib" /E /IS /IT /XJ /R:2 /W:1
@REM     if errorlevel 8 exit /b 1
@REM )

exit /b 0
