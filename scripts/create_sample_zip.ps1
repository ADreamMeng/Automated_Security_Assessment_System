# 生成示例项目ZIP文件
# 用法: .\scripts\create_sample_zip.ps1

$ErrorActionPreference = "Stop"

$sampleDir = Join-Path $PSScriptRoot "..\sample_project"
$outputZip = Join-Path $PSScriptRoot "..\sample_project.zip"

# 检查示例项目目录
if (!(Test-Path -LiteralPath $sampleDir)) {
    Write-Host "错误: 示例项目目录不存在: $sampleDir" -ForegroundColor Red
    exit 1
}

# 删除旧的ZIP文件
if (Test-Path -LiteralPath $outputZip) {
    Remove-Item -LiteralPath $outputZip -Force
}

Write-Host "正在创建示例项目ZIP..." -ForegroundColor Cyan

# 使用Compress-Archive创建ZIP
try {
    Compress-Archive -Path "$sampleDir\*" -DestinationPath $outputZip -Force
    Write-Host "ZIP文件已创建: $outputZip" -ForegroundColor Green
    Write-Host "文件大小: $((Get-Item $outputZip).Length / 1KB) KB" -ForegroundColor Gray
} catch {
    Write-Host "创建ZIP失败: $_" -ForegroundColor Red
    exit 1
}

Write-Host "`n使用方法:" -ForegroundColor Yellow
Write-Host "1. 打开前端页面 http://127.0.0.1:5173" -ForegroundColor White
Write-Host "2. 登录后点击'新建项目'" -ForegroundColor White
Write-Host "3. 拖放上传 sample_project.zip" -ForegroundColor White
