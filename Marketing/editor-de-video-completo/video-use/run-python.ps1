# Use a Windows-local runtime outside the skill folder.
$ErrorActionPreference = 'Stop'
$skillDir = $PSScriptRoot
$pythonBin = $env:VIDEO_USE_PYTHON
if (-not $pythonBin) {
    $pythonBin = Join-Path $env:USERPROFILE '.local\share\video-use\venv\Scripts\python.exe'
}
if (-not (Test-Path -LiteralPath $pythonBin -PathType Leaf)) {
    throw 'video-use Python runtime missing. Install an external Windows venv or set VIDEO_USE_PYTHON.'
}
if ($args.Count -eq 0) {
    throw 'Pass a helper path and its arguments, or Python arguments such as -m unittest.'
}
$helperArguments = @($args)
if ($helperArguments[0] -match '^helpers[/\\]') {
    $helperArguments[0] = Join-Path $skillDir $helperArguments[0]
}
$savedUtf8 = $env:PYTHONUTF8
$savedEncoding = $env:PYTHONIOENCODING
$savedBytecode = $env:PYTHONDONTWRITEBYTECODE
try {
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    & $pythonBin @helperArguments
    $resultCode = $LASTEXITCODE
} finally {
    $env:PYTHONUTF8 = $savedUtf8
    $env:PYTHONIOENCODING = $savedEncoding
    $env:PYTHONDONTWRITEBYTECODE = $savedBytecode
}
exit $resultCode
