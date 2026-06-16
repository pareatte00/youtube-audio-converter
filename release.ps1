param(
  [string]$Version = ""
)

$ErrorActionPreference = "Stop"

function Remove-GeneratedFile {
  param(
    [Parameter(Mandatory = $true)]
    [string]$Path
  )

  $releaseRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot "dist\releases"))
  if (-not $releaseRoot.EndsWith([System.IO.Path]::DirectorySeparatorChar)) {
    $releaseRoot = "$releaseRoot$([System.IO.Path]::DirectorySeparatorChar)"
  }

  $target = [System.IO.Path]::GetFullPath($Path)
  if (-not $target.StartsWith($releaseRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to delete outside generated release folder: $target"
  }

  if (Test-Path -LiteralPath $target) {
    Remove-Item -LiteralPath $target -Force
  }
}

Push-Location $PSScriptRoot
try {
  if (-not $Version) {
    $Version = (Get-Content -Raw ".\VERSION").Trim()
  }

  if (-not $Version) {
    throw "Version is empty. Pass -Version or set VERSION."
  }

  powershell -ExecutionPolicy Bypass -File ".\build-portable.ps1"

  $PortableRoot = Join-Path $PSScriptRoot "dist\YouTubeAudioConverterPortable"
  if (-not (Test-Path (Join-Path $PortableRoot "YouTubeAudioConverter.exe"))) {
    throw "Portable app was not built: $PortableRoot"
  }

  $ReleaseRoot = Join-Path $PSScriptRoot "dist\releases"
  New-Item -ItemType Directory -Force -Path $ReleaseRoot | Out-Null

  $ZipName = "YouTubeAudioConverter-v$Version-win64-portable.zip"
  $ZipPath = Join-Path $ReleaseRoot $ZipName
  $ShaPath = "$ZipPath.sha256"

  Remove-GeneratedFile $ZipPath
  Remove-GeneratedFile $ShaPath

  Compress-Archive -Path $PortableRoot -DestinationPath $ZipPath -CompressionLevel Optimal

  $Hash = (Get-FileHash -Algorithm SHA256 -Path $ZipPath).Hash.ToLowerInvariant()
  "$Hash  $ZipName" | Set-Content -NoNewline -Encoding ASCII -Path $ShaPath

  Write-Host ""
  Write-Host "Release built:"
  Write-Host "  $ZipPath"
  Write-Host "  $ShaPath"
}
finally {
  Pop-Location
}
