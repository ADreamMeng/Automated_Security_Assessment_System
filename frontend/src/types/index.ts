// ── User & Auth ──────────────────────────────────────────────────
export interface User {
  id: number
  username: string
  role: 'user' | 'admin'
}

export interface LoginResponse {
  access_token: string
  token_type: string
  user: User
}

// ── Project ──────────────────────────────────────────────────────
export type ProjectStatus = 'created' | 'running' | 'completed' | 'failed' | 'stopped'
export type SourceType = 'upload' | 'git'

export interface ProjectListItem {
  id: number
  project_name: string
  source_type: SourceType
  status: ProjectStatus
  created_by: number
  created_at: string | null
}

export interface ProjectDetail {
  id: number
  project_name: string
  source_type: SourceType
  source_url: string | null
  task_content: string | null
  status: ProjectStatus
  environment_id: string | null
  last_started_at: string | null
  last_finished_at: string | null
  created_by: number
  created_at: string | null
  summary: {
    stages_count: number
    workers_count: number
    vulns_count: number
  }
}

// ── Stages ───────────────────────────────────────────────────────
export type StageName = 'environment_scan' | 'code_analysis' | 'vulnerability_verify' | 'report_generate' | 'done'
export type StageStatus = 'pending' | 'running' | 'success' | 'failed' | 'stopped'

export interface Stage {
  id: number
  stage_name: StageName
  status: StageStatus
  started_at: string | null
  finished_at: string | null
}

// ── Workers ──────────────────────────────────────────────────────
export type WorkerRole = 'env_scanner' | 'code_auditor' | 'vuln_analyst' | 'vuln_verifier' | 'path_planner' | 'report_writer'
export type WorkerStatus = 'idle' | 'running' | 'success' | 'failed'

export interface Worker {
  id: number
  worker_role: WorkerRole
  status: WorkerStatus
  started_at: string | null
  finished_at: string | null
  error_message: string | null
  token_count: number | null
}

// ── Vulnerability ────────────────────────────────────────────────
export type RiskLevel = 'critical' | 'high' | 'medium' | 'low' | 'info'
export type VerifyStatus = 'pending' | 'verified' | 'rejected'

export interface VulnerabilityListItem {
  id: number
  vuln_type: string
  title: string
  risk_level: RiskLevel
  file_path: string | null
  line_number: number | null
  verify_status: VerifyStatus
  confidence: number | null
}

export interface VulnerabilityDetail extends VulnerabilityListItem {
  description: string | null
  code_snippet: string | null
  impact_text: string | null
  remediation_text: string | null
  evidence: string | null
}

// ── Attack Path ──────────────────────────────────────────────────
export interface AttackPathListItem {
  id: number
  path_name: string
  description: string | null
  risk_score: number | null
  items_count: number
}

export interface AttackPathItem {
  step_order: number
  vuln_id: number
  description: string | null
}

export interface AttackPathDetail extends AttackPathListItem {
  items: AttackPathItem[]
}

// ── Report ───────────────────────────────────────────────────────
export interface Report {
  id: number
  content_html: string | null
  content_md: string
  created_at: string | null
}

// ── Logs & Messages ──────────────────────────────────────────────
export type LogLevel = 'debug' | 'info' | 'warning' | 'error'

export interface RuntimeLog {
  id: number
  level: LogLevel
  message: string
  created_at: string | null
}

export interface ChatMessage {
  id: number
  sender: string
  content: string
  created_at: string | null
}

// ── Resources ────────────────────────────────────────────────────
export interface ResourceUsage {
  id: number
  cpu_percent: number | null
  memory_mb: number | null
  disk_mb: number | null
  created_at: string | null
}

// ── System Config ────────────────────────────────────────────────
export interface SystemConfig {
  timeout_seconds: string
  concurrency: string
  retain_days: string
  model_name: string
  deepseek_configured: boolean
}

// ── WebSocket Events ─────────────────────────────────────────────
export type WSEventType =
  | 'project_status'
  | 'stage_status'
  | 'worker_status'
  | 'chat_message'
  | 'runtime_log'
  | 'resource_usage'
  | 'vulnerability_found'
  | 'report_ready'

export interface WSEvent {
  type: WSEventType
  timestamp: string
  data: Record<string, unknown>
}

// ── Worker Display Names ─────────────────────────────────────────
export const WORKER_LABELS: Record<WorkerRole, string> = {
  env_scanner: '环境扫描',
  code_auditor: '源码审计',
  vuln_analyst: '漏洞研判',
  vuln_verifier: '漏洞验证',
  path_planner: '攻击路径',
  report_writer: '报告生成',
}

export const STAGE_LABELS: Record<StageName, string> = {
  environment_scan: '环境扫描',
  code_analysis: '源码审计',
  vulnerability_verify: '漏洞验证',
  report_generate: '报告生成',
  done: '完成',
}

export const RISK_LABELS: Record<RiskLevel, string> = {
  critical: '严重',
  high: '高危',
  medium: '中危',
  low: '低危',
  info: '信息',
}

export const STATUS_LABELS: Record<ProjectStatus, string> = {
  created: '已创建',
  running: '运行中',
  completed: '已完成',
  failed: '失败',
  stopped: '已停止',
}
