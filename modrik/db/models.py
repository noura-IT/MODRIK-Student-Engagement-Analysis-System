"""SQLAlchemy models for MODRIK (Phase 4). Portable between SQLite and PostgreSQL: no dialect-specific types.

Only kept and display-only dataset columns exist here. The seven excluded columns (gender, age, extracurricular
activities, parent education, family income, stress, sleep) have no column and are never imported.
"""
from typing import Optional
from sqlalchemy import (String, Float, Integer, Boolean, Text, JSON, ForeignKey, CheckConstraint, UniqueConstraint,
                        Index, text)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base, UTCDateTime
from ..config import ROLES

ROLE_LIST = ", ".join(f"'{r}'" for r in ROLES)
SCOPES = ("all", "assigned", "department", "none")
SCOPE_LIST = ", ".join(f"'{s}'" for s in SCOPES)


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)


class Student(Base):
    __tablename__ = "students"
    __table_args__ = (
        CheckConstraint("attendance BETWEEN 0 AND 100", name="attendance_range"),
        CheckConstraint("total_score BETWEEN 0 AND 100", name="total_range"),
        CheckConstraint("study_hours BETWEEN 0 AND 168", name="study_range"),
        CheckConstraint("midterm_score BETWEEN 0 AND 100", name="midterm_range"),
        CheckConstraint("final_score BETWEEN 0 AND 100", name="final_range"),
        CheckConstraint("assignments_avg BETWEEN 0 AND 100", name="assignments_range"),
        CheckConstraint("quizzes_avg BETWEEN 0 AND 100", name="quizzes_range"),
        CheckConstraint("participation_score BETWEEN 0 AND 100", name="participation_range"),
        CheckConstraint("projects_score BETWEEN 0 AND 100", name="projects_range"),
        CheckConstraint("grade IN ('A', 'B', 'C', 'D', 'F')", name="grade_values"),
        CheckConstraint("internet_access_at_home IS NULL OR internet_access_at_home IN ('Yes', 'No')", name="internet_values"),
    )
    student_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"), nullable=False, index=True)
    # display-only group (identity): shown to permitted roles, never used in analysis
    first_name: Mapped[Optional[str]] = mapped_column(String(100))
    last_name: Mapped[Optional[str]] = mapped_column(String(100))
    email: Mapped[Optional[str]] = mapped_column(String(254))
    internet_access_at_home: Mapped[Optional[str]] = mapped_column(String(3))
    # kept analytical group
    attendance: Mapped[float] = mapped_column(Float, nullable=False)
    total_score: Mapped[float] = mapped_column(Float, nullable=False)
    study_hours: Mapped[float] = mapped_column(Float, nullable=False)
    midterm_score: Mapped[float] = mapped_column(Float, nullable=False)
    final_score: Mapped[float] = mapped_column(Float, nullable=False)
    assignments_avg: Mapped[float] = mapped_column(Float, nullable=False)
    quizzes_avg: Mapped[float] = mapped_column(Float, nullable=False)
    participation_score: Mapped[float] = mapped_column(Float, nullable=False)
    projects_score: Mapped[float] = mapped_column(Float, nullable=False)
    grade: Mapped[str] = mapped_column(String(1), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False)
    updated_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False)

    department: Mapped["Department"] = relationship()
    score: Mapped[Optional["EngagementScore"]] = relationship(back_populates="student", uselist=False)


class StudentHistory(Base):
    __tablename__ = "student_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id"), nullable=False, index=True)
    changed_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False)
    changed_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    actor_label: Mapped[str] = mapped_column(String(100), nullable=False)
    field: Mapped[str] = mapped_column(String(50), nullable=False)
    old_value: Mapped[Optional[str]] = mapped_column(String(254))
    new_value: Mapped[Optional[str]] = mapped_column(String(254))
    note: Mapped[str] = mapped_column(String(500), nullable=False, default="")


class Configuration(Base):
    __tablename__ = "configurations"
    __table_args__ = (
        Index("uq_configurations_single_active", "is_active", unique=True,
              sqlite_where=text("is_active = 1"), postgresql_where=text("is_active")),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False)
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    note: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    settings: Mapped[dict] = mapped_column(JSON, nullable=False)


