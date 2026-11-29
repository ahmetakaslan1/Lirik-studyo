<#
.SYNOPSIS
    Lirik Stüdyo için tek tıkla bağımsız Windows kurulum dosyası (`installer/output/LirikStudyo_Kurulum.exe`) üretir.
#>
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    throw "Sanal ortam bulunamadı: $Py"
}

$Iscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $Iscc)) {
    throw "Inno Setup 6 bulunamadı: $Iscc"
}

$BinStage = Join-Path $Root "installer\staging\bin"
New-Item -ItemType Directory -Force -Path $BinStage | Out-Null

# FFmpeg ve ffprobe gerçek ikili dosyalarını çözümleyip staging klasörüne kopyala (WinGet sembolik linkleri yerine gerçek exe)
$BinPathsJson = & $Py -c "import json, shutil, pathlib; print(json.dumps([str(pathlib.Path(shutil.which(x)).resolve()) for x in ('ffmpeg', 'ffprobe')]))"
$BinPaths = $BinPathsJson | ConvertFrom-Json
foreach ($bp in $BinPaths) {
    if (-not (Test-Path $bp)) {
        throw "FFmpeg/ffprobe gerçek dosyası bulunamadı: $bp"
    }
    Copy-Item -Force -Path $bp -Destination $BinStage
}

Write-Host "[1/2] PyInstaller ile LirikStudyo paketi derleniyor..."
& $Py -m PyInstaller --noconfirm --clean (Join-Path $Root "installer\lirik_studyo.spec")
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller başarısız oldu ($LASTEXITCODE)"
}

Write-Host "[2/2] Inno Setup ile LirikStudyo_Kurulum.exe oluşturuluyor..."
& $Iscc (Join-Path $Root "installer\lirik_studyo.iss")
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup derlemesi başarısız oldu ($LASTEXITCODE)"
}

$OutExe = Join-Path $Root "installer\output\LirikStudyo_Kurulum.exe"
Write-Host "TAMAM: Kurulum dosyası hazır -> $OutExe"
