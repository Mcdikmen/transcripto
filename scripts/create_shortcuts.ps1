# Creates "Transcripto" shortcuts on the desktop and in the Start menu.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$target = Join-Path $root '.venv\Scripts\pythonw.exe'
$script = Join-Path $root 'run.pyw'
$icon = Join-Path $root 'transcripto\assets\icon.ico'

$shell = New-Object -ComObject WScript.Shell
$places = @(
    [Environment]::GetFolderPath('Desktop'),
    [Environment]::GetFolderPath('Programs')
)
foreach ($dir in $places) {
    $lnk = $shell.CreateShortcut((Join-Path $dir 'Transcripto.lnk'))
    $lnk.TargetPath = $target
    $lnk.Arguments = '"' + $script + '"'
    $lnk.WorkingDirectory = $root
    if (Test-Path $icon) { $lnk.IconLocation = $icon }
    $lnk.Description = 'Record meetings and transcribe them locally'
    $lnk.Save()
    Write-Host "Shortcut created: $dir\Transcripto.lnk"
}
