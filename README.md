# YouTube Audio Converter

A small Windows-friendly desktop app for converting authorized YouTube videos to audio.

Use it only with videos you own, created, or have permission to download.

## Best Mode

- **Original best audio**: best quality and fastest because it avoids re-encoding.
- **MP3 V0**: recommended MP3 mode when you need `.mp3`.
- **MP3 320 kbps**: larger MP3 files for tools that specifically expect 320 kbps.
- **M4A**: good compatibility without forcing MP3. Thumbnail embedding is skipped to avoid ffprobe-only post-processing failures.

## Run From Source

```powershell
.\run.ps1
```

## Build The Portable App

```powershell
.\build-portable.ps1
```

The build script installs local build tools if needed, then creates:

```text
dist\YouTubeAudioConverterPortable\
  YouTubeAudioConverter.exe
  _internal\
    assets\fonts\Outfit-Regular.ttf
  bin\
    ffmpeg.exe
```

`yt-dlp` is embedded in the app package. `ffmpeg.exe` stays in `bin` so the app starts quickly.
The app UI uses `Outfit-Regular.ttf`, which is bundled during portable builds.

Run the app with:

```powershell
.\dist\YouTubeAudioConverterPortable\YouTubeAudioConverter.exe
```

Keep the whole `YouTubeAudioConverterPortable` folder together when moving it.

## Build A Release Zip

```powershell
.\release.ps1
```

This reads `VERSION` and creates:

```text
dist\releases\YouTubeAudioConverter-v0.1.0-win64-portable.zip
dist\releases\YouTubeAudioConverter-v0.1.0-win64-portable.zip.sha256
```

To publish on GitHub:

```powershell
git tag v0.1.0
git push origin v0.1.0
```

The included GitHub Actions workflow builds the portable Windows zip and attaches it to a GitHub Release.

## Git

```text
Commit source files only. Generated app output is ignored:

bin/
build/
dist/
__pycache__/
*.spec
```

`fonts\Outfit-Regular.ttf` is source, not generated output, and should be committed.

## License

Add a `LICENSE` file before publishing publicly so users know what they are allowed to do with the app.
