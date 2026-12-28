param(
  [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $here

$logDir = Join-Path $here "data\logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$stamp = Get-Date -Format "yyyy-MM-dd_HHmmss"
$log = Join-Path $logDir "daily_$stamp.log"

function Log([string]$msg) {
  $line = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg
  $line | Tee-Object -FilePath $log -Append
}

try {
  Log "inicio daily --since-last"
  $env:PYTHONPATH = (Join-Path $here "src")
  Log "Ejecutando daily --since-last"
  $dailyOutput = & $Python -m precios_verduras.cli daily --source sniim --since-last 2>&1 | Tee-Object -FilePath $log -Append
  if ($LASTEXITCODE -ne 0) { throw "daily fallo con exit code $LASTEXITCODE" }
  
  # Detectar si se ingirieron datos nuevos
  $hasNewData = $true
  if ($dailyOutput -match "0 insertadas" -or $dailyOutput -match "0 nuevas" -or $dailyOutput -match "sin datos nuevos" -or $dailyOutput -match "Total insertadas: 0" -or $dailyOutput -match "Total nuevas: 0") {
    $hasNewData = $false
  }
  
  & $Python -m precios_verduras.cli aggregate --period day 2>&1 | Tee-Object -FilePath $log -Append
  & $Python -m precios_verduras.cli aggregate --period week 2>&1 | Tee-Object -FilePath $log -Append
  & $Python -m precios_verduras.cli aggregate --period month 2>&1 | Tee-Object -FilePath $log -Append
  & $Python -m precios_verduras.cli publish 2>&1 | Tee-Object -FilePath $log -Append
  if ($LASTEXITCODE -ne 0) { throw "publish fallo con exit code $LASTEXITCODE" }

  $gitDir = Join-Path $here ".git"
  if (Test-Path -LiteralPath $gitDir) {
    $remotes = @(& git remote)
    if ($LASTEXITCODE -eq 0 -and $remotes.Count -gt 0) {
      if (-not $hasNewData) {
        Log "No se detectaron datos nuevos en la ingesta (ej. día festivo o fin de semana); se omite commit y push."
      } else {
        & git add docs/data/resumen.json 2>&1 | Tee-Object -FilePath $log -Append
        & git diff --cached --quiet
        if ($LASTEXITCODE -ne 0) {
          $msg = "chore(data): daily price update " + (Get-Date -Format "yyyy-MM-dd")
          & git commit -m $msg 2>&1 | Tee-Object -FilePath $log -Append
          if ($LASTEXITCODE -eq 0) {
            & git push 2>&1 | Tee-Object -FilePath $log -Append
            if ($LASTEXITCODE -ne 0) { Log "WARN: git push fallo" } else { Log "git push ok" }
          } else { Log "WARN: git commit fallo" }
        } else { Log "sin cambios en resumen.json para publicar" }
      }
    } else { Log "sin remote configurado; se omite commit/push" }
  } else { Log "no es repo git; se omite commit/push" }
  Log "fin ok"
  exit 0
}
catch {
  Log "ERROR: $($_.Exception.Message)"
  exit 1
}
