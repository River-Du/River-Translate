param([Parameter(Mandatory)][int]$ParentProcessId)

$ErrorActionPreference = 'Stop'
$stage = [IO.Path]::GetFullPath($PSScriptRoot)
if ([IO.Path]::GetFileName($stage) -ne '.river-update') { throw 'Invalid update directory' }
$install = [IO.Path]::GetDirectoryName($stage)
$exeName = 'River Translate.exe'
$exe = Join-Path $install $exeName
$runtime = Join-Path $install '_internal'
$oldExe = Join-Path $stage 'previous.exe'
$oldRuntime = Join-Path $stage 'previous-runtime'
$newExe = Join-Path $stage $exeName
$newRuntime = Join-Path $stage '_internal'
$cleanup = $false
try {
    $parent = Get-Process -Id $ParentProcessId -ErrorAction SilentlyContinue
    if ($parent -and !$parent.WaitForExit(60000)) { throw 'The running application did not close.' }
    if (Get-Process -Name 'River Translate' -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe }) {
        throw 'Close the other River Translate windows before updating.'
    }
    [IO.File]::Move($exe, $oldExe)
    [IO.Directory]::Move($runtime, $oldRuntime)
    [IO.Directory]::Move($newRuntime, $runtime)
    [IO.File]::Move($newExe, $exe)
    $env:PYINSTALLER_RESET_ENVIRONMENT = '1'
    Start-Process -FilePath $exe -WorkingDirectory $install
    $cleanup = $true
} catch {
    $message = $_.Exception.Message
    try {
        if ([IO.File]::Exists($oldExe)) {
            if ([IO.File]::Exists($exe)) { [IO.File]::Move($exe, $newExe) }
            if ([IO.Directory]::Exists($oldRuntime)) {
                if ([IO.Directory]::Exists($runtime)) { [IO.Directory]::Move($runtime, $newRuntime) }
                [IO.Directory]::Move($oldRuntime, $runtime)
            }
            [IO.File]::Move($oldExe, $exe)
        }
        $cleanup = $true
    } catch {
        $message += "`nRecovery files: $stage`n" + $_.Exception.Message
    }
    Add-Type -AssemblyName System.Windows.Forms
    [void][Windows.Forms.MessageBox]::Show($message, 'River Translate - Update failed')
} finally {
    if ($cleanup) { Remove-Item -LiteralPath $stage -Recurse -Force }
}
