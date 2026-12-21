"""Expand users.role CHECK constraint to support full enterprise RBAC roles.

Revision ID: 0010_expand_user_roles_check
Revises: 0009_password_reset_tokens
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010_expand_user_roles_check"
down_revision: str | None = "0009_password_reset_tokens"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_valid_user_role")
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT ck_users_valid_user_role CHECK ("
        "role IN ('super_admin', 'org_admin', 'admin', 'department_manager', 'employee', 'editor', 'viewer', 'auditor')"
        ")"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_valid_user_role")
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT ck_users_valid_user_role CHECK ("
        "role IN ('admin', 'editor', 'viewer')"
        ")"
    )
