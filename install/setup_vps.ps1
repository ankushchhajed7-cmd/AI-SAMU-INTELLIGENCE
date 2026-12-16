# =====================================================================
#  AI-SAMU-INTELLIGENCE  -  Phase 1 VPS Installer  (READ-ONLY collector + account/risk monitor + phone push)
#  Chalane ka tarika: repo ka INSTALL.bat double-click karein.
#  Dobara chalana safe hai: jo bana hai use dobara nahi banata, .env ko nahi mitata.
# =====================================================================
param(
    [ValidateSet("auto", "sqlite", "postgres")] [string]$Db = "auto",
    [string]$Base = "C:\AISamu",
    [string]$AccountSuffix = "8433",
    [int]$MinRamGB = 4,
    [int]$MinFreeDiskGB = 15
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONIOENCODING = "utf-8"
$ProgressPreference = "SilentlyContinue"   # downloads tez hote hain

$Src = Split-Path -Parent $PSScriptRoot          # repo folder (jahan se installer chala)
$App = Join-Path $Base "app"
$Cfg = Join-Path $Base "config"
$EnvFile = Join-Path $Cfg ".env"
$Venv = Join-Path $Base "venv"
$PyVenv = Join-Path $Venv "Scripts\python.exe"
$PywVenv = Join-Path $Venv "Scripts\pythonw.exe"
$PythonUrl = "https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe"
$PgUrl = "https://get.enterprisedb.com/postgresql/postgresql-16.8-1-windows-x64.exe"
$PgService = "postgresql-x64-16"
$PgBin = "C:\Program Files\PostgreSQL\16\bin"

foreach ($d in @($Base, $App, $Cfg, "$Base\data", "$Base\logs", "$Base\reports")) {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
}
Start-Transcript -Path "$Base\logs\install.log" -Append | Out-Null

function Step($n, $t) { Write-Host ""; Write-Host "[$n] $t" -ForegroundColor Yellow }
function Ok($t) { Write-Host "    OK  $t" -ForegroundColor Green }
function Warn($t) { Write-Host "    !!  $t" -ForegroundColor Magenta }
function Fail($t) { Write-Host "    XX  $t" -ForegroundColor Red; Stop-Transcript | Out-Null; Read-Host "Enter dabayein"; exit 1 }

function New-Secret([int]$len = 24) {
    $chars = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789".ToCharArray()
    $bytes = New-Object byte[] $len
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
}

function Set-EnvValue($key, $value) {
    $lines = @(Get-Content $EnvFile -Encoding UTF8)
    $found = $false
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match "^\s*$key\s*=") { $lines[$i] = "$key=$value"; $found = $true }
    }
    if (-not $found) { $lines += "$key=$value" }
    [IO.File]::WriteAllLines($EnvFile, $lines, (New-Object Text.UTF8Encoding $false))
}

function Get-EnvValue($key) {
    if (-not (Test-Path $EnvFile)) { return "" }
    $m = Select-String -Path $EnvFile -Pattern "^\s*$key\s*=(.*)$" | Select-Object -First 1
    if ($m) { return $m.Matches[0].Groups[1].Value.Trim() } else { return "" }
}

Write-Host "=============================================" -ForegroundColor Cyan
Write-Host " AI-SAMU-INTELLIGENCE  Phase 1 Installer" -ForegroundColor Cyan
Write-Host " Sirf data padhega - koi trade/order nahi" -ForegroundColor Cyan
Write-Host "=============================================" -ForegroundColor Cyan

