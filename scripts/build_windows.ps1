<#
Gera os executaveis e o instalador do Windows. Rode na raiz do projeto:  .\scripts\build_windows.ps1
Saida FORA da pasta do projeto, em ..\f4d-build\release (ou onde -OutDir apontar), para o projeto ficar sempre limpo:
f4d.exe (avulso), f4d-cli-X.Y.Z.zip, Formatador-X.Y.Z-portatil.zip, f4d-setup-X.Y.Z.exe e SHA256SUMS.txt.
Precisa de: .venv com ".[gui,build]" instalado. O instalador so e gerado se o Inno Setup 6 (ISCC.exe) existir.
Este arquivo e so ASCII de proposito (o PowerShell 5 le mal acentos sem BOM).
#>
param([string]$OutDir = "")
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not $OutDir) { $OutDir = Join-Path (Split-Path (Get-Location).Path -Parent) "f4d-build" }
$work = Join-Path $OutDir "work"      # arquivos intermediarios do PyInstaller
$rel = Join-Path $OutDir "release"    # o que se publica
$py = Join-Path (Get-Location) ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "Nao achei .venv. Crie com: py -m venv .venv ; .\.venv\Scripts\python -m pip install -e '.[gui,build]'" }

# PyInstaller escreve o progresso em stderr; no PowerShell 5 isso vira "erro" com $ErrorActionPreference=Stop.
# Por isso o stderr e lido como texto e so o codigo de saida decide se falhou.
function Run([string[]]$cmd) {
  $old = $ErrorActionPreference; $ErrorActionPreference = "Continue"
  try {
    & $cmd[0] $cmd[1..($cmd.Length - 1)] 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -notmatch "^\d+ INFO: " } | Out-Host
    $code = $LASTEXITCODE
  } finally { $ErrorActionPreference = $old }
  if ($code -ne 0) { throw "Falhou (codigo $code): $($cmd -join ' ')" }
}

$version = & $py -c "import sys; sys.path.insert(0, 'src'); import formatador; print(formatador.__version__)"
Write-Host "== Versao $version"
Remove-Item $work, $rel -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory $work -Force | Out-Null
New-Item -ItemType Directory $rel -Force | Out-Null

# O PyInstaller le --icon a partir da pasta do .spec, entao o caminho tem que ser absoluto.
$icon = Join-Path (Get-Location).Path "packaging\icon\f4d.ico"
$cliCommon = @("-m", "PyInstaller", "packaging\cli_entry.py", "--name", "f4d", "--console", "--noconfirm", "--clean",
  "--paths", "src", "--icon", $icon, "--exclude-module", "PySide6", "--exclude-module", "tkinter", "--exclude-module", "pytest")

Write-Host "== CLI avulsa (1 arquivo)"
Run (@($py) + $cliCommon + @("--onefile", "--distpath", "$work\dist\cli", "--workpath", "$work\build\cli", "--specpath", "$work\build\cli"))
Write-Host "== CLI em pasta (parte rapida do instalador)"
Run (@($py) + $cliCommon + @("--onedir", "--distpath", "$work\dist\cli-dir", "--workpath", "$work\build\cli-dir", "--specpath", "$work\build\cli-dir"))
Write-Host "== Aplicativo com janela"
Run @($py, "-m", "PyInstaller", "packaging\gui.spec", "--noconfirm", "--clean", "--distpath", "$work\dist\gui", "--workpath", "$work\build\gui")

Copy-Item "$work\dist\cli\f4d.exe" "$rel\f4d.exe"
Compress-Archive -Path "$work\dist\cli-dir\f4d\*" -DestinationPath "$rel\f4d-cli-$version.zip" -Force
Compress-Archive -Path "$work\dist\gui\Formatador\*" -DestinationPath "$rel\Formatador-$version-portatil.zip" -Force

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") |
  Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
  Write-Host "== Instalador"
  Run @($iscc, "/Qp", "/DAppVersion=$version", "/DDistDir=$work\dist", "/DOutDir=$rel", "packaging\installer.iss")
} else {
  Write-Warning "Inno Setup 6 nao encontrado: o instalador NAO foi gerado (o resto sim)."
}

Get-ChildItem $rel -File | Where-Object { $_.Name -ne "SHA256SUMS.txt" } | ForEach-Object {
  "{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.Name
} | Set-Content "$rel\SHA256SUMS.txt" -Encoding ascii
Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue  # intermediarios: nao ficam ocupando disco
Write-Host "== Pronto em $rel"
Get-ChildItem $rel -File | Select-Object Name, @{n = "MB"; e = { [math]::Round($_.Length / 1MB, 1) } } | Format-Table -AutoSize
