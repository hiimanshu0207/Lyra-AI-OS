# start-lyra.ps1
# Starts the Lyra AI OS backend and a Cloudflare Tunnel for hybrid cloud access.

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "         Lyra AI OS - Hybrid Start        " -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

# 1. Start the FastAPI backend
Write-Host "`n[1/3] Starting backend..." -ForegroundColor Yellow
Start-Process -FilePath "python" -ArgumentList "backend/main.py" -NoNewWindow -PassThru | Out-Null
Start-Sleep -Seconds 3

# 2. Check if cloudflared is installed, download if not
$cloudflaredExe = ".\cloudflared.exe"
if (-not (Test-Path $cloudflaredExe)) {
    Write-Host "`n[2/3] Downloading cloudflared..." -ForegroundColor Yellow
    Invoke-WebRequest -Uri "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" -OutFile $cloudflaredExe
} else {
    Write-Host "`n[2/3] cloudflared found." -ForegroundColor Green
}

# 3. Start Cloudflare Tunnel pointing to localhost:8765
Write-Host "`n[3/3] Starting Cloudflare Tunnel..." -ForegroundColor Yellow
Write-Host "Wait for the trycloudflare.com URL to appear below, then paste it in the Web UI Settings." -ForegroundColor White
Write-Host "==========================================" -ForegroundColor Cyan
Start-Sleep -Seconds 1
& $cloudflaredExe tunnel --url http://127.0.0.1:8765
