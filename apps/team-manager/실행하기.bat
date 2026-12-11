@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title 팀원 관리

set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY where py >nul 2>nul && set "PY=py -3"
if not defined PY goto nopython

%PY% -c "import sys" >nul 2>nul
if errorlevel 1 goto nopython

%PY% -c "import tkinter" >nul 2>nul
if errorlevel 1 goto notk

%PY% -c "import openpyxl" >nul 2>nul
if errorlevel 1 call :install_openpyxl

%PY% gui_app.py
if errorlevel 1 goto runfail
exit /b 0

:install_openpyxl
echo.
echo 엑셀 문서 기능에 필요한 openpyxl 을 설치합니다. 잠시만 기다려 주세요...
%PY% -m pip install --quiet --disable-pip-version-check openpyxl
if errorlevel 1 echo [안내] openpyxl 자동 설치에 실패했습니다. 화면 기능은 그대로 쓸 수 있습니다.
exit /b 0

:nopython
echo.
echo [안내] 파이썬(Python)을 찾지 못했습니다.
echo   https://www.python.org/downloads/windows/ 에서 설치한 뒤 다시 더블클릭해 주세요.
echo   설치할 때 "Add python.exe to PATH" 를 꼭 체크하세요.
echo.
pause
exit /b 1

:notk
echo.
echo [안내] 이 파이썬에는 tkinter(화면 기능)가 없습니다.
echo   python.org 에서 받은 파이썬을 설치하면 기본으로 들어 있습니다.
echo.
pause
exit /b 1

:runfail
echo.
echo 앱을 실행하지 못했습니다. 위의 메시지를 확인해 주세요.
echo   - 파이썬이 설치되어 있는지
echo   - 이 폴더(apps\team-manager)를 통째로 옮기지 않았는지
echo.
pause
exit /b 1
