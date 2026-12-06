@echo off
rem Collector band (auto-start bhi band, jab tak START.bat na dabayein)
schtasks /change /tn AISamu-Collector /disable > nul
type nul > "C:\AISamu\data\STOP"
echo Collector 5-10 second me band ho jayega. Wapas chalane ke liye START.bat.
timeout /t 10 > nul
