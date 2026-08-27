# 关键 API 与 WebSocket

后端默认地址为 `http://127.0.0.1:8000`。完整、可交互的接口定义可在服务启动后访问 `http://127.0.0.1:8000/docs`。

## 登录与鉴权

```http
POST /api/system/login
Content-Type: application/json

{"username":"admin","password":"Admin@123"}
```

响应中的 `access_token` 用于后续请求：

```http
Authorization: Bearer <access_token>
```

## 项目主演示链路

创建上传项目使用 `multipart/form-data`：

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/projects `
  -H "Authorization: Bearer <access_token>" `
  -F "project_name=演示项目" `
  -F "source_type=upload" `
  -F "source_archive=@sample_project.zip"
```

关键接口：

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/health` | 健康检查 |
| `GET` | `/api/projects` | 项目列表 |
| `GET` | `/api/projects/{id}` | 项目详情 |
| `POST` | `/api/projects/{id}/start` | 启动或恢复评估 |
| `POST` | `/api/projects/{id}/stop` | 停止评估 |
| `GET` | `/api/projects/{id}/vulnerabilities` | 漏洞列表 |
| `GET` | `/api/projects/{id}/attack-paths` | 攻击路径 |
| `GET` | `/api/projects/{id}/report` | 报告预览数据 |
| `GET` | `/api/projects/{id}/report/download` | 下载 Markdown 报告 |
| `DELETE` | `/api/projects/{id}` | 删除项目及运行目录 |
| `GET` | `/api/system/config` | 管理员读取配置，不返回 API Key |
| `POST` | `/api/system/config/test` | 管理员测试 DeepSeek 连接 |

## WebSocket

```text
ws://127.0.0.1:8000/api/projects/{project_id}/stream?token=<access_token>
```

Token 无效、项目不存在或无访问权限时，服务端分别使用 `4001`、`4004`、`4003` 关闭连接。WebSocket 仅用于实时更新；断线后应通过 REST 项目详情及结果接口恢复当前状态。

## 限制

- 创建上传项目时 `source_type` 必须为 `upload`，公开 HTTPS Git 仓库则使用 `git`。
- ZIP 最大 20 MB，解压后最大 100 MB、最多 5000 个文件。
- 完整评估和连接测试会调用真实 DeepSeek API；自动测试中的 Mock 结果不代表真实联调。