# ---------------------------------------------------------------- 1
Step 1 "VPS check: RAM aur disk"
$cs = Get-CimInstance Win32_ComputerSystem
$os = Get-CimInstance Win32_OperatingSystem
$ramGB = [math]::Round($cs.TotalPhysicalMemory / 1GB, 1)
$freeRamGB = [math]::Round($os.FreePhysicalMemory * 1KB / 1GB, 1)
$disk = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='C:'"
$freeDiskGB = [math]::Round($disk.FreeSpace / 1GB, 1)
$terms = @(Get-Process terminal64 -ErrorAction SilentlyContinue)
Write-Host "    RAM: $ramGB GB (khali $freeRamGB GB)  |  C: khali $freeDiskGB GB  |  MT5 terminals chalu: $($terms.Count)"
if ($freeDiskGB -lt 1.5) { Fail "C: drive me 1.5 GB se kam jagah hai. Pehle jagah khali karein (Temp, purane MT5 logs, Downloads)." }
if ($freeDiskGB -lt 4) { Warn "C: me sirf $freeDiskGB GB khali. SQLite + 2 backup + 30 din ticks ke liye chalega, par 4 GB+ behtar hai." }
if ($freeRamGB -lt 0.5) { Warn "Khali RAM bahut kam hai ($freeRamGB GB). Koi bekaar MT5 terminal band karein." }

$existingBackend = Get-EnvValue "DB_BACKEND"
if ($Db -eq "auto") {
    if ($existingBackend) { $Db = $existingBackend; Ok "Pehle wala database rakha: $Db" }
    elseif ($ramGB -ge $MinRamGB -and $freeDiskGB -ge $MinFreeDiskGB) { $Db = "postgres" }
    else { $Db = "sqlite" }
}
Ok "Database chuna: $Db   (niyam: RAM >= $MinRamGB GB aur disk >= $MinFreeDiskGB GB ho to postgres, warna sqlite)"

# ---------------------------------------------------------------- 2
Step 2 "Code copy: $App"
if (-not (Test-Path (Join-Path $Src "collector\main.py"))) { Fail "Source folder galat hai: $Src" }
robocopy $Src $App /MIR /XD .git __pycache__ data logs reports venv /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { Fail "Code copy nahi hua (robocopy $LASTEXITCODE)" }
Ok "Version $(Get-Content "$App\VERSION")"

# ---------------------------------------------------------------- 3
Step 3 "Python 3.12"
$py = $null
foreach ($c in @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe", "C:\Program Files\Python312\python.exe")) {
    if (Test-Path $c) { $py = $c; break }
}
if (-not $py) {
    Write-Host "    Python download ho raha hai (~25 MB)..."
    $pyExe = "$env:TEMP\python-3.12.8-amd64.exe"
    Invoke-WebRequest $PythonUrl -OutFile $pyExe -UseBasicParsing
    $p = Start-Process $pyExe -ArgumentList "/quiet InstallAllUsers=0 PrependPath=1 Include_test=0 Include_launcher=0" -Wait -PassThru
    if ($p.ExitCode -ne 0) { Fail "Python install fail (code $($p.ExitCode))" }
    $py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
    if (-not (Test-Path $py)) { Fail "Python install ke baad bhi $py nahi mila" }
}
Ok (& $py --version)

# ---------------------------------------------------------------- 4
Step 4 "Python packages (venv: $Venv)"
if (-not (Test-Path $PyVenv)) { & $py -m venv $Venv; if ($LASTEXITCODE) { Fail "venv nahi bana" } }
& $PyVenv -m pip install --upgrade pip --quiet --disable-pip-version-check
& $PyVenv -m pip install -r "$App\requirements.txt" --quiet --disable-pip-version-check
if ($LASTEXITCODE) { Fail "packages install nahi hue (internet?)" }
if ($Db -eq "postgres") {
    & $PyVenv -m pip install -r "$App\requirements-postgres.txt" --quiet --disable-pip-version-check
    if ($LASTEXITCODE) { Fail "psycopg install nahi hua" }
}
Ok "MetaTrader5, numpy$(if ($Db -eq 'postgres') {', psycopg'})"

# ---------------------------------------------------------------- 5
Step 5 "Settings file: $EnvFile"
if (-not (Test-Path $EnvFile)) {
    Copy-Item "$App\config\settings.example.env" $EnvFile
    Ok "Nayi .env bani"
} else { Ok "Purani .env rakhi (sirf zaroori values update hongi)" }
Set-EnvValue "DB_BACKEND" $Db
Set-EnvValue "DB_PATH" "$Base\data\aisamu.db"
Set-EnvValue "ACCOUNT_SUFFIX" $AccountSuffix
Set-EnvValue "REQUIRE_DEMO" "true"

