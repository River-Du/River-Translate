<#
.SYNOPSIS
    在主进程退出后应用已校验的 Windows 目录版更新。
.DESCRIPTION
    收到安装许可后替换 EXE 和 _internal，启动新版并等待其确认。新版提前退出时尝试恢复旧文件。
.PARAMETER ParentProcessId
    发起更新的应用进程 ID。助手等待它退出，再替换文件。
#>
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
$child = $null

# 文件仍被 Windows 短暂占用时稍后再试。其他错误立即交给回滚流程。
function Move-Runtime($source, $destination) {
    for ($attempt = 0; ; $attempt++) {
        try {
            [IO.Directory]::Move($source, $destination)
            return
        } catch {
            $code = $_.Exception.GetBaseException().HResult -band 0xffff
            if ($code -notin 5, 32 -or $attempt -ge 20) { throw }
            Start-Sleep -Milliseconds 500
        }
    }
}

[IO.File]::WriteAllText((Join-Path $stage 'helper-ready'), '')
try {
    if ([Console]::ReadLine() -ne 'INSTALL') {
        $cleanup = $true
        return
    }
    $parent = Get-Process -Id $ParentProcessId -ErrorAction SilentlyContinue
    if ($parent -and !$parent.WaitForExit(60000)) { throw '当前程序仍在运行，请关闭后重试。' }
    if (Get-Process -Name 'River Translate' -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe }) {
        throw '请先关闭同一安装目录下的其他 River Translate 窗口。'
    }
    [IO.File]::Move($exe, $oldExe)
    Move-Runtime $runtime $oldRuntime
    Move-Runtime $newRuntime $runtime
    [IO.File]::Move($newExe, $exe)
    $env:PYINSTALLER_RESET_ENVIRONMENT = '1'
    $env:RIVER_TRANSLATE_UPDATE_STARTUP = '1'
    # 将安装路径按字面值交给 Windows，保留目录名中的方括号。
    $startInfo = New-Object Diagnostics.ProcessStartInfo -ArgumentList $exe
    $startInfo.WorkingDirectory = $install
    $startInfo.UseShellExecute = $false
    $child = [Diagnostics.Process]::Start($startInfo)
    $started = Join-Path $stage "started-$($child.Id)"
    $timer = [Diagnostics.Stopwatch]::StartNew()
    while (![IO.File]::Exists($started)) {
        if ($child.HasExited) { throw '新版在主窗口初始化完成前退出。' }
        if ($timer.Elapsed.TotalSeconds -ge 60) { throw '等待新版确认启动已超时。' }
        Start-Sleep -Milliseconds 200
    }
    $cleanup = $true
} catch {
    $message = $_.Exception.Message
    try {
        if ($child -and !$child.HasExited) { throw '新版进程仍在运行，已保留备份。' }
        if ([IO.File]::Exists($oldExe)) {
            if ([IO.File]::Exists($exe)) { [IO.File]::Move($exe, $newExe) }
            if ([IO.Directory]::Exists($oldRuntime)) {
                if ([IO.Directory]::Exists($runtime)) { Move-Runtime $runtime $newRuntime }
                Move-Runtime $oldRuntime $runtime
            }
            [IO.File]::Move($oldExe, $exe)
            $message += "`n已恢复旧版，可重新打开 River Translate。"
        }
        $cleanup = $true
    } catch {
        $message += "`n备份目录：$stage`n" + $_.Exception.Message
    }
    Add-Type -AssemblyName System.Windows.Forms
    [void][Windows.Forms.MessageBox]::Show($message, 'River Translate 更新失败')
} finally {
    if ($cleanup) { Remove-Item -LiteralPath $stage -Recurse -Force }
}
