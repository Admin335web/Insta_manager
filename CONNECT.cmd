@echo off
setlocal
pushd "%~dp0" || exit /b 1
where.exe py >nul 2>nul
if errorlevel 1 goto python
py -3 -E -s -B -X utf8 app_access.py
goto done
:python
python -E -s -B -X utf8 app_access.py
:done
if errorlevel 1 pause
popd
endlocal