# ---------------------------------------------------------------- 6
if ($Db -eq "postgres") {
    Step 6 "PostgreSQL 16"
    $svc = Get-Service $PgService -ErrorAction SilentlyContinue
    $superPw = Get-EnvValue "PG_SUPER_PASSWORD"
    if (-not $svc) {
        if (-not $superPw) { $superPw = New-Secret 24; Set-EnvValue "PG_SUPER_PASSWORD" $superPw }
        Write-Host "    PostgreSQL download ho raha hai (~350 MB, kuch minute)..."
        $pgExe = "$env:TEMP\postgresql-16-windows-x64.exe"
        Invoke-WebRequest $PgUrl -OutFile $pgExe -UseBasicParsing
        Write-Host "    Install ho raha hai (5-10 minute lag sakte hain)..."
        $pgArgs = "--mode unattended --unattendedmodeui none --superpassword $superPw --serverport 5432 --disable-components pgAdmin,stackbuilder"
        $p = Start-Process $pgExe -ArgumentList $pgArgs -Verb RunAs -Wait -PassThru
        if ($p.ExitCode -ne 0) { Fail "PostgreSQL install fail (code $($p.ExitCode)). Dobara chalayein ya -Db sqlite se chalayein." }
        $svc = Get-Service $PgService -ErrorAction SilentlyContinue
        if (-not $svc) { Fail "PostgreSQL service nahi mili" }
    }
    if ($svc.Status -ne "Running") {
        Start-Process powershell -Verb RunAs -Wait -ArgumentList "-NoProfile -Command Start-Service $PgService; Set-Service $PgService -StartupType Automatic"
        Start-Sleep -Seconds 5
    }
    if (-not $superPw) { Fail "PostgreSQL pehle se install hai par uska password .env (PG_SUPER_PASSWORD) me nahi. -Db sqlite se chalayein." }
    $appPw = Get-EnvValue "PG_APP_PASSWORD"
    if (-not $appPw) { $appPw = New-Secret 24; Set-EnvValue "PG_APP_PASSWORD" $appPw }
    $env:PGPASSWORD = $superPw
    $psql = Join-Path $PgBin "psql.exe"
    $roleExists = & $psql -U postgres -h localhost -tAc "SELECT 1 FROM pg_roles WHERE rolname='aisamu'"
    if ($roleExists -ne "1") { & $psql -U postgres -h localhost -c "CREATE ROLE aisamu LOGIN PASSWORD '$appPw'" | Out-Null }
    else { & $psql -U postgres -h localhost -c "ALTER ROLE aisamu PASSWORD '$appPw'" | Out-Null }
    $dbExists = & $psql -U postgres -h localhost -tAc "SELECT 1 FROM pg_database WHERE datname='aisamu'"
    if ($dbExists -ne "1") { & $psql -U postgres -h localhost -c "CREATE DATABASE aisamu OWNER aisamu" | Out-Null }
    Remove-Item Env:\PGPASSWORD
    Set-EnvValue "DB_URL" "host=localhost port=5432 dbname=aisamu user=aisamu password=$appPw"
    Set-EnvValue "PG_BIN" $PgBin
    Ok "Database 'aisamu' taiyar"
} else {
    Step 6 "SQLite (alag install ki zaroorat nahi)"
    Ok "File: $Base\data\aisamu.db"
}
# .env sirf is user aur Administrators padh sakein
icacls $EnvFile /inheritance:r /grant:r "$($env:USERNAME):(F)" "Administrators:(F)" | Out-Null

