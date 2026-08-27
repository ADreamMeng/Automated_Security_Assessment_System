from __future__ import annotations

import datetime as _dt
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.database import Base


# ── users ──────────────────────────────────────────────────────────
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, server_default="user")
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="active")
    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, server_default=func.now())

    projects: Mapped[list["Project"]] = relationship(back_populates="creator")

    __table_args__ = (
        CheckConstraint("role IN ('user','admin')", name="ck_users_role"),
        CheckConstraint("status IN ('active','disabled')", name="ck_users_status"),
    )


# ── projects ───────────────────────────────────────────────────────
class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    source_path: Mapped[Optional[str]] = mapped_column(String(500))
    source_url: Mapped[Optional[str]] = mapped_column(String(500))
    task_content: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="created")
    environment_id: Mapped[Optional[str]] = mapped_column(String(100))
    last_started_at: Mapped[Optional[_dt.datetime]] = mapped_column(DateTime)
    last_finished_at: Mapped[Optional[_dt.datetime]] = mapped_column(DateTime)
    created_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, server_default=func.now())

    creator: Mapped["User"] = relationship(back_populates="projects")
    stages: Mapped[list["RuntimeStage"]] = relationship(back_populates="project", cascade="all,delete-orphan")
    workers: Mapped[list["WorkerTask"]] = relationship(back_populates="project", cascade="all,delete-orphan")
    vulnerabilities: Mapped[list["Vulnerability"]] = relationship(back_populates="project", cascade="all,delete-orphan")
    attack_paths: Mapped[list["AttackPath"]] = relationship(back_populates="project", cascade="all,delete-orphan")
    chat_messages: Mapped[list["ChatMessage"]] = relationship(back_populates="project", cascade="all,delete-orphan")
    runtime_logs: Mapped[list["RuntimeLog"]] = relationship(back_populates="project", cascade="all,delete-orphan")
    resource_usages: Mapped[list["ResourceUsage"]] = relationship(back_populates="project", cascade="all,delete-orphan")
    reports: Mapped[list["Report"]] = relationship(back_populates="project", cascade="all,delete-orphan")

    __table_args__ = (
        CheckConstraint(
            "source_type IN ('upload','git')", name="ck_projects_source_type"
        ),
        CheckConstraint(
            "status IN ('created','running','completed','failed','stopped')",
            name="ck_projects_status",
        ),
    )


# ── runtime_stages ─────────────────────────────────────────────────
class RuntimeStage(Base):
    __tablename__ = "runtime_stages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    stage_name: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="pending")
    started_at: Mapped[Optional[_dt.datetime]] = mapped_column(DateTime)
    finished_at: Mapped[Optional[_dt.datetime]] = mapped_column(DateTime)
    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, server_default=func.now())

    project: Mapped["Project"] = relationship(back_populates="stages")

    __table_args__ = (
        UniqueConstraint("project_id", "stage_name", name="uq_stage_project_name"),
        CheckConstraint(
            "stage_name IN ('environment_scan','code_analysis','vulnerability_verify','report_generate','done')",
            name="ck_stages_name",
        ),
        CheckConstraint(
            "status IN ('pending','running','success','failed','stopped')",
            name="ck_stages_status",
        ),
    )


# ── worker_tasks ───────────────────────────────────────────────────
class WorkerTask(Base):
    __tablename__ = "worker_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    worker_role: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="idle")
    started_at: Mapped[Optional[_dt.datetime]] = mapped_column(DateTime)
    finished_at: Mapped[Optional[_dt.datetime]] = mapped_column(DateTime)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    token_count: Mapped[Optional[int]] = mapped_column(Integer)
    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, server_default=func.now())

    project: Mapped["Project"] = relationship(back_populates="workers")

    __table_args__ = (
        CheckConstraint(
            "worker_role IN ('env_scanner','code_auditor','vuln_analyst','vuln_verifier','path_planner','report_writer')",
            name="ck_workers_role",
        ),
        CheckConstraint(
            "status IN ('idle','running','success','failed')",
            name="ck_workers_status",
        ),
    )


