param([switch]$Simulation)
$ErrorActionPreference = 'Stop'

# Mise a jour d'un Pico deja equipe des bibliotheques CircuitPython.
$files = @(
    'lib\wumons\__init__.py', 'available_musics.py', 'servo.py',
    'settings.toml', 'settings.py', 'utils.py', 'intelligence.py', 'code.py'
)
$hashes = @{}
foreach ($file in $files) {
    $source = Join-Path $PSScriptRoot $file
    $hashes[$file] = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash
}

if ($Simulation) {
    $target = Join-Path ([IO.Path]::GetTempPath()) ('ralf-test-' + [guid]::NewGuid())
    [IO.Directory]::CreateDirectory((Join-Path $target 'lib\wumons')) | Out-Null
    Write-Host "Simulation sans Pico dans $target"
} else {
    $picos = @(foreach ($drive in [IO.DriveInfo]::GetDrives()) {
        if (-not $drive.IsReady -or $drive.VolumeLabel -ne 'CIRCUITPY') { continue }
        $boot = Join-Path $drive.Name 'boot_out.txt'
        if ((Test-Path -LiteralPath $boot) -and
            (Select-String -LiteralPath $boot -Pattern '^Board ID:raspberry_pi_pico\s*$' -Quiet)) {
            $drive.Name
        }
    })
    if ($picos.Count -ne 1) { throw 'Connecter un seul Raspberry Pi Pico CIRCUITPY. Aucune copie effectuee.' }
    $target = $picos[0]
    if (-not (Test-Path -LiteralPath (Join-Path $target 'lib\wumons\motor.py') -PathType Leaf)) {
        throw 'Installer les bibliotheques sur le Pico avant la mise a jour.'
    }
}

# Copier le point d'entree en dernier. Ne pas effacer les autres fichiers.
foreach ($file in $files) {
    $destination = Join-Path $target $file
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $file) -Destination $destination -Force
    if ((Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash -ne $hashes[$file]) {
        throw "Echec de verification : $file"
    }
    Write-Host "OK $file"
}
Write-Host "Classic : $($files.Count) fichiers verifies sur $target"
