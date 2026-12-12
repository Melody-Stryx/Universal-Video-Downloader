$ErrorActionPreference = "Stop"

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install --upgrade pyinstaller

python -m PyInstaller `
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
python -m PyInstaller `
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

Write-Host ""
Write-Host "GUI build:        dist\UniversalVideoDownloader.exe"
Write-Host "Diagnostic build: dist\UniversalVideoDownloader-Debug.exe"