# ── vulnerabilities ────────────────────────────────────────────────
class Vulnerability(Base):
    __tablename__ = "vulnerabilities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    vuln_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    file_path: Mapped[Optional[str]] = mapped_column(String(500))
    line_number: Mapped[Optional[int]] = mapped_column(Integer)
    code_snippet: Mapped[Optional[str]] = mapped_column(Text)
    impact_text: Mapped[Optional[str]] = mapped_column(Text)
    remediation_text: Mapped[Optional[str]] = mapped_column(Text)
    confidence: Mapped[Optional[float]] = mapped_column(Float)
    verify_status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="pending")
    evidence: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, server_default=func.now())

    project: Mapped["Project"] = relationship(back_populates="vulnerabilities")
    path_items: Mapped[list["AttackPathItem"]] = relationship(back_populates="vulnerability")

    __table_args__ = (
        CheckConstraint(
            "risk_level IN ('critical','high','medium','low','info')",
            name="ck_vulns_risk",
        ),
        CheckConstraint(
            "verify_status IN ('pending','verified','rejected')",
            name="ck_vulns_verify",
        ),
    )


# ── attack_paths ───────────────────────────────────────────────────
class AttackPath(Base):
    __tablename__ = "attack_paths"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    path_name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    risk_score: Mapped[Optional[float]] = mapped_column(Float)
    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, server_default=func.now())

    project: Mapped["Project"] = relationship(back_populates="attack_paths")
    items: Mapped[list["AttackPathItem"]] = relationship(
        back_populates="attack_path", cascade="all,delete-orphan"
    )


# ── attack_path_items ──────────────────────────────────────────────
class AttackPathItem(Base):
    __tablename__ = "attack_path_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    attack_path_id: Mapped[int] = mapped_column(Integer, ForeignKey("attack_paths.id"), nullable=False)
    vuln_id: Mapped[int] = mapped_column(Integer, ForeignKey("vulnerabilities.id"), nullable=False)
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, server_default=func.now())

    attack_path: Mapped["AttackPath"] = relationship(back_populates="items")
    vulnerability: Mapped["Vulnerability"] = relationship(back_populates="path_items")

    __table_args__ = (
        UniqueConstraint("attack_path_id", "step_order", name="uq_ap_step_order"),
    )


# ── chat_messages ──────────────────────────────────────────────────
class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    sender: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, server_default=func.now())

    project: Mapped["Project"] = relationship(back_populates="chat_messages")


# ── runtime_logs ───────────────────────────────────────────────────
class RuntimeLog(Base):
    __tablename__ = "runtime_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    level: Mapped[str] = mapped_column(String(16), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, server_default=func.now())

    project: Mapped["Project"] = relationship(back_populates="runtime_logs")


# ── resource_usages ────────────────────────────────────────────────
class ResourceUsage(Base):
    __tablename__ = "resource_usages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    cpu_percent: Mapped[Optional[float]] = mapped_column(Float)
    memory_mb: Mapped[Optional[float]] = mapped_column(Float)
    disk_mb: Mapped[Optional[float]] = mapped_column(Float)
    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, server_default=func.now())

    project: Mapped["Project"] = relationship(back_populates="resource_usages")


# ── reports ────────────────────────────────────────────────────────
class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    content_md: Mapped[str] = mapped_column(Text, nullable=False)
    content_html: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, server_default=func.now())

    project: Mapped["Project"] = relationship(back_populates="reports")


# ── system_configs ─────────────────────────────────────────────────
class SystemConfig(Base):
    __tablename__ = "system_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    config_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    config_value: Mapped[Optional[str]] = mapped_column(Text)
    is_secret: Mapped[bool] = mapped_column(default=False)
    updated_at: Mapped[_dt.datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


# ── audit_logs ─────────────────────────────────────────────────────
class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(Integer)
    username_snapshot: Mapped[Optional[str]] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    project_id_snapshot: Mapped[Optional[int]] = mapped_column(Integer)
    project_name_snapshot: Mapped[Optional[str]] = mapped_column(String(200))
    detail_text: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[_dt.datetime] = mapped_column(DateTime, server_default=func.now())
