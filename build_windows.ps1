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
    throw "PyInstaller build failed with exit code $LASTEXITCODE"
}

Write-Host ""
Write-Host "Build complete: dist\UniversalVideoDownloader.exe"
