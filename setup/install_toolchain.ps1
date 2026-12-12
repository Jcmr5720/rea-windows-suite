[CmdletBinding(SupportsShouldProcess=$true)]
param(
    [switch]$InstallJdk,
    [switch]$InstallGhidra,
    [string]$ToolRoot = (Join-Path $env:LOCALAPPDATA 'REA-Windows-Suite\toolchains')
)
$ErrorActionPreference = 'Stop'
$jdkId = 'EclipseAdoptium.Temurin.25.JDK'
$ghidraVersion = '12.2'
$ghidraTag = 'Ghidra_12.2_build'
$archiveName = 'ghidra_12.2_PUBLIC_20261016.zip'
$archiveSha256 = '2c2cd776db3c1f6a097ba418922378ac3649cadd5e844a6f5f088ae628a7be67'

function Find-Jdk25 {
    $candidates = @()
    if ($env:JAVA_HOME) { $candidates += $env:JAVA_HOME }
    $candidates += Get-ChildItem -Path @((Join-Path $env:ProgramFiles 'Eclipse Adoptium'), (Join-Path $env:ProgramFiles 'Amazon Corretto')) -Directory -ErrorAction SilentlyContinue | ForEach-Object FullName
    foreach ($candidateHome in ($candidates | Select-Object -Unique)) {
        $java = Join-Path $candidateHome 'bin\java.exe'
        if (-not (Test-Path -LiteralPath $java -PathType Leaf)) { continue }
        $releaseFile = Join-Path $candidateHome 'release'
        $compiler = Join-Path $candidateHome 'bin\javac.exe'
        if ((Test-Path -LiteralPath $releaseFile -PathType Leaf) -and
            (Test-Path -LiteralPath $compiler -PathType Leaf) -and
            (Select-String -LiteralPath $releaseFile -Pattern '^JAVA_VERSION="25(?:[.+-]|")' -Quiet)) {
            return (Resolve-Path -LiteralPath $candidateHome).Path
        }
    }
    return $null
}

if ($InstallJdk -and -not (Find-Jdk25)) {
    $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $winget) { throw 'Instala App Installer (winget) o usa el instalador oficial de Eclipse Temurin.' }
    if ($PSCmdlet.ShouldProcess($jdkId, 'Instalar JDK 25 con winget')) {
        & $winget.Source install --id $jdkId --exact --accept-source-agreements --accept-package-agreements
        if ($LASTEXITCODE -ne 0) { throw 'winget no pudo instalar Eclipse Temurin JDK 25.' }
    }
}
if ($InstallJdk -and -not (Find-Jdk25) -and -not $WhatIfPreference) { throw 'No se detectó JDK 25 después de instalarlo; abre una terminal nueva y ejecuta el doctor.' }

if ($InstallGhidra) {
    $jdk = Find-Jdk25
    if (-not $jdk) { throw 'Ghidra 12.2 necesita un JDK 25 x64. Ejecuta con -InstallJdk o instala uno manualmente.' }
    $root = [IO.Path]::GetFullPath($ToolRoot)
    $destination = Join-Path $root 'ghidra_12.2_PUBLIC'
    if (Test-Path -LiteralPath $destination) { throw 'El destino de Ghidra ya existe; no se sobrescribe.' }
    $stage = Join-Path $root ('.ghidra-stage-' + [guid]::NewGuid().ToString('N'))
    $rootPrefix = $root.TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
    if (-not $stage.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase)) { throw 'El staging queda fuera del destino seleccionado.' }
    $archive = Join-Path $stage $archiveName
    try {
        $uri = "https://github.com/NationalSecurityAgency/ghidra/releases/download/$ghidraTag/$archiveName"
        if ($PSCmdlet.ShouldProcess($destination, "Descargar e instalar Ghidra $ghidraVersion")) {
            New-Item -ItemType Directory -Force -Path $root | Out-Null
            New-Item -ItemType Directory -Path $stage | Out-Null
            Invoke-WebRequest -Uri $uri -OutFile $archive
            $actual = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
            if ($actual -ne $archiveSha256) { throw 'El SHA-256 de Ghidra no coincide con la publicación oficial.' }
            Expand-Archive -LiteralPath $archive -DestinationPath $stage
            $extracted = Join-Path $stage 'ghidra_12.2_PUBLIC'
            if (-not (Test-Path -LiteralPath (Join-Path $extracted 'ghidraRun.bat') -PathType Leaf)) { throw 'El archivo no contiene una instalación reconocible de Ghidra.' }
            Move-Item -LiteralPath $extracted -Destination $destination
        }
    }
    finally { if (Test-Path -LiteralPath $stage -PathType Container) { Remove-Item -LiteralPath $stage -Recurse -Force } }
    Write-Output "GHIDRA_INSTALL_DIR=$destination"
    Write-Output 'El configurador MCP debe recibir JAVA_HOME del JDK detectado; los procesos existentes no cambian.'
}
if (-not $InstallJdk -and -not $InstallGhidra) { Write-Output 'Usa -InstallJdk y/o -InstallGhidra para aplicar una instalación explícita.' }
