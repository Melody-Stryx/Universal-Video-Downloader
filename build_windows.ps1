$ErrorActionPreference = "Stop"

# mega-public-client 0.1.1 only declares tested Python classifiers through 3.13.
# Build with 3.13 instead of silently using a newer system Python.
$PythonLauncher = Get-Command py -ErrorAction SilentlyContinue
if (-not $PythonLauncher) {
    throw "Python Launcher (py.exe) is required. Install Python 3.13 x64 and enable the Python Launcher."
}
& py -3.13 -c "import sys; print('Build Python:', sys.version)"
if ($LASTEXITCODE -ne 0) {
    throw "Python 3.13 was not found. Install Python 3.13 x64, then rerun this script."
}

& py -3.13 -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
& py -3.13 -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
& py -3.13 -m pip install --upgrade pyinstaller
if ($LASTEXITCODE -ne 0) { throw "PyInstaller installation failed." }

py -3.13 -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name "UniversalVideoDownloader" `
    --collect-all yt_dlp `
    --collect-all imageio_ffmpeg `
    --collect-all mega_client `
    app.py

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller GUI build failed with exit code $LASTEXITCODE"
}

# Build a second executable with a visible console so startup tracebacks
# remain visible when launched from an existing PowerShell window.
py -3.13 -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --console `
    --name "UniversalVideoDownloader-Debug" `
    --collect-all yt_dlp `
    --collect-all imageio_ffmpeg `
    --collect-all mega_client `
    app.py

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller diagnostic build failed with exit code $LASTEXITCODE"
}

# Create a launcher that keeps the diagnostic console open and captures
# both stdout and stderr, including failures before app.py can initialize logging.
$debugLauncher = @'
@echo off
setlocal
cd /d "%~dp0"
if not exist "..\log" mkdir "..\log"
echo Starting Universal Video Downloader diagnostic build...
echo Console output: %CD%\..\log\debug-console.log
"UniversalVideoDownloader-Debug.exe" 1>>"..\log\debug-console.log" 2>>&1
set "APP_EXIT=%ERRORLEVEL%"
echo.
echo Application exited with code %APP_EXIT%.
echo Console output was appended to ..\log\debug-console.log
pause
exit /b %APP_EXIT%
'@
Set-Content -Path "dist\Run-Debug.bat" -Value $debugLauncher -Encoding ASCII

Write-Host ""
Write-Host "GUI build:        dist\UniversalVideoDownloader.exe"
Write-Host "Diagnostic build: dist\UniversalVideoDownloader-Debug.exe"
Write-Host "Debug launcher:   dist\Run-Debug.bat"
