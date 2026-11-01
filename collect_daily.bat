@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Thu thap 1 lan cho tat ca kenh trong watchlist (dung cho Task Scheduler).
rem Ghi log ra data\logs\daily_collect.log
if not exist "data\logs" mkdir "data\logs"
echo [%date% %time%] bat dau thu thap >> "data\logs\daily_collect.log"
python run.py --collect >> "data\logs\daily_collect.log" 2>&1
echo [%date% %time%] xong >> "data\logs\daily_collect.log"
