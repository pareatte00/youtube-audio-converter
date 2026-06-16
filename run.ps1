$ErrorActionPreference = "Stop"

Push-Location $PSScriptRoot
try {
  python ".\youtube_audio_converter.py"
}
finally {
  Pop-Location
}
