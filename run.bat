@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Trend Radar

echo(
echo   ==========================================
echo      TREND RADAR - App Desktop
echo   ==========================================
echo(

rem --- kiem tra Python ---
where python >nul 2>nul
if errorlevel 1 (
    echo   [!] Khong tim thay Python. Cai Python 3.10+ tu https://python.org [nho tick Add to PATH].
    echo(
    pause
    exit /b 1
)

rem --- kiem tra Node/npm ---
where npm >nul 2>nul
if errorlevel 1 (
    echo   [!] Chua co Node.js/npm. Cai Node 18+ tu https://nodejs.org roi chay lai.
    echo(
    pause
    exit /b 1
)

rem --- lan dau: cai thu vien Python (backend) neu thieu ---
python -c "import flask, waitress, websocket, requests, yt_dlp, PIL, faster_whisper" 2>nul
if errorlevel 1 (
    echo   [i] Lan dau: cai thu vien Python...
    python -m pip install -r requirements.txt
)

rem --- lan dau: cai thu vien Node (desktop) neu thieu ---
if not exist "desktop\node_modules" (
    echo   [i] Lan dau: cai thu vien Node ^(desktop^), cho chut...
    pushd desktop
    call npm install || (echo   [!] npm install that bai. & popd & pause & exit /b 1)
    popd
)

echo(
echo   Dang mo app desktop... [dong cua so app de tat]
echo(
pushd desktop
call npm run dev
popd

echo(
echo   App da dong.
pause
