"""Project budgets, monthly allocations, frozen baselines and confirmation ledger."""

from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade():
    op.execute("""
    CREATE TABLE cost_categories (
        code text PRIMARY KEY,
        name text NOT NULL,
        category text NOT NULL CHECK(category IN ('收入','成本')),
        sort_order integer NOT NULL UNIQUE,
        enabled boolean NOT NULL DEFAULT true
    );
    INSERT INTO cost_categories(code,name,category,sort_order) VALUES
      ('software_revenue','软件收入','收入',10),
      ('hardware_revenue','硬件收入','收入',20),
      ('other_revenue','其他收入','收入',30),
      ('labor','人力成本','成本',110),
      ('hardware_purchase','硬件采购','成本',120),
      ('software_purchase','软件采购','成本',130),
      ('outsourcing','外包成本','成本',140),
      ('travel','差旅费用','成本',150),
      ('other_cost','其他成本','成本',160);
    CREATE TABLE project_budgets (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        project_id bigint NOT NULL UNIQUE REFERENCES projects(id),
        created_by bigint NOT NULL REFERENCES accounts(id),
        created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE TABLE budget_versions (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        budget_id bigint NOT NULL REFERENCES project_budgets(id),
        project_id bigint NOT NULL REFERENCES projects(id),
        version_no integer NOT NULL CHECK(version_no > 0),
        kind text NOT NULL CHECK(kind IN ('初始','调整')),
        status text NOT NULL DEFAULT '草稿'
            CHECK(status IN ('草稿','执行中','已确认','历史')),
        revision integer NOT NULL DEFAULT 1 CHECK(revision > 0),
        reason text NOT NULL DEFAULT '',
        base_version_id bigint REFERENCES budget_versions(id),
        fork_from_id bigint REFERENCES budget_versions(id),
        actor_id bigint NOT NULL REFERENCES accounts(id),
        creator_id bigint NOT NULL REFERENCES accounts(id),
        submission uuid NOT NULL,
        submission_fingerprint text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        confirmed_at timestamptz,
        contract_id bigint NOT NULL,
        contract_revision integer NOT NULL,
        currency text NOT NULL,
        threshold numeric(5,2) NOT NULL CHECK(threshold BETWEEN 0 AND 100),
        affected_months text[],
        before_revenue numeric(18,2),
        after_revenue numeric(18,2),
        before_cost numeric(18,2),
        after_cost numeric(18,2),
        last_save_key uuid,
        last_save_fingerprint text,
        UNIQUE(budget_id,version_no),
        UNIQUE(creator_id,submission),
        UNIQUE(id,project_id),
        FOREIGN KEY(contract_id,contract_revision) REFERENCES contract_revisions(contract_id,revision)
    );
    CREATE INDEX budget_version_project ON budget_versions(project_id);
    CREATE INDEX budget_version_actor ON budget_versions(actor_id);
    CREATE UNIQUE INDEX budget_last_save_key ON budget_versions(last_save_key)
        WHERE last_save_key IS NOT NULL;
    CREATE TABLE budget_lines (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        version_id bigint NOT NULL REFERENCES budget_versions(id) ON DELETE CASCADE,
        year smallint NOT NULL CHECK(year BETWEEN 2000 AND 2200),
        month smallint NOT NULL CHECK(month BETWEEN 1 AND 12),
        category_code text NOT NULL REFERENCES cost_categories(code),
        attribution text NOT NULL CHECK(attribution IN ('软件','硬件','公共')),
        amount numeric(18,2) NOT NULL CHECK(amount >= 0),
        UNIQUE(version_id,year,month,category_code,attribution)
    );
    CREATE INDEX budget_line_version_year ON budget_lines(version_id,year);
    CREATE TABLE monthly_baselines (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        project_id bigint NOT NULL REFERENCES projects(id),
        version_id bigint NOT NULL,
        year smallint NOT NULL CHECK(year BETWEEN 2000 AND 2200),
        month smallint NOT NULL CHECK(month BETWEEN 1 AND 12),
        revenue numeric(18,2) NOT NULL CHECK(revenue >= 0),
        cost numeric(18,2) NOT NULL CHECK(cost >= 0),
        gross numeric(18,2) NOT NULL,
        actor_id bigint NOT NULL REFERENCES accounts(id),
        confirmed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        UNIQUE(project_id,year,month),
        FOREIGN KEY(version_id,project_id) REFERENCES budget_versions(id,project_id),
        CHECK(gross = revenue - cost)
    );
    CREATE INDEX baseline_version ON monthly_baselines(version_id);
    CREATE INDEX baseline_project_year ON monthly_baselines(project_id,year);
    CREATE TABLE budget_confirmations (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        project_id bigint NOT NULL REFERENCES projects(id),
        version_id bigint NOT NULL REFERENCES budget_versions(id),
        idempotency_key uuid NOT NULL UNIQUE,
        scope text NOT NULL CHECK(scope IN ('月份','全部开放月份')),
        year smallint,
        month smallint,
        revision integer NOT NULL,
        actor_id bigint NOT NULL REFERENCES accounts(id),
        fingerprint text NOT NULL,
        result jsonb NOT NULL,
        created_at timestamptz NOT NULL DEFAULT clock_timestamp()
    );
    """)


def downgrade():
    op.execute("""
    DROP TABLE budget_confirmations,monthly_baselines,budget_lines,
        budget_versions,project_budgets,cost_categories
    """)