# ---------------------------------------------------------------- 7
Step 7 "MT5 terminal dhundh rahe hain (account ...$AccountSuffix)"
$env:AISAMU_HOME = $Base
Push-Location $App
$paths = @($terms | ForEach-Object { $_.Path } | Where-Object { $_ } | Sort-Object -Unique)
$terminalPath = Get-EnvValue "TERMINAL_PATH"
if ($paths.Count -gt 0) {
    $out = & $PyVenv -m collector.find_terminal @paths 2>&1
    $out | ForEach-Object { Write-Host "    $_" }
    $hit = $out | Where-Object { "$_" -like "FOUND=*" } | Select-Object -First 1
    if ($hit) { $terminalPath = "$hit".Substring(6); Set-EnvValue "TERMINAL_PATH" $terminalPath; Ok "Terminal: $terminalPath" }
}
if (-not $terminalPath) {
    Pop-Location
    Fail "...$AccountSuffix wala MT5 chalu nahi mila. Us account ka MT5 kholein (login rahe), phir INSTALL.bat dobara chalayein."
}

# ---------------------------------------------------------------- 8
Step 8 "Pehli jaanch (database + MT5, sirf padhna)"
$out = & $PyVenv -m collector.check 2>&1
$out | ForEach-Object { Write-Host "    $_" }
Pop-Location
if (-not ($out | Where-Object { "$_" -like "*CHECK_OK*" })) { Fail "Jaanch fail - upar ka message dekhein (logs: $Base\logs)" }

# ---------------------------------------------------------------- 9
Step 9 "Auto-start (Task Scheduler)"
$user = "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
$every5 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration (New-TimeSpan -Days 3650)
$logon = New-ScheduledTaskTrigger -AtLogOn -User $user
$act = New-ScheduledTaskAction -Execute $PywVenv -Argument "-m collector.main" -WorkingDirectory $App
Register-ScheduledTask -TaskName "AISamu-Collector" -Action $act -Trigger @($logon, $every5) -Principal $principal -Settings $settings -Force | Out-Null
Ok "AISamu-Collector: login par + har 5 minute check (band ho gaya to khud chalu)"

$every30 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(3) -RepetitionInterval (New-TimeSpan -Minutes 30) -RepetitionDuration (New-TimeSpan -Days 3650)
$updAct = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$App\install\update.ps1`""
$updSettings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 20) -StartWhenAvailable
Register-ScheduledTask -TaskName "AISamu-Updater" -Action $updAct -Trigger $every30 -Principal $principal -Settings $updSettings -Force | Out-Null
Ok "AISamu-Updater: har 30 minute GitHub (main) se naya version"

# ---------------------------------------------------------------- 10
Step 10 "Desktop buttons"
$desk = Join-Path ([Environment]::GetFolderPath("Desktop")) "AI-SAMU"
New-Item -ItemType Directory -Force -Path $desk | Out-Null
Copy-Item "$App\install\buttons\*.bat" $desk -Force
Ok "Desktop par 'AI-SAMU' folder: STATUS, REPORT, ACCEPTANCE, START, STOP, UPDATE"

# ---------------------------------------------------------------- 11
Step 11 "Collector chalu"
Start-ScheduledTask -TaskName "AISamu-Collector"
Write-Host "    Pehli baar history bharne me 2-5 minute lagte hain. 60 second ruk rahe hain..."
Start-Sleep -Seconds 60
$st = "$Base\data\status.json"
if (Test-Path $st) {
    $j = Get-Content $st -Raw -Encoding UTF8 | ConvertFrom-Json
    Ok "Chal raha hai: $($j.symbol) | account $($j.account) | ticks $($j.ticks_saved_since_start) | last tick $($j.last_tick_utc) UTC"
} else {
    Warn "status.json abhi nahi bana (history bhar raha hoga). 5 minute baad Desktop\AI-SAMU\STATUS.bat dabayein."
}

Write-Host ""
Write-Host "=============================================" -ForegroundColor Cyan
Write-Host " INSTALL POORA. Collector 24x7 chalega." -ForegroundColor Green
Write-Host " Desktop\AI-SAMU\STATUS.bat  = abhi kya chal raha hai" -ForegroundColor Cyan
Write-Host " Desktop\AI-SAMU\REPORT.bat  = Data Health Report" -ForegroundColor Cyan
Write-Host " 5 trading din baad ACCEPTANCE.bat chalayein" -ForegroundColor Cyan
Write-Host "=============================================" -ForegroundColor Cyan
Stop-Transcript | Out-Null
Read-Host "Enter dabayein"
