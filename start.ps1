# 自动化安全评估系统 一键启动脚本
# 用法: .\start.ps1

$ErrorActionPreference = "Stop"
if (!$env:UV_CACHE_DIR) { $env:UV_CACHE_DIR = Join-Path $PSScriptRoot ".uv-cache" }

function Write-Step($msg) { Write-Host "`n>> $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "   OK: $msg" -ForegroundColor Green }
function Write-Fail($msg) { Write-Host "   FAIL: $msg" -ForegroundColor Red }

function Stop-ProcessTree($processId) {
    Get-CimInstance Win32_Process -Filter "ParentProcessId = $processId" -ErrorAction SilentlyContinue |
        ForEach-Object { Stop-ProcessTree $_.ProcessId }
    Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
}

function Stop-ChildProcesses {
    if ($script:backendProc -and !$script:backendProc.HasExited) {
        Stop-ProcessTree $script:backendProc.Id
    }
    if ($script:frontendProc -and !$script:frontendProc.HasExited) {
        Stop-ProcessTree $script:frontendProc.Id
    }
}

function Stop-WithError($msg) {
    Write-Fail $msg
    Stop-ChildProcesses
    exit 1
}

function Assert-PortAvailable($port, $serviceName) {
    $listener = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if (!$listener) { return }

    $owner = Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue
    $processName = if ($owner) { $owner.ProcessName } else { "unknown" }
    Stop-WithError "$serviceName 端口 $port 已被占用（PID $($listener.OwningProcess), 进程 $processName）。请先停止该进程，或确认已有服务可直接使用。"
}

# ── 工具检查 ──
Write-Step "检查运行环境"

$missing = @()

try { $nodeVer = node --version 2>&1 } catch { $missing += "node" }
try { $npmVer = npm --version 2>&1 } catch { $missing += "npm" }
try { $uvVer = uv --version 2>&1 } catch { $missing += "uv" }

if ($missing.Count -gt 0) {
    Write-Fail "缺少: $($missing -join ', ')"
    Write-Host "请先安装上述工具后重试。"
    exit 1
}

Write-Ok "Node $nodeVer, npm $npmVer, uv $uvVer"

Write-Step "检查服务端口"
Assert-PortAvailable 8000 "后端"
Assert-PortAvailable 5173 "前端"
Write-Ok "端口 8000 和 5173 可用"

# ── 根目录环境变量 ──
$envFile = Join-Path $PSScriptRoot ".env"
if (Test-Path -LiteralPath $envFile) {
    foreach ($line in Get-Content -LiteralPath $envFile) {
        $trimmed = $line.Trim()
        if (!$trimmed -or $trimmed.StartsWith("#")) { continue }
        $parts = $trimmed.Split("=", 2)
        if ($parts.Count -eq 2) {
            [Environment]::SetEnvironmentVariable($parts[0].Trim(), $parts[1].Trim(), "Process")
        }
    }
    Write-Ok "已加载根目录 .env"
}

# ── 后端依赖同步 ──
Write-Step "准备 uv 管理的 Python 3.12"
cmd.exe /d /c "uv python install 3.12 2>&1"
$uvInstallExitCode = $LASTEXITCODE
if ($uvInstallExitCode -ne 0) { Stop-WithError "uv 安装 Python 3.12 失败" }
Write-Ok "uv Python 3.12 就绪"

Write-Step "同步后端依赖 (uv sync)"
Push-Location "$PSScriptRoot\backend"
cmd.exe /d /c "uv sync --python 3.12 --managed-python --group test 2>&1"
$uvSyncExitCode = $LASTEXITCODE
if ($uvSyncExitCode -ne 0) { Pop-Location; Stop-WithError "uv sync 失败（需要 Python 3.12）" }
Write-Ok "后端依赖就绪"
Pop-Location

# ── 后端启动 ──
Write-Step "启动后端 (uvicorn 127.0.0.1:8000)"
$env:APP_SECRET_KEY = if ($env:APP_SECRET_KEY) { $env:APP_SECRET_KEY } else { "dev-secret-change-me" }
$backendProc = Start-Process -FilePath "uv" -ArgumentList "run","uvicorn","app.main:app","--host","127.0.0.1","--port","8000" -WorkingDirectory "$PSScriptRoot\backend" -PassThru -NoNewWindow
Start-Sleep -Seconds 3
if ($backendProc.HasExited) { Stop-WithError "后端进程启动失败（退出码 $($backendProc.ExitCode)）" }
Write-Ok "后端 PID: $($backendProc.Id)"

# ── 后端健康检查 ──
Write-Step "健康检查 /api/health"
try {
    $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 5
    if ($resp.status -eq "ok") { Write-Ok "健康检查通过" } else { Stop-WithError "健康检查响应异常" }
} catch {
    Stop-WithError "健康检查失败: $_"
}

# ── 首次初始化演示账号 ──
Write-Step "初始化演示账号"
try {
    $initResp = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/system/init" -TimeoutSec 10
    if ($initResp.admin_created) {
        Write-Ok "已创建 admin 和 demo 演示账号"
    } else {
        Write-Ok "演示账号已存在"
    }
} catch {
    Stop-WithError "演示账号初始化失败: $_"
}

# ── 前端依赖安装 ──
Write-Step "安装前端依赖 (npm install)"
Push-Location "$PSScriptRoot\frontend"
cmd.exe /d /c "npm install >nul 2>&1"
$npmInstallExitCode = $LASTEXITCODE
if ($npmInstallExitCode -ne 0) { Pop-Location; Stop-WithError "npm install 失败" }
Write-Ok "前端依赖就绪"
Pop-Location

# ── 前端启动 ──
Write-Step "启动前端 (Vite dev server 127.0.0.1:5173)"
$npmCommand = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (!$npmCommand) { $npmCommand = (Get-Command npm -ErrorAction Stop).Source }
$frontendProc = Start-Process -FilePath $npmCommand -ArgumentList "run","dev","--","--host","127.0.0.1" -WorkingDirectory "$PSScriptRoot\frontend" -PassThru -NoNewWindow
Start-Sleep -Seconds 3
if ($frontendProc.HasExited) { Stop-WithError "前端进程启动失败（退出码 $($frontendProc.ExitCode)）" }
Write-Ok "前端 PID: $($frontendProc.Id)"

Write-Host "`n========================================" -ForegroundColor Green
Write-Host " 系统已启动" -ForegroundColor Green
Write-Host " 后端: http://127.0.0.1:8000" -ForegroundColor Cyan
Write-Host " 前端: http://127.0.0.1:5173" -ForegroundColor Cyan
Write-Host "========================================`n" -ForegroundColor Green

Write-Host "演示账号:" -ForegroundColor Yellow
Write-Host "  管理员: admin / Admin@123" -ForegroundColor White
Write-Host "  普通用户: demo / Demo@123" -ForegroundColor White

Write-Host "`n创建示例项目ZIP:" -ForegroundColor Yellow
Write-Host "  .\scripts\create_sample_zip.ps1" -ForegroundColor White

Write-Host "`n按 Ctrl+C 停止所有进程。" -ForegroundColor Gray

# 捕获退出信号时清理
$cleanup = {
    Write-Host "`n正在停止进程..."
    Stop-ChildProcesses
    Write-Host "已停止。"
}

# Windows: 等待 Ctrl+C
try {
    while ($true) { Start-Sleep -Seconds 1 }
} finally {
    & $cleanup
}
