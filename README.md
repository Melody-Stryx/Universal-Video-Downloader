# Universal Video Downloader

A local Windows desktop application for inspecting and downloading media from URLs supported by [yt-dlp](https://github.com/yt-dlp/yt-dlp), plus public MEGA file and folder links through a dedicated MEGA client. FFmpeg handles media merging and conversion.

## Current status

The application provides URL inspection, format selection, download progress, and a local download destination. Public MEGA file links are downloaded in their original format. Public MEGA folder links download the complete folder tree and preserve subfolder paths. The folder workflow includes non-video files as well as videos; inspection reports the number of recognised video files. Website support depends on yt-dlp extractors and the source site's current implementation; no downloader can guarantee support for every URL.

DRM-protected services such as Netflix are not supported. The application does not attempt to bypass DRM, paywalls, access controls, or authentication restrictions. Use it only for media you own or are authorised to download, and respect each service's terms.

## Requirements

- Windows 10/11 (64-bit)
- Python 3.13 x64 for building from source (the bundled executable does not require Python on the target PC)
- Internet connection

FFmpeg is supplied through the `imageio-ffmpeg` Python package, so a separate system installation is not normally required.

## Run from source

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python app.py
```

## Build a single Windows executable

Run this from PowerShell in the repository directory:

```powershell
.\build_windows.ps1
```

The standalone executable will be created at:

```
dist\UniversalVideoDownloader.exe
```

If the app fails to start or a download crashes, run `dist\Run-Debug.bat`.
It keeps the diagnostic console open. Python tracebacks are written to
`log\crash.log`; startup console output is captured separately in
`log\debug-console.log`, both beside the project folder.

The executable bundles the Python runtime and application dependencies. It does not require Python to be installed on the target PC.

## Notes

- Downloads are saved locally; URLs and media are not uploaded to a project server.
- Some sites require an authorised browser session. Browser-cookie support may be added in a later release; do not share cookie databases or session tokens.
- Some formats require FFmpeg to merge separate video and audio streams.
- A source may block automated access, require a login, use DRM, or change its delivery mechanism. Those cases may be unavailable.

## Project structure

```text
app.py             Desktop interface
worker.py          Background inspection and download workers
downloader.py      yt-dlp integration and format handling
build_windows.ps1  Windows executable build script
requirements.txt
```
