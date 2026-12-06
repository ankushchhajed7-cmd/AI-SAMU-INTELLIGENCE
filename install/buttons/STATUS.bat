@echo off
rem Collector abhi kya kar raha hai - status.json Notepad me
if not exist "C:\AISamu\data\status.json" (echo status.json abhi nahi bana - collector shuru ho raha hoga. 2 minute baad dobara dabayein. & pause & exit /b)
schtasks /query /tn AISamu-Collector /fo list | findstr /i "Status"
start "" notepad "C:\AISamu\data\status.json"
