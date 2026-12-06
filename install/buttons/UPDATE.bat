@echo off
rem GitHub se naya version abhi lao
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\AISamu\app\install\update.ps1"
echo Update check poora. Detail: C:\AISamu\logs\update.log
type "C:\AISamu\logs\update.log" 2> nul
pause
