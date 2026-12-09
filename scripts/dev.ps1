# Start backend (127.0.0.1:8000) and frontend (127.0.0.1:3000) together.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$backend = Start-Process -FilePath "uv" -ArgumentList @("run", "evalstudio", "serve") `
  -WorkingDirectory (Join-Path $root "backend") -PassThru -NoNewWindow
try {
  Set-Location (Join-Path $root "frontend")
  if (-not (Test-Path node_modules)) { npm install }
  npm run dev
} finally {
  if ($backend -and -not $backend.HasExited) { Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue }
}
