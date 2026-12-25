"""role responsibilities and simple recommendations

* Recommendations lose their follow-up workflow: statuses, deadlines, assignees and the event table are removed. A
  recommendation now exists exactly while its concern holds (see modrik.services.recommendations). Only the four real
  concern types are kept; resolved/dismissed/cleared history rows and the MULTI/WATCH/POSITIVE rows are deleted.
* The permission matrix keeps only the three configurable roles and is reset to the new defaults (Instructors and
  Academic Advisors see ASSIGNED students only). Administrator rows are removed: administrator access is fixed in code.
  Per-user grants that the new role limits forbid are deleted.
* Stored configuration versions get the fixed routing (academic concerns to the Academic Advisor, the rest to the
  Instructor).
* The single university-wide Coordinator has no department: the department requirement is removed and the existing
  coordinator's department is cleared. If more than one active coordinator exists, only the oldest stays active.

Revision ID: 0004
Revises: 0003
"""
import json
from alembic import op
import sqlalchemy as sa
import modrik.db.base

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

CONCERNS = ("ATT_LOW", "ACA_LOW", "STUDY_LOW", "LEVEL_LOW")
ROUTING = {"ATT_LOW": ["instructor"], "ACA_LOW": ["academic_advisor"], "STUDY_LOW": ["instructor"], "LEVEL_LOW": ["instructor"],
           "MULTI": ["instructor"], "WATCH": ["instructor"], "POSITIVE": ["instructor"]}
OLD_ROUTING = {"ATT_LOW": ["instructor"], "ACA_LOW": ["instructor", "academic_advisor"], "STUDY_LOW": ["academic_advisor"],
               "LEVEL_LOW": ["academic_advisor"], "MULTI": ["academic_advisor", "instructor"], "WATCH": ["academic_advisor"],
               "POSITIVE": ["instructor", "academic_advisor"]}
DEFAULTS = {
    "instructor": {"student.access": "assigned", "student.view_identity": "assigned", "student.view_academic": "assigned",
                   "student.view_attendance": "assigned", "student.view_study": "assigned", "student.view_score": "assigned",
                   "recommendation.view": "assigned"},
    "academic_advisor": {"student.access": "assigned", "student.view_identity": "assigned", "student.view_academic": "assigned",
                         "recommendation.view": "assigned"},
    "department_coordinator": {"stats.department": "all", "stats.compare_departments": "all", "stats.university": "all"},
}
ADMIN_ONLY = {"users.manage", "assignments.manage", "config.manage", "permissions.manage", "audit.view", "data.import",
              "data.export", "student.edit"}
STUDENT_DATA = {"student.access", "student.view_identity", "student.view_academic", "student.view_attendance",
                "student.view_study", "student.view_score", "recommendation.view", "recommendation.act"}
FORBIDDEN = {"instructor": ADMIN_ONLY | {"recommendation.act"},
             "academic_advisor": ADMIN_ONLY | {"recommendation.act", "student.view_attendance", "student.view_study", "student.view_score"},
             "department_coordinator": ADMIN_ONLY | STUDENT_DATA}


def upgrade():
    bind = op.get_bind()

    # ---- recommendations: drop the follow-up workflow
    op.execute("UPDATE recommendations SET supersedes = NULL")
    op.execute("DELETE FROM recommendation_events")
    op.drop_table("recommendation_events")
    concerns = ", ".join(f"'{c}'" for c in CONCERNS)
    op.execute(f"DELETE FROM recommendations WHERE status NOT IN ('open', 'acknowledged', 'in_progress') OR rule_id NOT IN ({concerns})")
    with op.batch_alter_table("recommendations", schema=None) as b:
        b.drop_index("uq_recommendations_active_rule", sqlite_where=sa.text("status IN ('open', 'acknowledged', 'in_progress')"),
                     postgresql_where=sa.text("status IN ('open', 'acknowledged', 'in_progress')"))
        b.drop_index("ix_recommendations_status_due")
        b.drop_constraint(op.f("ck_recommendations_status_values"), type_="check")
        for col in ("status", "created_at", "last_confirmed_at", "due_at", "closed_at"):
            b.drop_column(col)
        b.drop_constraint(op.f("fk_recommendations_assigned_to_users"), type_="foreignkey")
        b.drop_constraint(op.f("fk_recommendations_supersedes_recommendations"), type_="foreignkey")
        b.drop_column("assigned_to")
        b.drop_column("supersedes")
        b.create_index("uq_recommendations_student_rule", ["student_id", "rule_id"], unique=True)

    # ---- existing rows follow the new routing and wording straight away (a later recompute rewrites them identically)
    for rule, roles in ROUTING.items():
        bind.execute(sa.text("UPDATE recommendations SET target_roles = :j WHERE rule_id = :r"), {"j": json.dumps(roles), "r": rule})
    op.execute("UPDATE recommendations SET reason = REPLACE(reason, 'Total score is', 'Total grade is'), "
               "reason_restricted = REPLACE(reason_restricted, 'Total score is', 'Total grade is') WHERE rule_id = 'ACA_LOW'")

    # ---- fixed routing in every stored configuration version
    for cid, raw in bind.execute(sa.text("SELECT id, settings FROM configurations")).all():
        settings = json.loads(raw) if isinstance(raw, str) else raw
        settings["routing"] = ROUTING
        bind.execute(sa.text("UPDATE configurations SET settings = :s WHERE id = :i"), {"s": json.dumps(settings), "i": cid})

    # ---- permission matrix: three configurable roles, new defaults
    had_rows = bind.execute(sa.text("SELECT COUNT(*) FROM role_permissions")).scalar() > 0
    op.execute("DELETE FROM role_permissions")
    for role, perms in (DEFAULTS.items() if had_rows else []):      # a brand-new install is seeded by the application instead
        for perm, scope in perms.items():
            bind.execute(sa.text("INSERT INTO role_permissions (role, permission, scope, updated_at, updated_by) "
                                 "VALUES (:r, :p, :s, CURRENT_TIMESTAMP, NULL)"), {"r": role, "p": perm, "s": scope})
    op.execute("DELETE FROM user_permission_grants WHERE user_id IN (SELECT id FROM users WHERE role = 'administrator')")
    for row in bind.execute(sa.text("SELECT g.id, g.permission, u.role FROM user_permission_grants g JOIN users u ON u.id = g.user_id")).all():
        if row[1] in FORBIDDEN.get(row[2], set()) or row[1] == "recommendation.act":
            bind.execute(sa.text("DELETE FROM user_permission_grants WHERE id = :i"), {"i": row[0]})

    # ---- one university-wide coordinator, no department
    keep = bind.execute(sa.text("SELECT MIN(id) FROM users WHERE role = 'department_coordinator' AND is_active = 1")).scalar()
    if keep is not None:
        bind.execute(sa.text("UPDATE users SET is_active = 0 WHERE role = 'department_coordinator' AND is_active = 1 AND id <> :k"), {"k": keep})
    with op.batch_alter_table("users", schema=None) as b:
        b.drop_constraint(op.f("ck_users_coordinator_department"), type_="check")
    op.execute("UPDATE users SET department_id = NULL WHERE role = 'department_coordinator'")


