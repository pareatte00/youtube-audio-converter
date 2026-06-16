param(
  [string]$TargetRoot = ""
)

$ErrorActionPreference = "Stop"

$AppRoot = if ($TargetRoot) {
  $TargetRoot
} elseif (Test-Path (Join-Path $PSScriptRoot "dist\YouTubeAudioConverter.exe")) {
  Join-Path $PSScriptRoot "dist"
} else {
  $PSScriptRoot
}

$BinDir = Join-Path $AppRoot "bin"

New-Item -ItemType Directory -Force -Path $BinDir | Out-Null

Write-Host "Installing portable tools to:"
Write-Host "  $BinDir"
Write-Host ""

Write-Host "Installing/updating Python packages..."
python -m pip install --upgrade yt-dlp imageio-ffmpeg

$YtDlpExe = python -c "import pathlib, sysconfig; scripts = pathlib.Path(sysconfig.get_path('scripts')); candidates = [scripts / 'yt-dlp.exe', scripts / 'yt-dlp']; print(next(str(path) for path in candidates if path.exists()))"
$FfmpegExe = python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"

Copy-Item -Force -Path $YtDlpExe -Destination (Join-Path $BinDir "yt-dlp.exe")
Copy-Item -Force -Path $FfmpegExe -Destination (Join-Path $BinDir "ffmpeg.exe")

Write-Host ""
Write-Host "Done. Restart the converter app, or click Refresh if it is already open."
