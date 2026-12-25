[CmdletBinding()]
param(
    [ValidateSet('start','stop','restart','status','logs','check')]
    [string]$Action = 'start',
    [ValidateSet('web','frontend','postgres','redis','minio','flowable','flowable-db','workflow-worker','directory-worker','mail-worker','migrate','minio-init')]
    [string]$Service,
    [ValidateRange(1,2000)][int]$Tail = 100,
    [ValidateRange(30,900)][int]$TimeoutSeconds = 300
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
function Read-Settings([string]$Path) {
    $parseErrors = $null
    $ast = [System.Management.Automation.Language.Parser]::ParseFile($Path, [ref]$null, [ref]$parseErrors)
    if ($parseErrors) { throw 'Invalid operations settings file.' }
    $table = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.HashtableAst] }, $true)
    if (-not $table) { throw 'Operations settings must contain a data hashtable.' }
    return $table.SafeGetValue()
}
$config = Read-Settings (Join-Path $PSScriptRoot 'settings.psd1')
$local = Join-Path $PSScriptRoot 'settings.local.psd1'
if (Test-Path -LiteralPath $local) {
    $overrides = Read-Settings $local
    foreach ($key in $overrides.Keys) { $config[$key] = $overrides[$key] }
}
$dockerArgs = @()
if ($config.DockerConfig) {
    if (-not (Test-Path -LiteralPath $config.DockerConfig -PathType Container)) {
        throw 'Docker config directory is missing. Update operations/settings.local.psd1.'
    }
    $dockerArgs += @('--config', $config.DockerConfig)
}
$composeArgs = @('compose','--project-directory',$root,'--env-file',(Join-Path $root '.env'),'-p',$config.ProjectName,
    '-f',(Join-Path $root 'compose.yaml'),'-f',(Join-Path $root 'compose.flowable.yaml'))
function Invoke-Compose([string[]]$Arguments) {
    & docker @dockerArgs @composeArgs @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose failed (exit $LASTEXITCODE)." }
}
function Test-Engine {
    try {
        & docker @dockerArgs info --format '{{.ServerVersion}}' 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}
function Require-Engine([bool]$AutoStart) {
    if (Test-Engine) { return }
    if (-not $AutoStart) { throw 'Docker engine is unavailable. Run start first.' }
    $desktop = Join-Path $env:ProgramFiles 'Docker/Docker/Docker Desktop.exe'
    if (-not (Test-Path -LiteralPath $desktop)) { throw 'Start your Docker engine first.' }
    Write-Host 'Starting Docker Desktop...'
    Start-Process -FilePath $desktop -WindowStyle Hidden
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        Start-Sleep -Seconds 3
        if (Test-Engine) { return }
    } while ((Get-Date) -lt $deadline)
    throw 'Docker Desktop did not become ready before timeout.'
}
function Confirm-Ready {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    $expected = @('postgres','redis','minio','flowable-db','flowable','web','frontend','workflow-worker','directory-worker','mail-worker')
    do {
        try {
            $running = @(Invoke-Compose @('ps','--status','running','--services'))
            $missing = @($expected | Where-Object { $_ -notin $running })
            if ($missing.Count -gt 0) { throw ('Services not running: ' + ($missing -join ', ')) }
            $response = Invoke-WebRequest -Uri ($config.BaseUrl.TrimEnd('/') + '/api/v1/system/health/ready/') -UseBasicParsing -TimeoutSec 25
            $health = $response.Content | ConvertFrom-Json
            if ($health.status -ne 'ok') { throw 'Backend readiness check failed.' }
            $page = Invoke-WebRequest -Uri ($config.BaseUrl.TrimEnd('/') + '/') -UseBasicParsing -TimeoutSec 10
            if ($page.StatusCode -ne 200 -or $page.Content -notmatch '<div id="app"') { throw 'Frontend check failed.' }
            Write-Host ('Ready: ' + $config.BaseUrl)
            $health.checks | Format-List | Out-Host
            return
        } catch { $lastFailure = $_.Exception.Message }
        Start-Sleep -Seconds 3
    } while ((Get-Date) -lt $deadline)
    throw "Readiness timeout: $lastFailure Run logs for details."
}
try {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Docker CLI is not installed.' }
    if (-not (Test-Path -LiteralPath (Join-Path $root '.env'))) { throw 'Project .env is missing; restore it before starting.' }
    Require-Engine ($Action -in @('start','restart'))
    Write-Host ("EDMS action={0} project={1}" -f $Action,$config.ProjectName)
    switch ($Action) {
        'start' {
            Invoke-Compose @('up','-d','--no-build','--pull','never')
            # Nginx must refresh the backend DNS after container recreation.
            Invoke-Compose @('restart','frontend')
            Confirm-Ready
            Invoke-Compose @('ps','--all')
        }
        'stop' { Invoke-Compose @('stop') }
        'restart' {
            Invoke-Compose @('stop')
            Invoke-Compose @('up','-d','--no-build','--pull','never')
            Invoke-Compose @('restart','frontend')
            Confirm-Ready
            Invoke-Compose @('ps','--all')
        }
        'status' { Invoke-Compose @('ps','--all') }
        'logs' {
            $logArgs = @('logs','--no-color','--tail',"$Tail")
            if ($Service) { $logArgs += $Service }
            Invoke-Compose $logArgs
        }
        'check' { Confirm-Ready; Invoke-Compose @('ps','--all') }
    }
} catch {
    Write-Host ('ERROR: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
