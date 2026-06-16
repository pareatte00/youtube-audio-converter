$ErrorActionPreference = "Stop"

function Remove-GeneratedDirectory {
  param(
    [Parameter(Mandatory = $true)]
    [string]$Path
  )

  $distRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot "dist"))
  if (-not $distRoot.EndsWith([System.IO.Path]::DirectorySeparatorChar)) {
    $distRoot = "$distRoot$([System.IO.Path]::DirectorySeparatorChar)"
  }
  $target = [System.IO.Path]::GetFullPath($Path)

  if (-not $target.StartsWith($distRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to delete outside generated dist folder: $target"
  }

  if (Test-Path $target) {
    Remove-Item -LiteralPath $target -Recurse -Force
  }
}

Push-Location $PSScriptRoot
try {
  python -m pip show pyinstaller *> $null
  if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing PyInstaller..."
    python -m pip install pyinstaller
  }

  python -m pip show yt-dlp *> $null
  if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing yt-dlp..."
    python -m pip install yt-dlp
  }

  $SourceBin = Join-Path $PSScriptRoot "bin"
  $FfmpegExe = Join-Path $SourceBin "ffmpeg.exe"
  $FontFile = Join-Path $PSScriptRoot "fonts\Outfit-Regular.ttf"

  if (-not (Test-Path $FfmpegExe)) {
    Write-Host "Installing portable ffmpeg..."
    powershell -ExecutionPolicy Bypass -File ".\install-tools.ps1" -TargetRoot $PSScriptRoot
  }

  if (-not (Test-Path $FontFile)) {
    throw "Missing required font: $FontFile"
  }

  $OutputRoot = Join-Path $PSScriptRoot "dist\YouTubeAudioConverterPortable"
  $IntermediateDist = Join-Path $PSScriptRoot "dist\portable-build"
  $PortableWork = Join-Path $PSScriptRoot "build\portable"

  Remove-GeneratedDirectory $OutputRoot
  Remove-GeneratedDirectory $IntermediateDist

  python -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --name "YouTubeAudioConverter" `
    --distpath $IntermediateDist `
    --workpath $PortableWork `
    --collect-submodules "yt_dlp" `
    --add-data "$FontFile;assets/fonts" `
    ".\youtube_audio_converter.py"

  Move-Item -LiteralPath (Join-Path $IntermediateDist "YouTubeAudioConverter") -Destination $OutputRoot

  $OutputBin = Join-Path $OutputRoot "bin"
  New-Item -ItemType Directory -Force -Path $OutputBin | Out-Null
  Copy-Item -Force -Path $FfmpegExe -Destination (Join-Path $OutputBin "ffmpeg.exe")

  Remove-GeneratedDirectory $IntermediateDist

  Write-Host ""
  Write-Host "Built portable folder:"
  Write-Host "  $OutputRoot"
  Write-Host ""
  Write-Host "Run:"
  Write-Host "  $OutputRoot\YouTubeAudioConverter.exe"
}
finally {
  Pop-Location
}
