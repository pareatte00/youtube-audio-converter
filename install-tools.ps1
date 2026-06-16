param(
  [string]$TargetRoot = ""
)

$ErrorActionPreference = "Stop"

$AppRoot = if ($TargetRoot) {
  $TargetRoot
} elseif (Test-Path (Join-Path $PSScriptRoot "dist\YouTubeAudioConverterPortable\YouTubeAudioConverter.exe")) {
  Join-Path $PSScriptRoot "dist\YouTubeAudioConverterPortable"
} else {
  $PSScriptRoot
}

$BinDir = Join-Path $AppRoot "bin"

New-Item -ItemType Directory -Force -Path $BinDir | Out-Null

Write-Host "Installing portable ffmpeg to:"
Write-Host "  $BinDir"
Write-Host ""

Write-Host "Installing/updating Python packages..."
python -m pip install --upgrade imageio-ffmpeg

$FfmpegExe = python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"

Copy-Item -Force -Path $FfmpegExe -Destination (Join-Path $BinDir "ffmpeg.exe")

Write-Host ""
Write-Host "Done. Restart the converter app, or click Refresh if it is already open."
