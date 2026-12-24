param(
    [string]$PythonVersion = "3.13.2",
    [switch]$SkipFrontendBuild
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$OutRoot = Join-Path $Root "dist_installer"
$Stage = Join-Path $OutRoot "TerraPlanSOP"
$PyDir = Join-Path $Stage "python"
$CacheDir = Join-Path $OutRoot "_cache"

New-Item -ItemType Directory -Force -Path $CacheDir | Out-Null

if (-not $SkipFrontendBuild) {
    Write-Host "[1/5] Compilando frontend Angular..." -ForegroundColor Cyan
    Push-Location (Join-Path $Root "frontend-angular")
    npx ng build --configuration production
    if ($LASTEXITCODE -ne 0) { throw "Fallo ng build" }
    Pop-Location
}

if (Test-Path $Stage) {
    Write-Host "[2/5] Limpiando staging anterior..." -ForegroundColor Cyan
    Remove-Item -Recurse -Force $Stage
}
New-Item -ItemType Directory -Force -Path $PyDir | Out-Null

$EmbedZipName = "python-$PythonVersion-embed-amd64.zip"
$EmbedZipPath = Join-Path $CacheDir $EmbedZipName
if (-not (Test-Path $EmbedZipPath)) {
    $EmbedUrl = "https://www.python.org/ftp/python/$PythonVersion/$EmbedZipName"
    Write-Host "[3/5] Descargando Python Embeddable $PythonVersion..." -ForegroundColor Cyan
    Invoke-WebRequest -Uri $EmbedUrl -OutFile $EmbedZipPath
}

Write-Host "[3/5] Extrayendo Python Embeddable e instalando dependencias..." -ForegroundColor Cyan
Expand-Archive -Path $EmbedZipPath -DestinationPath $PyDir -Force

# Habilitar import site y Lib\site-packages en ._pth
$PthFile = Get-ChildItem -Path $PyDir -Filter "python*._pth" | Select-Object -First 1
if ($PthFile) {
    $PthContent = Get-Content $PthFile.FullName
    $PthContent = $PthContent -replace '^#\s*import site', 'import site'
    if ($PthContent -notcontains "..") { $PthContent += ".." }
    Set-Content -Path $PthFile.FullName -Value $PthContent -Encoding ASCII
}

$GetPipPath = Join-Path $CacheDir "get-pip.py"
if (-not (Test-Path $GetPipPath)) {
    Invoke-WebRequest -Uri "https://bootstrap.pypa.io/get-pip.py" -OutFile $GetPipPath
}

$PyExe = Join-Path $PyDir "python.exe"
& $PyExe $GetPipPath --no-warn-script-location
if ($LASTEXITCODE -ne 0) { throw "Fallo instalando pip en Python Embeddable" }

& $PyExe -m pip install --no-cache-dir --no-warn-script-location -r (Join-Path $Root "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "Fallo instalando requirements.txt" }

Write-Host "[4/5] Copiando aplicacion, datos semilla y frontend compilado..." -ForegroundColor Cyan
Copy-Item -Recurse -Force (Join-Path $Root "api") (Join-Path $Stage "api")
Copy-Item -Recurse -Force (Join-Path $Root "app") (Join-Path $Stage "app")

New-Item -ItemType Directory -Force -Path (Join-Path $Stage "scripts") | Out-Null
Copy-Item -Force (Join-Path $Root "scripts\terraplan_launcher.py") (Join-Path $Stage "scripts\terraplan_launcher.py")

New-Item -ItemType Directory -Force -Path (Join-Path $Stage "data") | Out-Null
$SeedDb = Join-Path $Root "data\planeacion.db"
if (Test-Path $SeedDb) { Copy-Item -Force $SeedDb (Join-Path $Stage "data\planeacion.db") }
$BrandLogo = Join-Path $Root "data\brand_logo.jpg"
if (Test-Path $BrandLogo) { Copy-Item -Force $BrandLogo (Join-Path $Stage "data\brand_logo.jpg") }
$SeedsDir = Join-Path $Root "data\seeds"
if (Test-Path $SeedsDir) { Copy-Item -Recurse -Force $SeedsDir (Join-Path $Stage "data\seeds") }

$DistBrowser = Join-Path $Root "frontend-angular\dist\frontend-angular\browser"
$TargetDist = Join-Path $Stage "frontend-angular\dist\frontend-angular\browser"
New-Item -ItemType Directory -Force -Path $TargetDist | Out-Null
Copy-Item -Recurse -Force (Join-Path $DistBrowser "*") $TargetDist

# Limpiar caches __pycache__ y compilar api/ + app/ a bytecode (.pyc) eliminando los .py fuente
Get-ChildItem -Path $Stage -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "[4/5] Compilando backend a bytecode (.pyc) y eliminando archivos .py fuente..." -ForegroundColor Cyan
& $PyExe -m compileall -b -q (Join-Path $Stage "api") (Join-Path $Stage "app")
if ($LASTEXITCODE -ne 0) { throw "Fallo compilando backend a bytecode (.pyc)" }
Get-ChildItem -Path (Join-Path $Stage "api"), (Join-Path $Stage "app") -Recurse -Filter "*.py" | Remove-Item -Force
Get-ChildItem -Path $Stage -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

& $PyExe -c "import sys; sys.path.insert(0, r'$Stage'); import api.main; print('BYTECODE_IMPORT_OK')"
if ($LASTEXITCODE -ne 0) { throw "Fallo verificando importacion de bytecode .pyc" }

# Lanzadores silenciosos (.vbs para evitar ventana negra de consola)
$VbsStart = @'
Set WshShell = CreateObject("WScript.Shell")
BaseDir = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
WshShell.Run """" & BaseDir & "\python\pythonw.exe"" """ & BaseDir & "\scripts\terraplan_launcher.py""", 0, False
'@
Set-Content -Path (Join-Path $Stage "TerraPlan.vbs") -Value $VbsStart -Encoding ASCII

$VbsStop = @'
Set WshShell = CreateObject("WScript.Shell")
BaseDir = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
WshShell.Run """" & BaseDir & "\python\pythonw.exe"" """ & BaseDir & "\scripts\terraplan_launcher.py"" --stop", 0, False
'@
Set-Content -Path (Join-Path $Stage "Detener_TerraPlan.vbs") -Value $VbsStop -Encoding ASCII

Write-Host "[5/5] Paquete portable listo en: $Stage" -ForegroundColor Green

$IsccCandidates = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles}\Inno Setup 6\ISCC.exe",
    "${env:LOCALAPPDATA}\Programs\Inno Setup 6\ISCC.exe"
)
$Iscc = $IsccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($Iscc) {
    Write-Host "[Inno Setup] Compilando TerraPlan_Setup.exe..." -ForegroundColor Cyan
    & $Iscc (Join-Path $PSScriptRoot "terraplan_setup.iss")
    if ($LASTEXITCODE -ne 0) { throw "Fallo ISCC.exe" }
    Write-Host "Instalador generado en: $OutRoot\TerraPlan_Setup.exe" -ForegroundColor Green
} else {
    Write-Host "Nota: Inno Setup 6 no detectado. Instala Inno Setup 6 y ejecuta ISCC sobre scripts\terraplan_setup.iss para generar TerraPlan_Setup.exe." -ForegroundColor Yellow
}
