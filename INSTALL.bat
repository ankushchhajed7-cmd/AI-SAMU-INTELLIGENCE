@echo off
title AI-SAMU-INTELLIGENCE Installer
rem ==============================================================
rem  VPS par sirf is file ko double-click karein.
rem  GitHub se latest code download karke install\setup_vps.ps1 chalata hai.
rem  Admin ki zaroorat nahi (PostgreSQL chuna gaya to ek baar Yes poochega).
rem  Shuru karne se pehle: ...8433 wala MT5 terminal khula aur login hona chahiye.
rem ==============================================================
echo.
echo  AI-SAMU-INTELLIGENCE ka code GitHub se download ho raha hai...
echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; $ProgressPreference='SilentlyContinue'; $z=Join-Path $env:TEMP 'aisamu_src.zip'; $x=Join-Path $env:TEMP 'aisamu_src'; Invoke-WebRequest 'https://github.com/ankushchhajed7-cmd/AI-SAMU-INTELLIGENCE/archive/refs/heads/main.zip' -OutFile $z -UseBasicParsing; if (Test-Path $x) { Remove-Item $x -Recurse -Force }; Expand-Archive $z $x -Force; $s=(Get-ChildItem $x -Directory | Select-Object -First 1).FullName; & (Join-Path $s 'install\setup_vps.ps1')"
if errorlevel 1 (
  echo.
  echo  Kuch gadbad hui. Upar ka message padhein. Log: C:\AISamu\logs\install.log
  pause
)
