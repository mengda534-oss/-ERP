"""Accounts and revocable sessions."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.execute("""
    CREATE TABLE accounts (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        username varchar(64) NOT NULL UNIQUE CHECK (username ~ '^[a-z0-9_.-]{1,64}$'),
        password_hash text NOT NULL,
        enabled boolean NOT NULL DEFAULT true,
        must_change_password boolean NOT NULL DEFAULT true,
        initial_admin boolean NOT NULL DEFAULT false,
        created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE UNIQUE INDEX one_initial_admin ON accounts(initial_admin) WHERE initial_admin;
    CREATE TABLE sessions (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        account_id bigint NOT NULL REFERENCES accounts(id),
        token_digest varchar(64) NOT NULL UNIQUE,
        created_at timestamptz NOT NULL DEFAULT now(),
        expires_at timestamptz NOT NULL,
        revoked_at timestamptz
    );
    CREATE INDEX sessions_account ON sessions(account_id);
    CREATE INDEX sessions_expiry ON sessions(expires_at);
    CREATE TABLE login_events (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        account_id bigint REFERENCES accounts(id),
        action varchar(32) NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX events_account_time ON login_events(account_id, created_at);
    CREATE FUNCTION invalidate_sessions() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        UPDATE sessions SET revoked_at = now() WHERE account_id = NEW.id AND revoked_at IS NULL;
        RETURN NEW;
    END $$;
    CREATE TRIGGER invalidate_sessions AFTER UPDATE ON accounts FOR EACH ROW
        WHEN (NOT NEW.enabled OR OLD.password_hash IS DISTINCT FROM NEW.password_hash)
        EXECUTE FUNCTION invalidate_sessions();
    """)


def downgrade():
    op.execute("DROP TRIGGER invalidate_sessions ON accounts")
    op.execute("DROP FUNCTION invalidate_sessions()")
    op.drop_table("login_events")
    op.drop_table("sessions")
    op.drop_table("accounts")
