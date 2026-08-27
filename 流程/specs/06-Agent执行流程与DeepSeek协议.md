# Agent 执行流程与 DeepSeek 协议

## 1. 原则

六类 Agent 是按顺序执行的受控流水线。每个 Agent 都创建 `worker_tasks` 记录，写聊天消息和日志。Agent 不自主新增工具、不无限循环、不执行模型生成的任意命令。

## 2. 六类 Agent

1. `environment_analyst`：遍历源码，识别 Python 文件、入口、依赖和规模，输出环境摘要。
2. `code_auditor`：利用轻量关键词/AST 找候选危险调用，向 DeepSeek 提供相关函数上下文，输出候选问题。
3. `vulnerability_analyst`：DeepSeek 对候选逐项研判，形成结构化漏洞草稿。
4. `vulnerability_verifier`：独立复核证据；可调用系统预置白名单验证器；标记 verified 或 rejected。
5. `attack_path_analyst`：仅使用已验证漏洞，生成引用真实漏洞 ID 的攻击路径。
6. `report_writer`：基于数据库事实生成结构化 Markdown 报告，不能创造不存在的漏洞。

## 3. 阶段映射

- `environment_scan`：环境分析 Agent。
- `code_analysis`：源码审计 Agent + 漏洞研判 Agent。
- `vulnerability_verify`：漏洞验证 Agent + 攻击路径 Agent。
- `report_generate`：报告生成 Agent。
- `done`：汇总并完成。

## 4. DeepSeek 客户端

- 使用 `openai.AsyncOpenAI(api_key=..., base_url=...)`。
- 模型名、Base URL、超时从配置服务读取。
- 请求使用低随机性和 JSON 输出；每个响应经 Pydantic 校验。
- 保存输入/输出 Token 数，不保存 API Key；日志只记录模型名、耗时、Token 和脱敏错误。
- JSON 解析失败可带错误信息重试一次；网络失败按短延迟重试一次；仍失败则当前阶段与项目标记 failed。

## 5. 上下文选择

- 只处理 `.py` 文件，忽略依赖、缓存、隐藏和二进制目录。
- 先本地遍历，再以关键词和 AST 定位 `execute`、`eval`、`pickle`、文件路径、SQL 拼接、硬编码密钥等候选。
- 发送候选所在函数、必要导入和有限上下文，不把整个仓库一次性发送。
- 演示上限：100 个 Python 文件、2 MB 有效源码、20 个候选、15 个最终漏洞、单文件读取上限 100 KB。

## 6. 漏洞结构化结果

模型必须返回数组，每项包括：`title`、`risk_level`、`file_path`、`line_number`、`impact`、`condition`、`evidence`、`confidence`、`reproduce_steps`、`verify_code`、`remediation`。后端自行生成稳定 `vuln_code`，并检查文件路径确实存在于项目源码中。

## 7. 验证边界

- 模型提供验证思路和展示用验证代码。
- 后端只允许调用预置 Python 验证器，禁止 `shell=True`，禁止网络访问和任意文件写入。
- 对无法安全动态验证的问题，允许基于完整数据流证据完成静态复核，并在证据中说明验证方式。
- 只有 `verified` 漏洞进入攻击路径与正式风险结论。

## 8. 停止与恢复

- 调度器为每个项目维护 `asyncio.Event` 停止标志。
- 每次模型调用前后及循环边界检查停止标志。
- 停止时当前阶段标记 stopped，项目标记 stopped；已成功阶段与已保存结果保留。
- 再次启动查找第一个非 success 阶段继续；必须避免重复插入同一漏洞，可按项目、文件、行号和标题去重。

## 9. 实时可观测性

每个 Agent 开始、成功、失败均广播状态；关键摘要写聊天消息；运行细节写日志；模型用量累加到资源记录。资源数据允许使用进程级 psutil 近似值，页面明确显示为当前服务进程数据。
