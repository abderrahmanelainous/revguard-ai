param([switch] $Smoke, [switch] $Cloud, [string] $Python, [int] $Port = 8766)
$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
$oldPath = $env:PYTHONPATH
if (Test-Path .venv/langgraph) { $env:PYTHONPATH = (Resolve-Path .venv).Path }
$oldKey = $env:GEMINI_API_KEY
$oldEnabled = $env:GEMINI_ENABLED
$oldAllow = $env:ALLOW_EXTERNAL_AI
try {
    if (!$Python) {
        $runtime = Join-Path $HOME '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
        if (Test-Path '.venv\Scripts\python.exe') { $Python = '.venv\Scripts\python.exe' }
        elseif (Test-Path $runtime) { $Python = $runtime }
        else { $Python = 'python' }
    }
    if (($Smoke -or $Cloud) -and !$oldKey -and (Test-Path '.private\gemini.dpapi')) {
        try {
        $secure = (Get-Content '.private\gemini.dpapi' -Raw).Trim() | ConvertTo-SecureString
        $env:GEMINI_API_KEY = [Net.NetworkCredential]::new('', $secure).Password
        $secure.Dispose()
        } catch { Write-Warning "Saved credential unavailable. Set GEMINI_API_KEY in this session for cloud mode." }
    }
    if ($Smoke -or $Cloud) {
        $env:GEMINI_ENABLED = 'true'
        $env:ALLOW_EXTERNAL_AI = 'true'
    }
    if ($Smoke) { & $Python -m backend.gemini }
    else { & $Python -m backend.server --port $Port }
} finally {
    $env:GEMINI_API_KEY = $oldKey
    $env:GEMINI_ENABLED = $oldEnabled
    $env:ALLOW_EXTERNAL_AI = $oldAllow
    $env:PYTHONPATH = $oldPath
    Pop-Location
}
