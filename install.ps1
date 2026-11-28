# agy-tools Windows installer: command-line tools + agy hooks.
#
#   powershell -ExecutionPolicy Bypass -File install.ps1            # tools + hooks
#   powershell -ExecutionPolicy Bypass -File install.ps1 -NoHook    # tools only
#
# Copies the Python core to %LOCALAPPDATA%\agy-tools\app, writes .cmd launchers
# (agy-auto, agyq, agy-use, agy-who, agy-core) to %LOCALAPPDATA%\agy-tools\bin and
# puts that folder on the user PATH. Re-run after pulling changes.
param(
    [switch]$NoHook
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $MyInvocation.MyCommand.Path
$binDir = Join-Path $env:LOCALAPPDATA "agy-tools\bin"

function Find-Python {
    # Explicit argument lists: a one-element array returned from `if` unrolls to a
    # string in PowerShell 5.1, and splatting it would drop "-c".
    $probe = "import sys; print(sys.executable if sys.version_info >= (3, 10) else '')"
    foreach ($candidate in @("python", "py")) {
        $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
        if (-not $cmd) { continue }
        $previous = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            if ($candidate -eq "py") {
                $exe = & $cmd.Source -3 -c $probe 2>$null
            } else {
                $exe = & $cmd.Source -c $probe 2>$null
            }
        } finally {
            $ErrorActionPreference = $previous
        }
        if ($LASTEXITCODE -eq 0 -and $exe) { return ([string]$exe).Trim() }
    }
    return $null
}

$python = Find-Python
if (-not $python) {
    Write-Error "需要 Python 3.10 或更高版本（https://www.python.org/downloads/windows/）"
}
Write-Host "Python: $python"

$agy = Join-Path $env:LOCALAPPDATA "agy\bin\agy.exe"
if (-not (Test-Path $agy) -and -not (Get-Command agy -ErrorAction SilentlyContinue)) {
    Write-Warning "没有找到官方 agy CLI（$agy）。先安装 agy，再运行 agy-auto。"
}

Push-Location $repo
try {
    $installArgs = @("-m", "agylib.install")
    if (-not $NoHook) { $installArgs += "--with-hook" }
    & $python @installArgs
    if ($LASTEXITCODE -ne 0) { throw "安装失败（exit $LASTEXITCODE）" }
} finally {
    Pop-Location
}

$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$entries = @($userPath -split ";" | Where-Object { $_ })
if ($entries -notcontains $binDir) {
    [Environment]::SetEnvironmentVariable("Path", (($entries + $binDir) -join ";"), "User")
    Write-Host "已把 $binDir 加入用户 PATH（新开的终端生效）"
}

Write-Host ""
Write-Host "完成。新开一个终端后可用："
Write-Host "  agy-auto            受监管地启动 agy（额度用尽自动换号续接）"
Write-Host "  agyq                查看所有账号额度"
Write-Host "  agy-use <email>     手动切换账号      agy-who   查看当前账号"
Write-Host "  agy-auto --status   查看哪些会话受监管"
