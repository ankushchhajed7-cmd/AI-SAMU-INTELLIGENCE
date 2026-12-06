# AI-SAMU-INTELLIGENCE  -  Auto Updater
# Task Scheduler har 30 minute chalata hai (ya Desktop\AI-SAMU\UPDATE.bat).
# GitHub main par naya commit ho to: code download -> collector roko -> copy -> packages -> collector chalu.
# config\.env, data, logs, reports ko kabhi nahi chhoota.
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = "SilentlyContinue"

$App = Split-Path -Parent $PSScriptRoot
$Base = Split-Path -Parent $App
$Repo = "ankushchhajed7-cmd/AI-SAMU-INTELLIGENCE"
$ShaFile = "$Base\data\app_sha.txt"
$Log = "$Base\logs\update.log"
$PyVenv = "$Base\venv\Scripts\python.exe"

function L($t) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $t" | Add-Content $Log -Encoding UTF8 }

function Stop-Collector {
    New-Item "$Base\data\STOP" -ItemType File -Force | Out-Null
    for ($i = 0; $i -lt 30; $i++) {
        $p = @(Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" |
            Where-Object { $_.CommandLine -like "*collector.main*" })
        if ($p.Count -eq 0) { return }
        Start-Sleep -Seconds 2
    }
    $p | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    L "collector 60s me nahi ruka - zabardasti band kiya"
}

try {
    $c = Invoke-RestMethod "https://api.github.com/repos/$Repo/commits/main" -Headers @{ "User-Agent" = "AISamu-Updater" } -UseBasicParsing
    $sha = "$($c.sha)".Trim()
    if (-not $sha) { throw "GitHub se sha nahi mila" }
    $old = if (Test-Path $ShaFile) { (Get-Content $ShaFile -Raw).Trim() } else { "" }
    if (-not $old) { Set-Content $ShaFile $sha; L "pehli baar: version yaad rakha $sha"; exit 0 }
    if ($sha -eq $old) { exit 0 }

    L "naya version mila: $($old.Substring(0,7)) -> $($sha.Substring(0,7))"
    $z = "$env:TEMP\aisamu_update.zip"
    $x = "$env:TEMP\aisamu_update"
    Invoke-WebRequest "https://github.com/$Repo/archive/$sha.zip" -OutFile $z -UseBasicParsing
    if (Test-Path $x) { Remove-Item $x -Recurse -Force }
    Expand-Archive $z $x -Force
    $src = (Get-ChildItem $x -Directory | Select-Object -First 1).FullName
    if (-not (Test-Path "$src\collector\main.py")) { throw "download me collector\main.py nahi mila" }

    $reqOld = (Get-Content "$App\requirements*.txt" -Raw) -join ""
    Stop-Collector
    robocopy $src $App /MIR /XD .git __pycache__ data logs reports venv /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy fail $LASTEXITCODE" }
    $reqNew = (Get-Content "$App\requirements*.txt" -Raw) -join ""
    if ($reqNew -ne $reqOld) {
        & $PyVenv -m pip install -r "$App\requirements.txt" --quiet --disable-pip-version-check
        if ((Select-String -Path "$Base\config\.env" -Pattern "^DB_BACKEND=postgres" -Quiet)) {
            & $PyVenv -m pip install -r "$App\requirements-postgres.txt" --quiet --disable-pip-version-check
        }
        L "packages update hue"
    }
    Remove-Item "$Base\data\STOP" -Force -ErrorAction SilentlyContinue
    $enabled = (Get-ScheduledTask -TaskName "AISamu-Collector").State -ne "Disabled"
    if ($enabled) { Start-ScheduledTask -TaskName "AISamu-Collector" }
    Set-Content $ShaFile $sha
    L "update poora: v$(Get-Content "$App\VERSION") (collector $(if ($enabled) {'chalu'} else {'STOP par hi rakha'}))"
} catch {
    L "ERROR: $_"
    Remove-Item "$Base\data\STOP" -Force -ErrorAction SilentlyContinue
}
