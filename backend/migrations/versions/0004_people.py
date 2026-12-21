"""Single enterprise, staff and assignment snapshots."""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.execute("""
    CREATE TABLE companies (
        id integer PRIMARY KEY DEFAULT 1 CHECK(id=1), name text NOT NULL,
        revision integer NOT NULL DEFAULT 1);
    CREATE TABLE branches (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        company_id integer NOT NULL DEFAULT 1 REFERENCES companies(id),
        name text UNIQUE NOT NULL, revision integer NOT NULL DEFAULT 1);
    CREATE TABLE departments (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        company_id integer NOT NULL DEFAULT 1 REFERENCES companies(id),
        branch_id bigint REFERENCES branches(id), name text NOT NULL,
        revision integer NOT NULL DEFAULT 1);
    CREATE UNIQUE INDEX department_name ON departments(coalesce(branch_id,0),name);
    CREATE TABLE positions (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        company_id integer NOT NULL DEFAULT 1 REFERENCES companies(id),
        name text UNIQUE NOT NULL, revision integer NOT NULL DEFAULT 1,
        role text NOT NULL REFERENCES roles(code) CHECK(role <> 'admin'));
    CREATE TABLE employees (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        number text NOT NULL UNIQUE, name text NOT NULL,
        department_id bigint NOT NULL REFERENCES departments(id),
        position_id bigint NOT NULL REFERENCES positions(id),
        manager_id bigint REFERENCES employees(id) CHECK(manager_id <> id),
        account_id bigint UNIQUE REFERENCES accounts(id), revision integer NOT NULL DEFAULT 1);
    CREATE INDEX reports ON employees(manager_id);
    CREATE INDEX colleagues ON employees(department_id);
    CREATE TABLE assignment_history (
        employee_id bigint REFERENCES employees(id), revision integer,
        actor_id bigint NOT NULL REFERENCES accounts(id),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        department_id bigint NOT NULL REFERENCES departments(id),
        position_id bigint NOT NULL REFERENCES positions(id),
        manager_id bigint REFERENCES employees(id),
        department text NOT NULL, position text NOT NULL, manager text,
        PRIMARY KEY(employee_id,revision));
    """)


def downgrade():
    op.execute(
        "DROP TABLE assignment_history,employees,positions,departments,branches,companies"
    )
