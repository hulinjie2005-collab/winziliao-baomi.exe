param([string]$Python = "")

$ErrorActionPreference = "Stop"

if (-not $Python) {
  $venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
  $Python = if (Test-Path -LiteralPath $venvPython -PathType Leaf) { $venvPython } else { "python" }
}
$script = Join-Path $PSScriptRoot "xiaohu_vault.py"
$name = -join @("H", [char]0x4FDD, [char]0x9669, [char]0x67DC)
$releaseName = -join @([char]0x53D1, [char]0x5E03, [char]0x7248)
$release = Join-Path $PSScriptRoot $releaseName
$artifacts = Join-Path ([IO.Path]::GetTempPath()) ("hvault-build-" + [guid]::NewGuid().ToString("N"))
$null = New-Item -ItemType Directory -Path $artifacts
$icon = Join-Path $artifacts "vault.ico"
$dist = Join-Path $artifacts "dist"
Push-Location -LiteralPath $PSScriptRoot
try {
  & $python -c "import sys; from xiaohu_vault import vault_emblem; vault_emblem(256,'dark').save(sys.argv[1],format='ICO')" $icon
  if ($LASTEXITCODE -ne 0) { throw "Could not generate application icon" }
  & $python -m PyInstaller --noconfirm --onefile --windowed --name $name --icon $icon --version-file (Join-Path $PSScriptRoot "windows-version.txt") --distpath $dist --workpath (Join-Path $artifacts "work") --specpath $artifacts $script
  if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }
  $null = New-Item -ItemType Directory -Path $release -Force
  $releaseExe = Join-Path $release ($name + ".exe")
  Copy-Item -LiteralPath (Join-Path $dist ($name + ".exe")) -Destination $releaseExe -Force -ErrorAction Stop
} finally {
  Pop-Location
  $tempRoot = (Resolve-Path -LiteralPath ([IO.Path]::GetTempPath())).Path.TrimEnd('\')
  $target = (Resolve-Path -LiteralPath $artifacts).Path
  if ((Split-Path -Parent $target) -eq $tempRoot -and (Split-Path -Leaf $target) -match '^hvault-build-[0-9a-f]{32}$') {
    Remove-Item -LiteralPath $target -Recurse -Force
  }
}

Write-Host ("Build finished: " + $releaseExe)
