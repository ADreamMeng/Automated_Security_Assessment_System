# 自动化安全评估系统

多 Agent 源码安全评估 MVP。接收 Python 源码压缩包或公开 Git 仓库，通过 DeepSeek API 驱动六类 Agent 完成环境识别、源码审计、漏洞研判、漏洞验证、攻击路径整理和 Markdown 报告生成。报告基于数据库事实生成，包含漏洞证据、风险结论、攻击路径和修复建议，可在页面预览并下载。

## 技术栈

- **前端**: Vue 3 + TypeScript + Vite + Vue Router + Element Plus
- **后端**: Python 3.12 + FastAPI + SQLAlchemy 2.x + SQLite
- **大模型**: DeepSeek OpenAI 兼容 API

## 快速启动

### 前提条件

- Node.js >= 18
- [uv](https://docs.astral.sh/uv/) (Python 包管理)
- 有效的 DeepSeek API Key

Python 3.12 由 `uv` 自动安装和管理，无需使用系统 Python 或 Conda 环境。

### 一键启动

```powershell
# 1. 复制并编辑环境变量
cp .env.example .env
# 填入你的 DEEPSEEK_API_KEY

# 2. 启动系统
.\start.ps1
```

### 手动启动

```powershell
# 后端
cd backend
uv python install 3.12
uv sync --python 3.12 --managed-python --group test
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000

# 前端 (新终端)
cd frontend
npm install
npm run dev
```

启动后访问:
- 前端: http://127.0.0.1:5173
- 后端 API: http://127.0.0.1:8000
- 健康检查: http://127.0.0.1:8000/api/health
- 交互式 API 文档: http://127.0.0.1:8000/docs

关键 REST 与 WebSocket 示例见 [`docs/API.md`](docs/API.md)。

首次启动时 `start.ps1` 会自动初始化演示账号；重复启动不会重复创建：

- 管理员：`admin / Admin@123`
- 普通用户：`demo / Demo@123`

### 创建示例项目

```powershell
# 生成示例项目ZIP文件
.\scripts\create_sample_zip.ps1
```

生成的 `sample_project.zip` 可直接上传到系统进行安全评估演示。

### 示例项目说明

`sample_project/` 包含一个故意设计的安全漏洞Flask应用，用于演示系统功能：

- **SQL注入**: `/search` 接口使用字符串拼接构建查询
- **命令注入**: `/ping` 接口使用 `shell=True` 执行命令
- **路径遍历**: `/read` 接口未验证文件路径
- **不安全反序列化**: `/execute` 接口使用 `pickle.loads`
- **硬编码密钥**: 代码中直接写入敏感密钥

⚠️ **警告**: 此应用仅供本地安全教学，禁止部署到任何网络环境！

## 演示步骤

1. 运行 `.\start.ps1`，系统自动检查环境、同步依赖并启动前后端。
2. 打开浏览器访问 http://127.0.0.1:5173，使用 `admin / Admin@123` 登录。
3. 点击「新建项目」，拖放上传 `sample_project.zip`。
4. 进入项目详情页，点击「启动评估」。
5. 打开实时监控页，观察六类 Agent 依次执行、消息和日志滚动。
6. 任务完成后查看漏洞列表，确认文件、行号、验证结论和修复建议。
7. 查看攻击路径，确认路径步骤引用真实漏洞。
8. 查看报告 HTML 预览并下载 `.md` 文件。
9. 管理员进入配置页修改超时并完成 DeepSeek 连接测试。
10. 使用 `demo / Demo@123` 登录，确认只能查看自己的项目且不能访问配置。

## 已知限制

- 仅支持 Python 源码安全评估，不支持 Java、JavaScript 等其他语言。
- 使用本地目录做逻辑隔离，不是安全沙箱；只分析受信任的演示源码。
- 运行时依赖 DeepSeek API，需要有效的 API Key 才能执行完整评估。
- SQLite 数据库适合演示场景，不支持高并发。
- 报告基于数据库事实离线生成，不是实时渲染。

## 常见启动问题

- 提示 8000 或 5173 端口被占用：按脚本输出的 PID 停止已有进程，或确认已有项目服务可直接使用。
- `uv` 无法安装 Python 或同步依赖：确认网络可访问 Python 与 Python 包下载源，然后重新运行 `start.ps1`。
- `npm install` 失败：确认 Node.js 版本不低于 18 且 npm 能访问依赖源。
- 评估无法启动：确认根目录 `.env` 中已填写有效的 `DEEPSEEK_API_KEY`，再到管理员配置页执行连接测试。
- WebSocket 临时断开：刷新项目页面，界面会通过 REST 恢复已保存的任务状态。

## 项目结构

```
├─ frontend/          # Vue 3 前端
├─ backend/           # FastAPI 后端
├─ sample_project/    # 示例漏洞项目
├─ workspace/         # 任务工作区 (运行时)
├─ runtime_logs/      # 运行日志 (运行时)
├─ reports/           # 报告输出 (运行时)
├─ 流程/              # 执行流程与规范
├─ .env.example       # 环境变量模板
└─ start.ps1          # Windows 一键启动
```
