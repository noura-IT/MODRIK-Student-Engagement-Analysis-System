"""phase 6 permission correction: instructors lose score view, advisors lose study and score view

Data-only migration. It removes exactly the rows the earlier default policy created, and only while they still
hold their original value (so a deliberate Administrator edit is never overwritten).

Revision ID: 0003
Revises: 0002
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

OLD_DEFAULTS = [("instructor", "student.view_score", "assigned"),
                ("academic_advisor", "student.view_study", "assigned"),
                ("academic_advisor", "student.view_score", "assigned")]


def upgrade():
    for role, perm, scope in OLD_DEFAULTS:
        op.execute(f"DELETE FROM role_permissions WHERE role = '{role}' AND permission = '{perm}' AND scope = '{scope}'")


def downgrade():
    for role, perm, scope in OLD_DEFAULTS:
        op.execute(f"INSERT INTO role_permissions (role, permission, scope, updated_at, updated_by) "
                   f"SELECT '{role}', '{perm}', '{scope}', CURRENT_TIMESTAMP, NULL "
                   f"WHERE NOT EXISTS (SELECT 1 FROM role_permissions WHERE role = '{role}' AND permission = '{perm}')")
