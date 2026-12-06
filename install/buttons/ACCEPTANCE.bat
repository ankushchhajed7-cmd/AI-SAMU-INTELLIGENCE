@echo off
rem Phase 1 Acceptance Test (8 checks)
set AISAMU_HOME=C:\AISamu
set PYTHONIOENCODING=utf-8
cd /d C:\AISamu\app
C:\AISamu\venv\Scripts\python.exe -m collector.acceptance > nul 2>&1
for /f "delims=" %%f in ('dir /b /o-d C:\AISamu\reports\acceptance_*.txt') do (start "" notepad "C:\AISamu\reports\%%f" & goto :eof)
echo Test nahi chala - C:\AISamu\logs dekhein
pause
