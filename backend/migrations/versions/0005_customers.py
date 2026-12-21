"""Customers, contacts and signed contract versions."""

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.execute("""
    INSERT INTO capabilities VALUES ('customers.manage','客户及基础合同管理');
    INSERT INTO role_capabilities(role,capability,scope,enabled) VALUES
      ('employee','customers.manage','self',false),
      ('pm','customers.manage','team',true),
      ('gm','customers.manage','company',true);
    CREATE TABLE customers (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        name text NOT NULL CHECK (btrim(name) <> ''),
        owner_id bigint NOT NULL REFERENCES employees(id),
        revision integer NOT NULL DEFAULT 1
    );
    CREATE INDEX customers_owner ON customers(owner_id);
    CREATE TABLE contacts (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        customer_id bigint NOT NULL REFERENCES customers(id),
        name text NOT NULL, channel text NOT NULL,
        revision integer NOT NULL DEFAULT 1
    );
    CREATE INDEX contacts_customer ON contacts(customer_id);
    CREATE TABLE contracts (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        customer_id bigint NOT NULL REFERENCES customers(id),
        number text UNIQUE NOT NULL CHECK (number=upper(btrim(number)) AND number<>''),
        starts_on date NOT NULL, ends_on date NOT NULL CHECK (ends_on >= starts_on),
        currency text NOT NULL CHECK (currency IN ('CNY','USD','EUR','HKD')),
        gross numeric(18,2) NOT NULL CHECK (gross>0),
        tax_rate numeric(9,6) NOT NULL CHECK (tax_rate BETWEEN 0 AND 1),
        tax numeric(18,2) NOT NULL CHECK (tax>=0 AND tax<gross),
        revision integer NOT NULL DEFAULT 1,
        UNIQUE(id,customer_id),
        CHECK ((tax-0.005)*(1+tax_rate) <= gross*tax_rate
           AND gross*tax_rate < (tax+0.005)*(1+tax_rate))
    );
    CREATE INDEX contracts_customer ON contracts(customer_id);
    CREATE TABLE customer_transfers (
        customer_id bigint REFERENCES customers(id), revision integer,
        previous_id bigint NOT NULL REFERENCES employees(id),
        owner_id bigint NOT NULL REFERENCES employees(id) CHECK (owner_id<>previous_id),
        actor_id bigint NOT NULL REFERENCES accounts(id),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        PRIMARY KEY(customer_id,revision)
    );
    CREATE TABLE contract_revisions (
        contract_id bigint REFERENCES contracts(id), revision integer,
        actor_id bigint NOT NULL REFERENCES accounts(id),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        snapshot jsonb NOT NULL, PRIMARY KEY(contract_id,revision)
    );
    """)


def downgrade():
    op.execute("""
    DROP TABLE contract_revisions, customer_transfers, contracts, contacts, customers;
    DELETE FROM role_capabilities WHERE capability='customers.manage';
    DELETE FROM capabilities WHERE code='customers.manage';
    """)
