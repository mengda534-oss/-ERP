"""Monthly settlements, manual income/cost sources, snapshots and correction versions."""

from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade():
    op.execute("""
    ALTER TABLE monthly_baselines
        ADD CONSTRAINT monthly_baselines_scope_identity UNIQUE(id,project_id,year,month);
    CREATE TABLE monthly_settlements (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        project_id bigint NOT NULL REFERENCES projects(id),
        year smallint NOT NULL CHECK(year BETWEEN 2000 AND 2200),
        month smallint NOT NULL CHECK(month BETWEEN 1 AND 12),
        version_no integer NOT NULL CHECK(version_no > 0),
        kind text NOT NULL CHECK(kind IN ('初始','更正')),
        status text NOT NULL DEFAULT '草稿'
            CHECK(status IN ('草稿','已确认','历史')),
        revision integer NOT NULL DEFAULT 1 CHECK(revision > 0),
        reason text NOT NULL DEFAULT '',
        baseline_id bigint,
        budget_version_no integer CHECK(budget_version_no IS NULL OR budget_version_no > 0),
        budget_revenue numeric(18,2) NOT NULL DEFAULT 0 CHECK(budget_revenue >= 0),
        budget_cost numeric(18,2) NOT NULL DEFAULT 0 CHECK(budget_cost >= 0),
        budget_gross numeric(18,2) NOT NULL DEFAULT 0,
        budget_margin numeric(9,2),
        threshold numeric(5,2) NOT NULL CHECK(threshold BETWEEN 0 AND 100),
        currency text NOT NULL,
        actual_revenue numeric(18,2) NOT NULL DEFAULT 0 CHECK(actual_revenue >= 0),
        actual_cost numeric(18,2) NOT NULL DEFAULT 0 CHECK(actual_cost >= 0),
        actual_gross numeric(18,2) NOT NULL DEFAULT 0,
        revenue_variance numeric(18,2) NOT NULL DEFAULT 0,
        cost_variance numeric(18,2) NOT NULL DEFAULT 0,
        gross_variance numeric(18,2) NOT NULL DEFAULT 0,
        actual_margin numeric(9,2),
        margin_variance numeric(9,2),
        income_record_count integer NOT NULL DEFAULT 0 CHECK(income_record_count >= 0),
        cost_record_count integer NOT NULL DEFAULT 0 CHECK(cost_record_count >= 0),
        created_by bigint NOT NULL REFERENCES accounts(id),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        confirmed_by bigint REFERENCES accounts(id),
        confirmed_at timestamptz,
        base_settlement_id bigint REFERENCES monthly_settlements(id),
        superseded_by_id bigint REFERENCES monthly_settlements(id),
        submission uuid NOT NULL,
        submission_fingerprint text NOT NULL,
        last_save_key uuid,
        last_save_fingerprint text,
        confirm_key uuid,
        confirm_fingerprint text,
        confirm_result jsonb,
        correction_key uuid,
        correction_fingerprint text,
        correction_result jsonb,
        UNIQUE(project_id,year,month,version_no),
        UNIQUE(created_by,submission),
        FOREIGN KEY(baseline_id,project_id,year,month)
            REFERENCES monthly_baselines(id,project_id,year,month),
        CHECK(budget_gross = budget_revenue - budget_cost),
        CHECK(actual_gross = actual_revenue - actual_cost),
        CHECK(revenue_variance = actual_revenue - budget_revenue),
        CHECK(cost_variance = actual_cost - budget_cost),
        CHECK(gross_variance = actual_gross - budget_gross),
        CHECK((confirmed_at IS NULL) = (confirmed_by IS NULL))
    );
    CREATE INDEX settlement_project_period
        ON monthly_settlements(project_id,year,month);
    CREATE INDEX settlement_baseline ON monthly_settlements(baseline_id);
    CREATE INDEX settlement_creator ON monthly_settlements(created_by);
    CREATE UNIQUE INDEX settlement_one_active_month
        ON monthly_settlements(project_id,year,month) WHERE status='已确认';
    CREATE UNIQUE INDEX settlement_one_draft_month
        ON monthly_settlements(project_id,year,month) WHERE status='草稿';
    CREATE UNIQUE INDEX settlement_last_save_key
        ON monthly_settlements(last_save_key) WHERE last_save_key IS NOT NULL;
    CREATE UNIQUE INDEX settlement_confirm_key
        ON monthly_settlements(confirm_key) WHERE confirm_key IS NOT NULL;
    CREATE UNIQUE INDEX settlement_correction_key
        ON monthly_settlements(correction_key) WHERE correction_key IS NOT NULL;
    CREATE TABLE settlement_lines (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        settlement_id bigint NOT NULL REFERENCES monthly_settlements(id) ON DELETE CASCADE,
        project_id bigint NOT NULL REFERENCES projects(id),
        year smallint NOT NULL CHECK(year BETWEEN 2000 AND 2200),
        month smallint NOT NULL CHECK(month BETWEEN 1 AND 12),
        category_code text NOT NULL REFERENCES cost_categories(code),
        attribution text NOT NULL CHECK(attribution IN ('软件','硬件','公共')),
        budget_amount numeric(18,2) NOT NULL DEFAULT 0 CHECK(budget_amount >= 0),
        actual_amount numeric(18,2) NOT NULL DEFAULT 0 CHECK(actual_amount >= 0),
        variance_amount numeric(18,2) NOT NULL DEFAULT 0,
        variance_reason text NOT NULL DEFAULT '',
        source_type text NOT NULL DEFAULT '人工'
            CHECK(source_type IN ('人工','工时','采购','费用','混合')),
        source_snapshot jsonb NOT NULL DEFAULT '[]'::jsonb,
        UNIQUE(settlement_id,category_code,attribution),
        CHECK(variance_amount = actual_amount - budget_amount)
    );
    CREATE INDEX settlement_line_project_period
        ON settlement_lines(project_id,year,month);
    CREATE INDEX settlement_line_category ON settlement_lines(category_code);
    CREATE TABLE project_income_records (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        settlement_id bigint NOT NULL REFERENCES monthly_settlements(id) ON DELETE CASCADE,
        project_id bigint NOT NULL REFERENCES projects(id),
        year smallint NOT NULL CHECK(year BETWEEN 2000 AND 2200),
        month smallint NOT NULL CHECK(month BETWEEN 1 AND 12),
        category_code text NOT NULL REFERENCES cost_categories(code),
        attribution text NOT NULL CHECK(attribution IN ('软件','硬件','公共')),
        amount numeric(18,2) NOT NULL CHECK(amount >= 0),
        source_type text NOT NULL DEFAULT '人工'
            CHECK(source_type IN ('人工','工时','采购','费用')),
        source_line_no integer NOT NULL CHECK(source_line_no > 0),
        source_reference text NOT NULL CHECK(length(btrim(source_reference)) > 0),
        reason text NOT NULL CHECK(length(btrim(reason)) > 0),
        created_by bigint NOT NULL REFERENCES accounts(id),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        UNIQUE(settlement_id,source_type,source_line_no)
    );
    CREATE INDEX income_record_project_period
        ON project_income_records(project_id,year,month);
    CREATE INDEX income_record_settlement ON project_income_records(settlement_id);
    CREATE TABLE project_cost_records (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        settlement_id bigint NOT NULL REFERENCES monthly_settlements(id) ON DELETE CASCADE,
        project_id bigint NOT NULL REFERENCES projects(id),
        year smallint NOT NULL CHECK(year BETWEEN 2000 AND 2200),
        month smallint NOT NULL CHECK(month BETWEEN 1 AND 12),
        category_code text NOT NULL REFERENCES cost_categories(code),
        attribution text NOT NULL CHECK(attribution IN ('软件','硬件','公共')),
        amount numeric(18,2) NOT NULL CHECK(amount >= 0),
        source_type text NOT NULL DEFAULT '人工'
            CHECK(source_type IN ('人工','工时','采购','费用')),
        source_line_no integer NOT NULL CHECK(source_line_no > 0),
        source_reference text NOT NULL CHECK(length(btrim(source_reference)) > 0),
        reason text NOT NULL CHECK(length(btrim(reason)) > 0),
        created_by bigint NOT NULL REFERENCES accounts(id),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        UNIQUE(settlement_id,source_type,source_line_no)
    );
    CREATE INDEX cost_record_project_period
        ON project_cost_records(project_id,year,month);
    CREATE INDEX cost_record_settlement ON project_cost_records(settlement_id);
    """)


def downgrade():
    op.execute("""
    DROP TABLE project_cost_records, project_income_records, settlement_lines,
        monthly_settlements;
    ALTER TABLE monthly_baselines DROP CONSTRAINT monthly_baselines_scope_identity;
    """)