class EngagementScore(Base):
    __tablename__ = "engagement_scores"
    __table_args__ = (
        CheckConstraint("level IN ('Low', 'Medium', 'High')", name="level_values"),
        CheckConstraint("engagement_score BETWEEN 0 AND 100", name="score_range"),
    )
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id"), primary_key=True)
    attendance_score: Mapped[float] = mapped_column(Float, nullable=False)
    academic_score: Mapped[float] = mapped_column(Float, nullable=False)
    study_commitment_score: Mapped[float] = mapped_column(Float, nullable=False)
    engagement_score: Mapped[float] = mapped_column(Float, nullable=False)
    level: Mapped[str] = mapped_column(String(6), nullable=False, index=True)
    configuration_id: Mapped[int] = mapped_column(ForeignKey("configurations.id"), nullable=False)
    computed_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False)

    student: Mapped["Student"] = relationship(back_populates="score")


class Recommendation(Base):
    """A concern detected for a student (attendance, academic, study or engagement). It exists exactly while the
    concern holds: the engine updates it in place and deletes it when the condition no longer applies. There are no
    statuses, deadlines or follow-up stages."""
    __tablename__ = "recommendations"
    __table_args__ = (
        CheckConstraint("priority BETWEEN 1 AND 4", name="priority_range"),
        Index("uq_recommendations_student_rule", "student_id", "rule_id", unique=True),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id"), nullable=False, index=True)
    rule_id: Mapped[str] = mapped_column(String(20), nullable=False)
    dimension: Mapped[str] = mapped_column(String(20), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False)
    gap: Mapped[Optional[float]] = mapped_column(Float)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    reason_restricted: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    target_roles: Mapped[list] = mapped_column(JSON, nullable=False)
    evidence: Mapped[dict] = mapped_column(JSON, nullable=False)
    configuration_id: Mapped[int] = mapped_column(ForeignKey("configurations.id"), nullable=False)

class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(f"role IN ({ROLE_LIST})", name="role_values"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)   # stored lower-case
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(254))
    role: Mapped[str] = mapped_column(String(30), nullable=False)
    department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    password_hash: Mapped[Optional[str]] = mapped_column(String(200))   # set in Phase 5
    created_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False)
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False)
    last_login_at: Mapped[Optional[object]] = mapped_column(UTCDateTime)
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("0"))
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    locked_until: Mapped[Optional[object]] = mapped_column(UTCDateTime)
    password_changed_at: Mapped[Optional[object]] = mapped_column(UTCDateTime)

    department: Mapped[Optional["Department"]] = relationship()


class UserSession(Base):
    """A login session. Only the SHA-256 of the random token is stored; the token itself exists only in the
    user's cookie."""
    __tablename__ = "sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False)
    last_seen_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False)
    expires_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False)
    revoked_at: Mapped[Optional[object]] = mapped_column(UTCDateTime)
    revoked_reason: Mapped[Optional[str]] = mapped_column(String(40))
    ip: Mapped[Optional[str]] = mapped_column(String(45))


class RolePermission(Base):
    __tablename__ = "role_permissions"
    __table_args__ = (
        CheckConstraint(f"role IN ({ROLE_LIST})", name="role_values"),
        CheckConstraint(f"scope IN ({SCOPE_LIST})", name="scope_values"),
    )
    role: Mapped[str] = mapped_column(String(30), primary_key=True)
    permission: Mapped[str] = mapped_column(String(50), primary_key=True)
    scope: Mapped[str] = mapped_column(String(12), nullable=False)
    updated_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False)
    updated_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))


class UserPermissionGrant(Base):
    __tablename__ = "user_permission_grants"
    __table_args__ = (
        UniqueConstraint("user_id", "permission", name="uq_user_permission_grants_user_permission"),
        CheckConstraint(f"scope IN ({SCOPE_LIST})", name="scope_values"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    permission: Mapped[str] = mapped_column(String(50), nullable=False)
    scope: Mapped[str] = mapped_column(String(12), nullable=False)
    granted_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    granted_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False)
    expires_at: Mapped[Optional[object]] = mapped_column(UTCDateTime)
    note: Mapped[str] = mapped_column(String(500), nullable=False, default="")


class StaffStudentAssignment(Base):
    __tablename__ = "staff_student_assignments"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id"), primary_key=True)
    assigned_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    assigned_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[object] = mapped_column(UTCDateTime, nullable=False, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    actor_label: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    entity: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[Optional[str]] = mapped_column(String(50))
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    request_id: Mapped[Optional[str]] = mapped_column(String(40))


class SystemSetting(Base):
    __tablename__ = "system_settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[object] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[object] = mapped_column(UTCDateTime, nullable=False)
    updated_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
