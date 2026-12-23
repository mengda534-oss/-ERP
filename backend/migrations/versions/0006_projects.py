"""Project plans, assignments and immutable revisions."""

from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade():
    op.execute("""
    CREATE TABLE stage_templates (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        name text UNIQUE NOT NULL, stages text[] NOT NULL CHECK(cardinality(stages)>0),
        actor_id bigint REFERENCES accounts(id), created_at timestamptz NOT NULL DEFAULT now()
    );
    INSERT INTO stage_templates(name,stages) VALUES
      ('软件定制',ARRAY['需求分析','设计开发','测试','验收']),
      ('开发服务',ARRAY['需求确认','迭代交付','验收']),
      ('系统集成',ARRAY['方案设计','采购部署','联调','验收']);
    CREATE TABLE projects (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        number text NOT NULL UNIQUE, name text NOT NULL, kind text NOT NULL,
        customer_id bigint NOT NULL, contract_id bigint NOT NULL, contract_revision integer NOT NULL,
        FOREIGN KEY(contract_id,customer_id) REFERENCES contracts(id,customer_id),
        FOREIGN KEY(contract_id,contract_revision) REFERENCES contract_revisions(contract_id,revision),
        starts_on date NOT NULL, ends_on date NOT NULL CHECK(ends_on>=starts_on),
        hours numeric(10,2) NOT NULL CHECK(hours>0),
        threshold numeric(5,2) NOT NULL CHECK(threshold BETWEEN 0 AND 100),
        lead_id bigint NOT NULL REFERENCES employees(id),
        template_id bigint NOT NULL REFERENCES stage_templates(id),
        status text NOT NULL DEFAULT '待编预算', revision integer NOT NULL DEFAULT 1,
        creator_id bigint NOT NULL REFERENCES accounts(id), submission uuid NOT NULL,
        payload jsonb NOT NULL, UNIQUE(creator_id,submission)
    );
    CREATE INDEX project_lead ON projects(lead_id);
    CREATE INDEX project_contract ON projects(contract_id);
    CREATE TABLE project_members (
        project_id bigint REFERENCES projects(id), employee_id bigint REFERENCES employees(id),
        PRIMARY KEY(project_id,employee_id)
    );
    CREATE INDEX member_projects ON project_members(employee_id);
    CREATE TABLE project_stages (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        project_id bigint NOT NULL REFERENCES projects(id), name text NOT NULL,
        starts_on date NOT NULL, ends_on date NOT NULL CHECK(ends_on>=starts_on),
        owner_id bigint NOT NULL REFERENCES employees(id), done boolean NOT NULL DEFAULT false
    );
    CREATE INDEX stages_project ON project_stages(project_id);
    CREATE TABLE milestones (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        stage_id bigint NOT NULL REFERENCES project_stages(id), name text NOT NULL,
        due_on date NOT NULL, owner_id bigint NOT NULL REFERENCES employees(id),
        done boolean NOT NULL DEFAULT false
    );
    CREATE INDEX milestone_stage ON milestones(stage_id);
    CREATE TABLE project_history (
        project_id bigint REFERENCES projects(id), revision integer,
        actor_id bigint NOT NULL REFERENCES accounts(id), reason text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(), snapshot jsonb NOT NULL,
        PRIMARY KEY(project_id,revision)
    );
    CREATE TABLE handovers (
        project_id bigint, revision integer, PRIMARY KEY(project_id,revision),
        FOREIGN KEY(project_id,revision) REFERENCES project_history(project_id,revision),
        previous_id bigint NOT NULL REFERENCES employees(id), lead_id bigint NOT NULL REFERENCES employees(id),
        keep_previous boolean NOT NULL, transferred integer NOT NULL
    );
    """)


def downgrade():
    op.execute("""DROP TABLE handovers,project_history,milestones,project_stages,
        project_members,projects,stage_templates""")
