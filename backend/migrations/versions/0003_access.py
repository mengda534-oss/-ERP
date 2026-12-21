"""Scoped grants and audit history."""

from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.execute("""
    ALTER TABLE accounts ADD COLUMN revision integer NOT NULL DEFAULT 1;
    CREATE TABLE roles (code text PRIMARY KEY, name text UNIQUE NOT NULL,
        revision integer NOT NULL DEFAULT 1);
    CREATE TABLE capabilities (code text PRIMARY KEY, name text UNIQUE NOT NULL);
    CREATE TABLE account_roles (
        account_id bigint REFERENCES accounts(id), role text REFERENCES roles(code),
        PRIMARY KEY(account_id, role)
    );
    CREATE INDEX by_role ON account_roles(role, account_id);
    CREATE TABLE role_capabilities (
        role text REFERENCES roles(code), capability text REFERENCES capabilities(code),
        scope text NOT NULL CHECK(scope IN ('self','team','member','lead','company','direct')),
        enabled boolean NOT NULL DEFAULT true, PRIMARY KEY(role, capability)
    );
    CREATE INDEX by_capability ON role_capabilities(capability, role);
    CREATE TABLE audit_events (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        actor_id bigint NOT NULL REFERENCES accounts(id),
        action text NOT NULL, target_type text NOT NULL, target_id text NOT NULL,
        request_id text NOT NULL, reason text NOT NULL, revision integer NOT NULL,
        before jsonb NOT NULL, after jsonb NOT NULL
    );
    CREATE INDEX audit_target ON audit_events(target_type, target_id, id);
    CREATE INDEX audit_actor ON audit_events(actor_id, id);
    CREATE INDEX audit_time ON audit_events(created_at, id);
    CREATE INDEX audit_request ON audit_events(request_id);
    INSERT INTO roles(code,name) VALUES ('employee','普通员工'),('pm','项目经理'),
        ('gm','总经理'),('finance','财务人员'),('admin','系统管理员');
    INSERT INTO capabilities VALUES
        ('time.submit','填报工时'),
        ('expense.submit','提交费用'),
        ('people.read','人员查看'),
        ('project.read','项目查看'),
        ('project.edit','项目维护'),
        ('budget.edit','预算编制'),
        ('budget.confirm','预算确认'),
        ('settlement.edit','月度决算录入'),
        ('settlement.confirm','月度决算确认'),
        ('cost.read','项目成本查看'),
        ('margin.read','毛利及经营数据查看'),
        ('warning.read','经营预警查看'),
        ('warning.explain','经营预警说明'),
        ('approval.review','审批'),
        ('settlement.correct','决算更正'),
        ('threshold.edit','毛利警戒线配置'),
        ('warning.ack','经营预警知悉'),
        ('rate.read','人力费率查看'),
        ('rate.edit','人力费率维护'),
        ('accounts.manage','账号与角色管理'),
        ('permissions.manage','权限配置'),
        ('audit.read','审计查询');
    INSERT INTO role_capabilities(role,capability,scope,enabled) VALUES
        ('employee','time.submit','self',true),
        ('employee','expense.submit','self',true),
        ('employee','people.read','self',true),
        ('employee','project.read','member',true),
        ('pm','time.submit','self',true),
        ('pm','expense.submit','self',true),
        ('pm','people.read','team',true),
        ('pm','project.read','lead',true),
        ('pm','project.edit','lead',true),
        ('pm','budget.edit','lead',true),
        ('pm','budget.confirm','lead',true),
        ('pm','settlement.edit','lead',true),
        ('pm','settlement.confirm','lead',true),
        ('pm','cost.read','lead',true),
        ('pm','margin.read','lead',true),
        ('pm','warning.read','lead',true),
        ('pm','warning.explain','lead',true),
        ('pm','approval.review','lead',true),
        ('pm','settlement.correct','lead',false),
        ('pm','threshold.edit','lead',false),
        ('gm','project.read','company',true),
        ('gm','people.read','company',true),
        ('gm','cost.read','company',true),
        ('gm','margin.read','company',true),
        ('gm','warning.read','company',true),
        ('gm','warning.ack','company',true),
        ('gm','threshold.edit','company',true),
        ('gm','rate.read','company',false),
        ('finance','project.read','member',true),
        ('finance','budget.edit','member',true),
        ('finance','settlement.edit','member',true),
        ('finance','cost.read','member',true),
        ('finance','margin.read','member',true),
        ('finance','warning.read','member',true),
        ('finance','settlement.correct','member',false),
        ('finance','rate.read','company',true),
        ('finance','rate.edit','company',true),
        ('admin','accounts.manage','company',true),
        ('admin','permissions.manage','company',true),
        ('admin','audit.read','company',true);
    INSERT INTO account_roles SELECT id,'admin' FROM accounts WHERE initial_admin;

    CREATE FUNCTION guard_admin() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        PERFORM pg_advisory_xact_lock(5005);
        IF NOT EXISTS (SELECT FROM accounts a JOIN account_roles r ON a.id=r.account_id
                       WHERE a.enabled AND r.role='admin') THEN
            RAISE EXCEPTION 'last administrator' USING ERRCODE='23514';
        END IF;
        RETURN NULL;
    END $$;
    CREATE TRIGGER guard_admin AFTER UPDATE OF enabled ON accounts FOR EACH ROW
        WHEN (OLD.enabled AND NOT NEW.enabled) EXECUTE FUNCTION guard_admin();
    CREATE TRIGGER guard_role AFTER DELETE OR UPDATE ON account_roles FOR EACH ROW
        WHEN (OLD.role='admin') EXECUTE FUNCTION guard_admin();
    """)


def downgrade():
    op.execute("""
    DROP TABLE audit_events, role_capabilities, account_roles, capabilities, roles;
    DROP TRIGGER guard_admin ON accounts;
    DROP FUNCTION guard_admin();
    ALTER TABLE accounts DROP COLUMN revision;
    """)
