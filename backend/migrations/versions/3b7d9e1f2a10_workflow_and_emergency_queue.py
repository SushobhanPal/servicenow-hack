"""Add intake phase, emergency queue, and multi-department workflow steps

Revision ID: 3b7d9e1f2a10
Revises: 2a91c4e8f002
Create Date: 2026-12-12 14:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "3b7d9e1f2a10"
down_revision: Union[str, Sequence[str], None] = "2a91c4e8f002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_CONCERN_CATEGORIES = (
    "ACADEMIC_WELFARE",
    "MENTAL_HEALTH",
    "FINANCIAL_AID",
    "GRIEVANCE_REDRESSAL",
    "HEALTH_MEDICAL",
    "HOSTEL_ACCOMMODATION",
    "CAREER_PLACEMENT",
    "WOMEN_GENDER_WELFARE",
    "SPORTS_CULTURE",
    "INCLUSIVITY_SAFETY",
    "ACADEMIC_SUPPORT",
    "STUDENT_WELFARE",
    "ACCESSIBILITY",
    "OTHER",
)


def upgrade() -> None:
    bind = op.get_bind()

    # 1. chat_sessions intake columns
    op.add_column(
        "chat_sessions",
        sa.Column(
            "intake_phase",
            sa.String(length=32),
            nullable=False,
            server_default="GATHERING_INFO",
        ),
    )
    op.add_column(
        "chat_sessions",
        sa.Column(
            "questions_asked_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "chat_sessions",
        sa.Column("problem_summary", sa.Text(), nullable=True),
    )

    # 2. triage_assessments emergency & workflow columns
    op.add_column(
        "triage_assessments",
        sa.Column(
            "is_emergency",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "triage_assessments",
        sa.Column("emergency_reason", sa.Text(), nullable=True),
    )
    op.add_column(
        "triage_assessments",
        sa.Column("involved_department_codes", sa.JSON(), nullable=True),
    )
    op.add_column(
        "triage_assessments",
        sa.Column("workflow_plan_snapshot", sa.JSON(), nullable=True),
    )
    op.execute(
        sa.text(
            "UPDATE triage_assessments SET involved_department_codes = '[]', workflow_plan_snapshot = '[]' "
            "WHERE involved_department_codes IS NULL"
        )
    )

    # 3. support_cases emergency & workflow step tracking columns
    op.add_column(
        "support_cases",
        sa.Column(
            "is_emergency",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "support_cases",
        sa.Column("emergency_reason", sa.Text(), nullable=True),
    )
    op.add_column(
        "support_cases",
        sa.Column("current_step_order", sa.Integer(), nullable=True),
    )
    op.create_index(
        op.f("ix_support_cases_is_emergency"),
        "support_cases",
        ["is_emergency"],
        unique=False,
    )

    # 4. case_workflow_steps table
    op.create_table(
        "case_workflow_steps",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING",
                "ACTIVE",
                "COMPLETED",
                "SKIPPED",
                name="workflowstepstatus",
                native_enum=False,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("handoff_notes", sa.Text(), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["support_cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["completed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_id", "step_order", name="uq_case_workflow_step_order"),
    )
    op.create_index(
        op.f("ix_case_workflow_steps_case_id"),
        "case_workflow_steps",
        ["case_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_case_workflow_steps_department_id"),
        "case_workflow_steps",
        ["department_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_case_workflow_steps_status"),
        "case_workflow_steps",
        ["status"],
        unique=False,
    )

    # 5. Update PostgreSQL CHECK constraints for expanded enum values
    if bind.dialect.name == "postgresql":
        cat_list = ", ".join(f"'{c}'" for c in _CONCERN_CATEGORIES)
        for table in ("routing_rules", "triage_assessments", "support_cases"):
            op.execute(sa.text(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS concerncategory"))
            op.execute(
                sa.text(
                    f"ALTER TABLE {table} ADD CONSTRAINT concerncategory CHECK (concern_category IN ({cat_list}))"
                )
            )

        op.execute(sa.text("ALTER TABLE case_activities DROP CONSTRAINT IF EXISTS activityupdatetype"))
        op.execute(
            sa.text(
                "ALTER TABLE case_activities ADD CONSTRAINT activityupdatetype CHECK (update_type IN ("
                "'CASE_CREATED', 'TRIAGE_LINKED', 'NOTE', 'STATUS_CHANGE', 'ASSIGNMENT', "
                "'PARTICIPANT_ADDED', 'DEPARTMENT_SHARED', 'ESCALATION', 'WORKFLOW_HANDOFF'))"
            )
        )

        op.execute(sa.text("ALTER TABLE notifications DROP CONSTRAINT IF EXISTS notificationtype"))
        op.execute(
            sa.text(
                "ALTER TABLE notifications ADD CONSTRAINT notificationtype CHECK (notification_type IN ("
                "'CASE_CREATED', 'CASE_ASSIGNED', 'CASE_STATUS_UPDATED', 'CASE_SHARED', "
                "'HIGH_URGENCY_ALERT', 'WORKFLOW_TURN'))"
            )
        )


def downgrade() -> None:
    op.drop_index(op.f("ix_case_workflow_steps_status"), table_name="case_workflow_steps")
    op.drop_index(op.f("ix_case_workflow_steps_department_id"), table_name="case_workflow_steps")
    op.drop_index(op.f("ix_case_workflow_steps_case_id"), table_name="case_workflow_steps")
    op.drop_table("case_workflow_steps")

    op.drop_index(op.f("ix_support_cases_is_emergency"), table_name="support_cases")
    op.drop_column("support_cases", "current_step_order")
    op.drop_column("support_cases", "emergency_reason")
    op.drop_column("support_cases", "is_emergency")

    op.drop_column("triage_assessments", "workflow_plan_snapshot")
    op.drop_column("triage_assessments", "involved_department_codes")
    op.drop_column("triage_assessments", "emergency_reason")
    op.drop_column("triage_assessments", "is_emergency")

    op.drop_column("chat_sessions", "problem_summary")
    op.drop_column("chat_sessions", "questions_asked_count")
    op.drop_column("chat_sessions", "intake_phase")
