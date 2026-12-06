@echo off
rem Data Health Report banao aur Notepad me kholo
set AISAMU_HOME=C:\AISamu
set PYTHONIOENCODING=utf-8
cd /d C:\AISamu\app
C:\AISamu\venv\Scripts\python.exe -m collector.report > nul 2>&1
for /f "delims=" %%f in ('dir /b /o-d C:\AISamu\reports\health_*.txt') do (start "" notepad "C:\AISamu\reports\%%f" & goto :eof)
echo Report nahi bani - C:\AISamu\logs dekhein
pause
