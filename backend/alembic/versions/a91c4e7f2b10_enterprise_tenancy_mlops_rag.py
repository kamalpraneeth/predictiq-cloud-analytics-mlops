"""enterprise_tenancy_mlops_rag

Revision ID: a91c4e7f2b10
Revises: 2f51dff76676
Create Date: 2026-12-06 14:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a91c4e7f2b10"
down_revision: Union[str, None] = "2f51dff76676"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(bind, name: str) -> bool:
    return sa.inspect(bind).has_table(name)


def _has_column(bind, table_name: str, col_name: str) -> bool:
    if not _has_table(bind, table_name):
        return False
    return any(c["name"] == col_name for c in sa.inspect(bind).get_columns(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"

    if is_pg:
        try:
            with bind.begin_nested():
                op.execute(sa.text("CREATE EXTENSION IF NOT EXISTS vector"))
        except Exception:
            pass

    if not _has_table(bind, "organizations"):
        op.create_table(
            "organizations",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=200), nullable=False),
            sa.Column("slug", sa.String(length=100), nullable=False),
            sa.Column("plan_tier", sa.String(length=50), server_default="enterprise", nullable=False),
            sa.Column("is_demo", sa.Boolean(), server_default=sa.text("false"), nullable=False),
            sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("organizations") as batch_op:
            batch_op.create_index("ix_organizations_id", ["id"], unique=False)
            batch_op.create_index("ix_organizations_slug", ["slug"], unique=True)

    if not _has_table(bind, "workspaces"):
        op.create_table(
            "workspaces",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=200), nullable=False),
            sa.Column("slug", sa.String(length=100), nullable=False),
            sa.Column("description", sa.String(length=500), nullable=True),
            sa.Column("is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("organization_id", "slug", name="uq_workspace_org_slug"),
        )
        with op.batch_alter_table("workspaces") as batch_op:
            batch_op.create_index("ix_workspaces_id", ["id"], unique=False)
            batch_op.create_index("ix_workspaces_organization_id", ["organization_id"], unique=False)
            batch_op.create_index("ix_workspaces_slug", ["slug"], unique=False)

    if not _has_table(bind, "user_sessions"):
        op.create_table(
            "user_sessions",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("session_id", sa.String(length=64), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=True),
            sa.Column("access_jti", sa.String(length=64), nullable=False),
            sa.Column("refresh_token_hash", sa.String(length=128), nullable=False),
            sa.Column("previous_refresh_hash", sa.String(length=128), nullable=True),
            sa.Column("token_family_id", sa.String(length=64), nullable=False),
            sa.Column("ip_address", sa.String(length=64), nullable=True),
            sa.Column("user_agent", sa.String(length=300), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_reason", sa.String(length=120), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("user_sessions") as batch_op:
            batch_op.create_index("ix_user_sessions_id", ["id"], unique=False)
            batch_op.create_index("ix_user_sessions_session_id", ["session_id"], unique=True)
            batch_op.create_index("ix_user_sessions_user_id", ["user_id"], unique=False)
            batch_op.create_index("ix_user_sessions_organization_id", ["organization_id"], unique=False)
            batch_op.create_index("ix_user_sessions_access_jti", ["access_jti"], unique=False)
            batch_op.create_index("ix_user_sessions_refresh_token_hash", ["refresh_token_hash"], unique=True)
            batch_op.create_index("ix_user_sessions_previous_refresh_hash", ["previous_refresh_hash"], unique=False)
            batch_op.create_index("ix_user_sessions_token_family_id", ["token_family_id"], unique=False)

    if not _has_table(bind, "api_keys"):
        op.create_table(
            "api_keys",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("key_prefix", sa.String(length=24), nullable=False),
            sa.Column("key_hash", sa.String(length=128), nullable=False),
            sa.Column("scopes_json", sa.JSON(), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("api_keys") as batch_op:
            batch_op.create_index("ix_api_keys_id", ["id"], unique=False)
            batch_op.create_index("ix_api_keys_organization_id", ["organization_id"], unique=False)
            batch_op.create_index("ix_api_keys_user_id", ["user_id"], unique=False)
            batch_op.create_index("ix_api_keys_key_prefix", ["key_prefix"], unique=False)
            batch_op.create_index("ix_api_keys_key_hash", ["key_hash"], unique=True)

    # Extend users table
    user_cols = [
        ("organization_id", sa.Column("organization_id", sa.Integer(), nullable=True)),
        ("workspace_id", sa.Column("workspace_id", sa.Integer(), nullable=True)),
        ("email_verified", sa.Column("email_verified", sa.Boolean(), server_default=sa.text("true"), nullable=False)),
        ("email_verification_token_hash", sa.Column("email_verification_token_hash", sa.String(length=128), nullable=True)),
        ("email_verification_expires_at", sa.Column("email_verification_expires_at", sa.DateTime(timezone=True), nullable=True)),
        ("password_reset_token_hash", sa.Column("password_reset_token_hash", sa.String(length=128), nullable=True)),
        ("password_reset_expires_at", sa.Column("password_reset_expires_at", sa.DateTime(timezone=True), nullable=True)),
        ("failed_login_attempts", sa.Column("failed_login_attempts", sa.Integer(), server_default="0", nullable=False)),
        ("locked_until", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True)),
        ("password_changed_at", sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True)),
    ]
    missing_user_cols = [(n, c) for n, c in user_cols if not _has_column(bind, "users", n)]
    if missing_user_cols:
        with op.batch_alter_table("users") as batch_op:
            for name, col in missing_user_cols:
                batch_op.add_column(col)
                if name in ("organization_id", "workspace_id"):
                    batch_op.create_index(f"ix_users_{name}", [name], unique=False)

    # Extend datasets
    ds_cols = [
        ("organization_id", sa.Column("organization_id", sa.Integer(), nullable=True)),
        ("workspace_id", sa.Column("workspace_id", sa.Integer(), nullable=True)),
    ]
    missing_ds = [(n, c) for n, c in ds_cols if not _has_column(bind, "datasets", n)]
    if missing_ds:
        with op.batch_alter_table("datasets") as batch_op:
            for name, col in missing_ds:
                batch_op.add_column(col)
                batch_op.create_index(f"ix_datasets_{name}", [name], unique=False)

    # Extend etl_runs, monitoring_reports, prediction_results
    for tbl in ("etl_runs", "monitoring_reports", "prediction_results"):
        if not _has_column(bind, tbl, "organization_id"):
            with op.batch_alter_table(tbl) as batch_op:
                batch_op.add_column(sa.Column("organization_id", sa.Integer(), nullable=True))
                batch_op.create_index(f"ix_{tbl}_organization_id", ["organization_id"], unique=False)

    # Extend activity_logs
    act_cols = [
        ("organization_id", sa.Column("organization_id", sa.Integer(), nullable=True)),
        ("resource_type", sa.Column("resource_type", sa.String(length=80), nullable=True)),
        ("resource_id", sa.Column("resource_id", sa.String(length=80), nullable=True)),
        ("ip_address", sa.Column("ip_address", sa.String(length=64), nullable=True)),
        ("status", sa.Column("status", sa.String(length=30), server_default="success", nullable=False)),
    ]
    missing_act = [(n, c) for n, c in act_cols if not _has_column(bind, "activity_logs", n)]
    if missing_act:
        with op.batch_alter_table("activity_logs") as batch_op:
            for name, col in missing_act:
                batch_op.add_column(col)
                if name == "organization_id":
                    batch_op.create_index("ix_activity_logs_organization_id", ["organization_id"], unique=False)

    # Extend ml_model_runs
    ml_cols = [
        ("artifact_sha256", sa.Column("artifact_sha256", sa.String(length=64), nullable=True)),
        ("artifact_storage_key", sa.Column("artifact_storage_key", sa.String(length=500), nullable=True)),
        ("organization_id", sa.Column("organization_id", sa.Integer(), nullable=True)),
        ("feature_set_version", sa.Column("feature_set_version", sa.String(length=64), nullable=True)),
        ("lifecycle_stage", sa.Column("lifecycle_stage", sa.String(length=32), server_default="candidate", nullable=False)),
        ("promotion_gate_passed", sa.Column("promotion_gate_passed", sa.Boolean(), server_default=sa.text("true"), nullable=False)),
        ("promotion_gate_json", sa.Column("promotion_gate_json", sa.JSON(), nullable=True)),
        ("model_card_json", sa.Column("model_card_json", sa.JSON(), nullable=True)),
        ("training_schema_json", sa.Column("training_schema_json", sa.JSON(), nullable=True)),
        ("hpo_summary_json", sa.Column("hpo_summary_json", sa.JSON(), nullable=True)),
        ("approved_by_id", sa.Column("approved_by_id", sa.Integer(), nullable=True)),
    ]
    missing_ml = [(n, c) for n, c in ml_cols if not _has_column(bind, "ml_model_runs", n)]
    if missing_ml:
        with op.batch_alter_table("ml_model_runs") as batch_op:
            for name, col in missing_ml:
                batch_op.add_column(col)
                if name == "organization_id":
                    batch_op.create_index("ix_ml_model_runs_organization_id", ["organization_id"], unique=False)

    # Advanced MLOps tables
    if not _has_table(bind, "feature_set_versions"):
        op.create_table(
            "feature_set_versions",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=True),
            sa.Column("task_type", sa.String(length=50), nullable=False),
            sa.Column("version", sa.String(length=32), nullable=False),
            sa.Column("schema_hash", sa.String(length=64), nullable=False),
            sa.Column("features_json", sa.JSON(), nullable=False),
            sa.Column("transformations_json", sa.JSON(), nullable=False),
            sa.Column("stats_json", sa.JSON(), nullable=True),
            sa.Column("dataset_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["dataset_id"], ["datasets.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("feature_set_versions") as batch_op:
            batch_op.create_index("ix_feature_set_versions_id", ["id"], unique=False)
            batch_op.create_index("ix_feature_set_versions_organization_id", ["organization_id"], unique=False)
            batch_op.create_index("ix_feature_set_versions_task_type", ["task_type"], unique=False)
            batch_op.create_index("ix_feature_set_versions_schema_hash", ["schema_hash"], unique=False)

    if not _has_table(bind, "model_alerts"):
        op.create_table(
            "model_alerts",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=True),
            sa.Column("task_type", sa.String(length=50), nullable=False),
            sa.Column("model_run_id", sa.Integer(), nullable=True),
            sa.Column("monitoring_report_id", sa.Integer(), nullable=True),
            sa.Column("alert_type", sa.String(length=64), nullable=False),
            sa.Column("severity", sa.String(length=20), server_default="warning", nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("metrics_json", sa.JSON(), nullable=True),
            sa.Column("status", sa.String(length=30), server_default="open", nullable=False),
            sa.Column("acknowledged_by_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["model_run_id"], ["ml_model_runs.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["monitoring_report_id"], ["monitoring_reports.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["acknowledged_by_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("model_alerts") as batch_op:
            batch_op.create_index("ix_model_alerts_id", ["id"], unique=False)
            batch_op.create_index("ix_model_alerts_organization_id", ["organization_id"], unique=False)
            batch_op.create_index("ix_model_alerts_task_type", ["task_type"], unique=False)
            batch_op.create_index("ix_model_alerts_alert_type", ["alert_type"], unique=False)
            batch_op.create_index("ix_model_alerts_status", ["status"], unique=False)

    if not _has_table(bind, "inference_logs"):
        op.create_table(
            "inference_logs",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=True),
            sa.Column("task_type", sa.String(length=50), nullable=False),
            sa.Column("model_run_id", sa.Integer(), nullable=True),
            sa.Column("mode", sa.String(length=20), server_default="single", nullable=False),
            sa.Column("latency_ms", sa.Float(), nullable=False),
            sa.Column("prediction_value", sa.Float(), nullable=True),
            sa.Column("confidence_score", sa.Float(), nullable=True),
            sa.Column("skew_detected", sa.Boolean(), server_default=sa.text("false"), nullable=False),
            sa.Column("skew_details_json", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["model_run_id"], ["ml_model_runs.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("inference_logs") as batch_op:
            batch_op.create_index("ix_inference_logs_id", ["id"], unique=False)
            batch_op.create_index("ix_inference_logs_organization_id", ["organization_id"], unique=False)
            batch_op.create_index("ix_inference_logs_task_type", ["task_type"], unique=False)
            batch_op.create_index("ix_inference_logs_model_run_id", ["model_run_id"], unique=False)

    # RAG & GenAI tables
    if not _has_table(bind, "knowledge_documents"):
        op.create_table(
            "knowledge_documents",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=True),
            sa.Column("workspace_id", sa.Integer(), nullable=True),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("source_type", sa.String(length=50), server_default="upload", nullable=False),
            sa.Column("content_hash", sa.String(length=64), nullable=False),
            sa.Column("chunk_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("is_synthetic", sa.Boolean(), server_default=sa.text("false"), nullable=False),
            sa.Column("metadata_json", sa.JSON(), nullable=True),
            sa.Column("created_by_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("knowledge_documents") as batch_op:
            batch_op.create_index("ix_knowledge_documents_id", ["id"], unique=False)
            batch_op.create_index("ix_knowledge_documents_organization_id", ["organization_id"], unique=False)
            batch_op.create_index("ix_knowledge_documents_workspace_id", ["workspace_id"], unique=False)
            batch_op.create_index("ix_knowledge_documents_source_type", ["source_type"], unique=False)
            batch_op.create_index("ix_knowledge_documents_content_hash", ["content_hash"], unique=False)

    if not _has_table(bind, "document_chunks"):
        op.create_table(
            "document_chunks",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("document_id", sa.Integer(), nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=True),
            sa.Column("chunk_index", sa.Integer(), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("token_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("embedding_provider", sa.String(length=80), server_default="local_semantic_384", nullable=False),
            sa.Column("embedding_json", sa.JSON(), nullable=True),
            sa.Column("metadata_json", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["document_id"], ["knowledge_documents.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("document_chunks") as batch_op:
            batch_op.create_index("ix_document_chunks_id", ["id"], unique=False)
            batch_op.create_index("ix_document_chunks_document_id", ["document_id"], unique=False)
            batch_op.create_index("ix_document_chunks_organization_id", ["organization_id"], unique=False)

    if is_pg and not _has_column(bind, "document_chunks", "embedding_vec"):
        try:
            with bind.begin_nested():
                op.execute(sa.text("ALTER TABLE document_chunks ADD COLUMN embedding_vec vector(384)"))
        except Exception:
            pass

    if not _has_table(bind, "assistant_conversations"):
        op.create_table(
            "assistant_conversations",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("conversation_id", sa.String(length=64), nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=True),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(length=255), server_default="Analytics Session", nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("assistant_conversations") as batch_op:
            batch_op.create_index("ix_assistant_conversations_id", ["id"], unique=False)
            batch_op.create_index("ix_assistant_conversations_conversation_id", ["conversation_id"], unique=True)
            batch_op.create_index("ix_assistant_conversations_organization_id", ["organization_id"], unique=False)
            batch_op.create_index("ix_assistant_conversations_user_id", ["user_id"], unique=False)

    if not _has_table(bind, "assistant_messages"):
        op.create_table(
            "assistant_messages",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("conversation_id", sa.String(length=64), nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=True),
            sa.Column("role", sa.String(length=20), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("provider", sa.String(length=60), nullable=True),
            sa.Column("model", sa.String(length=100), nullable=True),
            sa.Column("citations_json", sa.JSON(), nullable=True),
            sa.Column("sql_executed", sa.Text(), nullable=True),
            sa.Column("hallucination_eval_json", sa.JSON(), nullable=True),
            sa.Column("latency_ms", sa.Float(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["conversation_id"], ["assistant_conversations.conversation_id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        with op.batch_alter_table("assistant_messages") as batch_op:
            batch_op.create_index("ix_assistant_messages_id", ["id"], unique=False)
            batch_op.create_index("ix_assistant_messages_conversation_id", ["conversation_id"], unique=False)
            batch_op.create_index("ix_assistant_messages_organization_id", ["organization_id"], unique=False)


def downgrade() -> None:
    for tbl in (
        "assistant_messages",
        "assistant_conversations",
        "document_chunks",
        "knowledge_documents",
        "inference_logs",
        "model_alerts",
        "feature_set_versions",
        "api_keys",
        "user_sessions",
    ):
        op.drop_table(tbl)

    with op.batch_alter_table("ml_model_runs") as batch_op:
        for col in (
            "approved_by_id",
            "hpo_summary_json",
            "training_schema_json",
            "model_card_json",
            "promotion_gate_json",
            "promotion_gate_passed",
            "lifecycle_stage",
            "feature_set_version",
            "organization_id",
            "artifact_storage_key",
            "artifact_sha256",
        ):
            batch_op.drop_column(col)

    with op.batch_alter_table("activity_logs") as batch_op:
        for col in ("status", "ip_address", "resource_id", "resource_type", "organization_id"):
            batch_op.drop_column(col)

    for tbl in ("prediction_results", "monitoring_reports", "etl_runs"):
        with op.batch_alter_table(tbl) as batch_op:
            batch_op.drop_column("organization_id")

    with op.batch_alter_table("datasets") as batch_op:
        batch_op.drop_column("workspace_id")
        batch_op.drop_column("organization_id")

    with op.batch_alter_table("users") as batch_op:
        for col in (
            "password_changed_at",
            "locked_until",
            "failed_login_attempts",
            "password_reset_expires_at",
            "password_reset_token_hash",
            "email_verification_expires_at",
            "email_verification_token_hash",
            "email_verified",
            "workspace_id",
            "organization_id",
        ):
            batch_op.drop_column(col)

    op.drop_table("workspaces")
    op.drop_table("organizations")
