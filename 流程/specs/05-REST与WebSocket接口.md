# REST 与 WebSocket 接口

## 1. 通用规范

- API 前缀 `/api`，JSON 响应使用统一结构：成功直接返回业务数据；错误返回 `detail`。
- 除初始化、登录和健康检查外都需要 Bearer JWT。
- 普通用户只能访问自己创建的项目；管理员访问全部项目和配置。
- 列表首版可不分页，但返回数组，数据量受演示规模限制。

## 2. 认证与系统

- `GET /api/health`：进程、数据库状态。
- `POST /api/system/init`：仅无用户时创建管理员。
- `POST /api/system/login`：`username`、`password`，返回 `access_token`、`token_type`、`user`。
- `GET /api/system/me`：当前用户。
- `GET /api/system/config`：管理员读取非敏感配置及 API Key 是否已配置。
- `PUT /api/system/config`：管理员更新模型名、Base URL、超时、并发数和保留天数；不接收 API Key。
- `POST /api/system/config/test`：管理员测试 DeepSeek 连接，只返回成功或脱敏错误。

## 3. 项目

- `POST /api/projects` 使用 `multipart/form-data`：`project_name`、`source_type`、`task_content`、可选 `source_archive`、可选 `source_path`。
- `source_type=upload` 必须提供 ZIP；`source_type=git` 必须提供公开 HTTPS Git URL。
- `GET /api/projects`：当前用户可见项目。
- `GET /api/projects/{project_id}`：项目详情和数量摘要。
- `POST /api/projects/{project_id}/start`：启动或从未成功阶段继续。
- `POST /api/projects/{project_id}/stop`：设置停止标记，保留已有结果。
- `DELETE /api/projects/{project_id}`：停止后删除业务数据和目录，保留审计日志。

## 4. 结果与监控

- `GET /api/projects/{id}/stages`
- `GET /api/projects/{id}/workers`
- `GET /api/projects/{id}/vulnerabilities`，支持 `risk_level`、`verify_status` 查询参数。
- `GET /api/projects/{id}/vulnerabilities/{vuln_id}`
- `GET /api/projects/{id}/attack-paths`
- `GET /api/projects/{id}/attack-paths/{path_id}`
- `GET /api/projects/{id}/report`
- `GET /api/projects/{id}/report/download`：返回 `.md` 附件。
- `GET /api/projects/{id}/logs`：支持 `after_id` 增量获取。
- `GET /api/projects/{id}/messages`：支持 `after_id`。
- `GET /api/projects/{id}/resources`：返回最近记录。

## 5. WebSocket

- `WS /api/projects/{id}/stream?token={jwt}`。
- 建连时校验项目访问权限。
- 统一消息结构：`type`、`timestamp`、`data`。
- 类型及最低字段遵循原始需求：`project_status`、`stage_status`、`worker_status`、`chat_message`、`runtime_log`、`resource_usage`、`vulnerability_found`、`report_ready`。
- 广播失败不能中断评估任务；客户端重连后使用 REST 补齐状态。

## 6. 上传安全

- 仅接受 `.zip`，最大 20 MB；解压后最大 100 MB、最多 5,000 个文件。
- 拒绝绝对路径、`..` 路径穿越和符号链接。
- 忽略 `.git`、`.venv`、`venv`、`node_modules`、`__pycache__` 和二进制文件。
- Git 使用参数数组调用，不拼接 shell 字符串，并设置超时。

## 7. OpenAPI

FastAPI 自动生成 `/docs`。另外在 `docs/API.md` 给出演示所需请求示例、WebSocket 消息示例和错误码说明。
