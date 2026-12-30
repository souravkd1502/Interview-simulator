"""Create initial interview simulator schema

Revision ID: 20261230_0001
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261230_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


uuid = postgresql.UUID(as_uuid=True)
jsonb = postgresql.JSONB()
timestamp = sa.DateTime(timezone=True)
uuid_default = sa.text("gen_random_uuid()")
now = sa.text("CURRENT_TIMESTAMP")


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    op.create_table(
        "users",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.Text()),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("role", sa.String(32), nullable=False, server_default="interviewee"),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("deleted_at", timestamp),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint(
            "role IN ('interviewee', 'admin', 'reviewer')", name="ck_users_role"
        ),
        sa.CheckConstraint(
            "status IN ('active', 'disabled', 'deleted')", name="ck_users_status"
        ),
    )
    op.create_index("ix_users_role", "users", ["role"])

    op.create_table(
        "subjects",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column("code", sa.String(80), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
        sa.UniqueConstraint("code", name="uq_subjects_code"),
    )

    op.create_table(
        "topics",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column(
            "subject_id",
            uuid,
            sa.ForeignKey("subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code", sa.String(80), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
        sa.UniqueConstraint("subject_id", "code", name="uq_topics_subject_code"),
        sa.Index("ix_topics_subject_id", "subject_id"),
    )

    op.create_table(
        "rubric_versions",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column(
            "subject_id", uuid, sa.ForeignKey("subjects.id", ondelete="SET NULL")
        ),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("rubric_type", sa.String(32), nullable=False),
        sa.Column("criteria", jsonb, nullable=False),
        sa.Column("weights", jsonb, nullable=False),
        sa.Column("prompt_version", sa.String(100), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
        sa.UniqueConstraint(
            "subject_id", "name", "version", name="uq_rubrics_subject_name_version"
        ),
        sa.CheckConstraint(
            "rubric_type IN ('interview', 'mcq', 'coding')", name="ck_rubrics_type"
        ),
    )
    op.create_index("ix_rubric_versions_subject_id", "rubric_versions", ["subject_id"])

    op.create_table(
        "questions",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column(
            "subject_id",
            uuid,
            sa.ForeignKey("subjects.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("topic_id", uuid, sa.ForeignKey("topics.id", ondelete="SET NULL")),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("difficulty", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column(
            "source_refs", jsonb, nullable=False, server_default=sa.text("'[]'::jsonb")
        ),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
        sa.CheckConstraint(
            "kind IN ('interview', 'mcq', 'coding')", name="ck_questions_kind"
        ),
        sa.CheckConstraint(
            "difficulty IN ('beginner', 'intermediate', 'advanced')",
            name="ck_questions_difficulty",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'validated', 'active', 'flagged', 'retired')",
            name="ck_questions_status",
        ),
    )
    op.create_index(
        "ix_questions_subject_status", "questions", ["subject_id", "status"]
    )
    op.create_index("ix_questions_topic_status", "questions", ["topic_id", "status"])

    op.create_table(
        "question_versions",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column(
            "question_id",
            uuid,
            sa.ForeignKey("questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("content", jsonb, nullable=False),
        sa.Column("answer_key", jsonb),
        sa.Column(
            "rubric_version_id",
            uuid,
            sa.ForeignKey("rubric_versions.id", ondelete="SET NULL"),
        ),
        sa.Column("generation_model", sa.String(200)),
        sa.Column("prompt_version", sa.String(100)),
        sa.Column(
            "validation", jsonb, nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
        sa.UniqueConstraint("question_id", "version", name="uq_question_versions"),
    )

    op.create_table(
        "sessions",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column(
            "user_id",
            uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "subject_id",
            uuid,
            sa.ForeignKey("subjects.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("mode", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="created"),
        sa.Column("level", sa.String(32), nullable=False),
        sa.Column("duration_seconds", sa.Integer()),
        sa.Column("started_at", timestamp),
        sa.Column("submitted_at", timestamp),
        sa.Column("deadline_at", timestamp),
        sa.Column(
            "configuration",
            jsonb,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "checkpoint", jsonb, nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column("livekit_room", sa.String(200)),
        sa.Column("recording_object_key", sa.String(1000)),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
        sa.CheckConstraint(
            "mode IN ('interview', 'mcq', 'coding')", name="ck_sessions_mode"
        ),
        sa.CheckConstraint(
            "status IN ('created', 'in_progress', 'paused', 'submitted', 'scoring', 'completed', 'cancelled', 'failed')",
            name="ck_sessions_status",
        ),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])
    op.create_index("ix_sessions_status", "sessions", ["status"])
    op.create_index("ix_sessions_subject_id", "sessions", ["subject_id"])

    op.create_table(
        "session_questions",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column(
            "session_id",
            uuid,
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            uuid,
            sa.ForeignKey("questions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "question_version_id",
            uuid,
            sa.ForeignKey("question_versions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "rubric_version_id",
            uuid,
            sa.ForeignKey("rubric_versions.id", ondelete="SET NULL"),
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("follow_up_limit", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("follow_up_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pinned_prompt", sa.Text(), nullable=False),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
        sa.UniqueConstraint(
            "session_id", "position", name="uq_session_question_position"
        ),
    )
    op.create_index(
        "ix_session_questions_session_id", "session_questions", ["session_id"]
    )

    op.create_table(
        "answers",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column(
            "session_id",
            uuid,
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "session_question_id",
            uuid,
            sa.ForeignKey("session_questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("response_type", sa.String(32), nullable=False),
        sa.Column("transcript", jsonb),
        sa.Column("selected_option", sa.Integer()),
        sa.Column("text_response", sa.Text()),
        sa.Column("audio_object_key", sa.String(1000)),
        sa.Column("submitted_at", timestamp, nullable=False),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
        sa.UniqueConstraint("session_question_id", name="uq_answers_session_question"),
        sa.CheckConstraint(
            "response_type IN ('voice', 'mcq', 'code')", name="ck_answers_response_type"
        ),
    )
    op.create_index("ix_answers_session_id", "answers", ["session_id"])

    op.create_table(
        "answer_scores",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column(
            "answer_id",
            uuid,
            sa.ForeignKey("answers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "rubric_version_id",
            uuid,
            sa.ForeignKey("rubric_versions.id", ondelete="SET NULL"),
        ),
        sa.Column("model_name", sa.String(200)),
        sa.Column("model_version", sa.String(200)),
        sa.Column("prompt_version", sa.String(100)),
        sa.Column("score_0_5", sa.Numeric(3, 2)),
        sa.Column("mcq_correct", sa.Boolean()),
        sa.Column(
            "criteria_scores",
            jsonb,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "evidence", jsonb, nullable=False, server_default=sa.text("'[]'::jsonb")
        ),
        sa.Column("corrected", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("correction_reason", sa.Text()),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
        sa.UniqueConstraint("answer_id", name="uq_answer_scores_answer"),
    )
    op.create_index("ix_answer_scores_answer_id", "answer_scores", ["answer_id"])

    op.create_table(
        "session_scores",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column(
            "session_id",
            uuid,
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("overall_score", sa.Numeric(5, 2)),
        sa.Column(
            "per_skill", jsonb, nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column(
            "strengths", jsonb, nullable=False, server_default=sa.text("'[]'::jsonb")
        ),
        sa.Column("gaps", jsonb, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column(
            "recommendations",
            jsonb,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("report_object_key", sa.String(1000)),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
        sa.UniqueConstraint("session_id", name="uq_session_scores_session"),
    )
    op.create_index("ix_session_scores_session_id", "session_scores", ["session_id"])

    op.create_table(
        "coding_submissions",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column(
            "answer_id",
            uuid,
            sa.ForeignKey("answers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("language", sa.String(80), nullable=False),
        sa.Column("source_code", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column(
            "test_summary", jsonb, nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column("execution_object_key", sa.String(1000)),
        sa.Column("started_at", timestamp),
        sa.Column("completed_at", timestamp),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'passed', 'failed', 'error', 'cancelled')",
            name="ck_coding_status",
        ),
    )
    op.create_index(
        "ix_coding_submissions_answer_id", "coding_submissions", ["answer_id"]
    )

    op.create_table(
        "consents",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column(
            "user_id",
            uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("session_id", uuid, sa.ForeignKey("sessions.id", ondelete="CASCADE")),
        sa.Column("consent_type", sa.String(32), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("granted_at", timestamp, nullable=False),
        sa.Column("withdrawn_at", timestamp),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
        sa.CheckConstraint(
            "consent_type IN ('recording', 'privacy')", name="ck_consent_type"
        ),
    )

    op.create_table(
        "flags",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column(
            "user_id",
            uuid,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "session_id", uuid, sa.ForeignKey("sessions.id", ondelete="SET NULL")
        ),
        sa.Column(
            "question_id", uuid, sa.ForeignKey("questions.id", ondelete="SET NULL")
        ),
        sa.Column("answer_id", uuid, sa.ForeignKey("answers.id", ondelete="SET NULL")),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="open"),
        sa.Column("resolved_by", uuid, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("resolved_at", timestamp),
        sa.Column("resolution", sa.Text()),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
        sa.CheckConstraint(
            "status IN ('open', 'reviewing', 'resolved', 'dismissed')",
            name="ck_flags_status",
        ),
    )
    op.create_index("ix_flags_status", "flags", ["status"])

    op.create_table(
        "audit_events",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column(
            "actor_user_id", uuid, sa.ForeignKey("users.id", ondelete="SET NULL")
        ),
        sa.Column(
            "session_id", uuid, sa.ForeignKey("sessions.id", ondelete="SET NULL")
        ),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column(
            "event_data", jsonb, nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column("model_name", sa.String(200)),
        sa.Column("model_version", sa.String(200)),
        sa.Column("prompt_version", sa.String(100)),
        sa.Column(
            "rubric_version_id",
            uuid,
            sa.ForeignKey("rubric_versions.id", ondelete="SET NULL"),
        ),
        sa.Column("ip_address", sa.String(64)),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
    )
    op.create_index("ix_audit_events_session_id", "audit_events", ["session_id"])
    op.create_index("ix_audit_events_event_type", "audit_events", ["event_type"])
    op.create_index("ix_audit_events_created_at", "audit_events", ["created_at"])

    op.create_table(
        "outbox_events",
        sa.Column("id", uuid, primary_key=True, server_default=uuid_default),
        sa.Column("aggregate_type", sa.String(64), nullable=False),
        sa.Column("aggregate_id", uuid, nullable=False),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("payload", jsonb, nullable=False),
        sa.Column("published_at", timestamp),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("available_at", timestamp, nullable=False, server_default=now),
        sa.Column("created_at", timestamp, nullable=False, server_default=now),
        sa.Column("updated_at", timestamp, nullable=False, server_default=now),
    )
    op.create_index(
        "ix_outbox_events_unpublished",
        "outbox_events",
        ["published_at", "available_at"],
    )
    op.create_index(
        "ix_outbox_events_aggregate",
        "outbox_events",
        ["aggregate_type", "aggregate_id"],
    )


def downgrade() -> None:
    for table in (
        "outbox_events",
        "audit_events",
        "flags",
        "consents",
        "coding_submissions",
        "session_scores",
        "answer_scores",
        "answers",
        "session_questions",
        "sessions",
        "question_versions",
        "questions",
        "rubric_versions",
        "topics",
        "subjects",
        "users",
    ):
        op.drop_table(table)
