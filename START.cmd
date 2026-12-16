@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
title Instagramolog
set "PYTHONUTF8=1"
where.exe py >nul 2>nul
if errorlevel 1 goto pythoncheck
py -3 -I -B -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>nul
if not errorlevel 1 goto pylauncher
:pythoncheck
where.exe python >nul 2>nul
if errorlevel 1 goto portable
python -I -B -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>nul
if errorlevel 1 goto portable
python -E -s -B -X utf8 studio.py %*
goto done
:pylauncher
py -3 -E -s -B -X utf8 studio.py %*
goto done
:portable
if not "%~1"=="" goto missing
echo Включена браузерная версия. Для фоновой проверки каналов YouTube нужен Python 3.10 или новее.
start "" "index.html"
goto exitcmd
:missing
echo Для этого режима требуется Python 3.10 или новее.
pause
exit /b 1
:done
if not errorlevel 1 goto exitcmd
echo Не удалось открыть фоновую версию. Можно запустить index.html отдельно.
pause
:exitcmd
popd
endlocal
