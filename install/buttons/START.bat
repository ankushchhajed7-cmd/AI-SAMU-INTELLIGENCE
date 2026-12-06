@echo off
rem Collector chalu (aur auto-start wapas on)
schtasks /change /tn AISamu-Collector /enable > nul
del /q "C:\AISamu\data\STOP" 2> nul
schtasks /run /tn AISamu-Collector
echo Collector chalu ho gaya. 1 minute baad STATUS.bat dabayein.
timeout /t 5 > nul