def downgrade():
    """Restores the old structure only; deleted recommendation history and the earlier matrix are not recoverable."""
    with op.batch_alter_table("users", schema=None) as b:
        b.create_check_constraint("coordinator_department", "role <> 'department_coordinator' OR department_id IS NOT NULL")
    bind = op.get_bind()
    for cid, raw in bind.execute(sa.text("SELECT id, settings FROM configurations")).all():
        settings = json.loads(raw) if isinstance(raw, str) else raw
        settings["routing"] = OLD_ROUTING
        bind.execute(sa.text("UPDATE configurations SET settings = :s WHERE id = :i"), {"s": json.dumps(settings), "i": cid})
    with op.batch_alter_table("recommendations", schema=None) as b:
        b.drop_index("uq_recommendations_student_rule")
        b.add_column(sa.Column("status", sa.String(length=15), nullable=False, server_default="open"))
        b.add_column(sa.Column("created_at", modrik.db.base.UTCDateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")))
        b.add_column(sa.Column("last_confirmed_at", modrik.db.base.UTCDateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")))
        b.add_column(sa.Column("due_at", modrik.db.base.UTCDateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")))
        b.add_column(sa.Column("closed_at", modrik.db.base.UTCDateTime(), nullable=True))
        b.add_column(sa.Column("assigned_to", sa.Integer(), nullable=True))
        b.add_column(sa.Column("supersedes", sa.Integer(), nullable=True))
        b.create_check_constraint("status_values", "status IN ('open', 'acknowledged', 'in_progress', 'resolved', 'dismissed', 'cleared')")
        b.create_foreign_key("fk_recommendations_assigned_to_users", "users", ["assigned_to"], ["id"])
        b.create_foreign_key("fk_recommendations_supersedes_recommendations", "recommendations", ["supersedes"], ["id"])
        b.create_index("ix_recommendations_status_due", ["status", "due_at"], unique=False)
        b.create_index("uq_recommendations_active_rule", ["student_id", "rule_id"], unique=True,
                       sqlite_where=sa.text("status IN ('open', 'acknowledged', 'in_progress')"),
                       postgresql_where=sa.text("status IN ('open', 'acknowledged', 'in_progress')"))
    op.create_table("recommendation_events",
                    sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
                    sa.Column("recommendation_id", sa.Integer(), nullable=False),
                    sa.Column("status", sa.String(length=15), nullable=False),
                    sa.Column("actor_user_id", sa.Integer(), nullable=True),
                    sa.Column("actor_label", sa.String(length=100), nullable=False),
                    sa.Column("at", modrik.db.base.UTCDateTime(), nullable=False),
                    sa.Column("note", sa.String(length=1000), nullable=False),
                    sa.CheckConstraint("status IN ('open', 'acknowledged', 'in_progress', 'resolved', 'dismissed', 'cleared')", name=op.f("ck_recommendation_events_status_values")),
                    sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], name=op.f("fk_recommendation_events_actor_user_id_users")),
                    sa.ForeignKeyConstraint(["recommendation_id"], ["recommendations.id"], name=op.f("fk_recommendation_events_recommendation_id_recommendations")),
                    sa.PrimaryKeyConstraint("id", name=op.f("pk_recommendation_events")))
    with op.batch_alter_table("recommendation_events", schema=None) as b:
        b.create_index(b.f("ix_recommendation_events_recommendation_id"), ["recommendation_id"], unique=False)
