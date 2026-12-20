# update-winget-manifest.ps1 - regenerate winget manifests for a release.
#
# The winget community repo needs three YAML files per version:
#   <Publisher>.<Package>.<version>.installer.yaml
#   <Publisher>.<Package>.<version>.locale.en-US.yaml
#   <Publisher>.<Package>.<version>.yaml
# plus the exact SHA256 of the installer artifact. This script derives the
# version from APP_VERSION (app/constants.py) unless -Version is given,
# hashes the release zip, and rewrites the manifests in-place under
# packaging/winget/manifests/.
#
# Usage (from repo root):
#   .\scripts\update-winget-manifest.ps1 `
#       -ArtifactPath .\dist\chrisnov-media-toolkit-v1.0.0-windows-x64-bundled.zip `
#       -Url "https://github.com/chrisnov-it/Chrisnov-Media-Toolkit/releases/download/v1.0.0/chrisnov-media-toolkit-v1.0.0-windows-x64-bundled.zip"
#
# Optional: -Version 1.2.3 overrides APP_VERSION; -ExeName renames the
# nested portable exe (default: chrisnov-media-toolkit-v<version>-windows-x64-bundled.exe).

param (
    [Parameter(Mandatory = $true)]
    [string]$ArtifactPath,

    [Parameter(Mandatory = $true)]
    [string]$Url,

    [string]$Version = "",
    [string]$ExeName = ""
)

$ErrorActionPreference = "Stop"

# --- Resolve version ---------------------------------------------------------
if (-not $Version) {
    # Read APP_VERSION = "x.y.z" from app/constants.py.
    $line = Select-String -Path "app\constants.py" -Pattern '^APP_VERSION\s*=\s*"([^"]+)"' | Select-Object -First 1
    if (-not $line) {
        Write-Error "Could not read APP_VERSION from app/constants.py; pass -Version explicitly."
    }
    $Version = $line.Matches[0].Groups[1].Value
}

if ($Version -notmatch '^\d+\.\d+\.\d+$') {
    Write-Error "Version must look like 1.2.3 (got '$Version')."
}

if (-not $ExeName) {
    $ExeName = "chrisnov-media-toolkit-v$Version-windows-x64-bundled.exe"
}

# --- Validate artifact -------------------------------------------------------
if (-not (Test-Path $ArtifactPath)) {
    Write-Error "Artifact not found: $ArtifactPath"
}
$ArtifactPath = (Resolve-Path $ArtifactPath).Path

Write-Host "==> Hashing $ArtifactPath ..." -ForegroundColor Cyan
$hash = (Get-FileHash -Algorithm SHA256 -Path $ArtifactPath).Hash
Write-Host "    SHA256: $hash" -ForegroundColor Gray

# --- Paths -------------------------------------------------------------------
$Publisher = "ChrisnovITSolutions"
$Package   = "ChrisnovMediaToolkit"
$Id        = "$Publisher.$Package"
$dir       = Join-Path "packaging\winget\manifests\c" "$Publisher\$Package\$Version"
New-Item -ItemType Directory -Force -Path $dir | Out-Null

# --- installer.yaml ----------------------------------------------------------
$installer = @"
# Created using update-winget-manifest.ps1
# yaml-language-server: `$schema=https://aka.ms/winget-manifest.installer.1.9.0.schema.json

PackageIdentifier: $Id
PackageVersion: $Version
InstallerType: zip
NestedInstallerType: portable
NestedInstallerFiles:
  - RelativeFilePath: $ExeName
    PortableCommandAlias: chrisnov-media-toolkit
ReleaseDate: $(Get-Date -Format "yyyy-MM-dd")
Installers:
  - Architecture: x64
    InstallerUrl: $Url
    InstallerSha256: $hash
ManifestType: installer
ManifestVersion: 1.9.0
"@

# --- locale.en-US.yaml --------------------------------------------------------
$locale = @"
# Created using update-winget-manifest.ps1
# yaml-language-server: `$schema=https://aka.ms/winget-manifest.defaultLocale.1.9.0.schema.json

PackageIdentifier: $Id
PackageVersion: $Version
PackageLocale: en-US
Publisher: Chrisnov IT Solutions
PublisherUrl: https://chrisnov.com
PublisherSupportUrl: https://github.com/chrisnov-it/Chrisnov-Media-Toolkit/issues
PackageName: Chrisnov Media Toolkit
PackageUrl: https://github.com/chrisnov-it/Chrisnov-Media-Toolkit
License: MIT
LicenseUrl: https://github.com/chrisnov-it/Chrisnov-Media-Toolkit/blob/main/LICENSE
ShortDescription: Desktop media downloader and converter powered by yt-dlp and FFmpeg.
Description: >-
  Minimal cross-platform media downloader and converter built with PySide6,
  yt-dlp, and FFmpeg. Download videos, playlists, or audio from YouTube and
  1000+ sites, clean up titles and embedded metadata automatically, and
  convert local audio or video files in batches.
Tags:
  - audio-converter
  - downloader
  - ffmpeg
  - media
  - video-converter
  - yt-dlp
ReleaseNotesUrl: https://github.com/chrisnov-it/Chrisnov-Media-Toolkit/releases/tag/v$Version
ManifestType: defaultLocale
ManifestVersion: 1.9.0
"@

# --- version.yaml --------------------------------------------------------------
$versionManifest = @"
# Created using update-winget-manifest.ps1
# yaml-language-server: `$schema=https://aka.ms/winget-manifest.version.1.9.0.schema.json

PackageIdentifier: $Id
PackageVersion: $Version
DefaultLocale: en-US
ManifestType: version
ManifestVersion: 1.9.0
"@

$installerFile = Join-Path $dir "$Id.installer.yaml"
$localeFile    = Join-Path $dir "$Id.locale.en-US.yaml"
$versionFile   = Join-Path $dir "$Id.yaml"

[System.IO.File]::WriteAllText($installerFile, $installer, (New-Object System.Text.UTF8Encoding $false))
[System.IO.File]::WriteAllText($localeFile, $locale, (New-Object System.Text.UTF8Encoding $false))
[System.IO.File]::WriteAllText($versionFile, $versionManifest, (New-Object System.Text.UTF8Encoding $false))

Write-Host "==> Wrote:" -ForegroundColor Green
Write-Host "    $installerFile" -ForegroundColor Gray
Write-Host "    $localeFile" -ForegroundColor Gray
Write-Host "    $versionFile" -ForegroundColor Gray
Write-Host ""
Write-Host "Next: submit these files (or the whole packaging/winget/manifests tree) to" -ForegroundColor Yellow
Write-Host "the microsoft/winget-pkgs repository via a pull request." -ForegroundColor Yellow
