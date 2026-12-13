# Start DSA Practice (with the Qwen tutor) in Docker. Usage: .\start.ps1  -> http://localhost:5173
# Runs the crew's one-agent-app-at-a-time check first (if the qwen-agent repo is next to this one).
$preflight = Join-Path $PSScriptRoot "..\qwen-agent\scripts\agent_preflight.py"
if (Test-Path $preflight) {
    $py = Join-Path $PSScriptRoot "..\qwen-agent\.venv\Scripts\python.exe"
    if (-not (Test-Path $py)) { $py = "python" }
    & $py $preflight --app tutor-docker
    if ($LASTEXITCODE -ne 0) { exit 1 }
} else {
    Write-Host "qwen-agent not found next to this repo: skipping the one-app check" -ForegroundColor Yellow
}

# Ollama runs on the host; the backend container reaches it at host.docker.internal.
$ollamaUrl = "http://127.0.0.1:11434"
try { Invoke-RestMethod "$ollamaUrl/api/version" -TimeoutSec 2 | Out-Null }
catch {
    $app = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama app.exe"
    if (Test-Path $app) { Write-Host "Starting Ollama..." -ForegroundColor Yellow; Start-Process $app }
    else { Write-Host "Ollama isn't running: the tutor will be offline." -ForegroundColor Yellow }
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error "docker not found. Open a new terminal after installing Docker Desktop, and start Docker Desktop."
    exit 1
}
Set-Location $PSScriptRoot
Write-Host "DSA Practice: http://localhost:5173  (Ctrl+C to stop)" -ForegroundColor Cyan
docker compose up --build
