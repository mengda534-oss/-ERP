CREATE TABLE IF NOT EXISTS company(id INTEGER PRIMARY KEY CHECK(id=1),name TEXT NOT NULL);
INSERT OR IGNORE INTO company VALUES(1,'伍德');
CREATE TABLE IF NOT EXISTS branches(id INTEGER PRIMARY KEY,name TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS departments(id INTEGER PRIMARY KEY,name TEXT NOT NULL,branch_id INTEGER NOT NULL REFERENCES branches(id),UNIQUE(branch_id,name));
CREATE TABLE IF NOT EXISTS positions(id INTEGER PRIMARY KEY,name TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY,number TEXT NOT NULL COLLATE NOCASE UNIQUE,name TEXT NOT NULL,department_id INTEGER NOT NULL REFERENCES departments(id),position_id INTEGER NOT NULL REFERENCES positions(id),manager_id INTEGER REFERENCES employees(id));
CREATE INDEX IF NOT EXISTS employee_department ON employees(department_id);
CREATE INDEX IF NOT EXISTS employee_manager ON employees(manager_id);
CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY,employee_id INTEGER NOT NULL UNIQUE REFERENCES employees(id),username TEXT NOT NULL COLLATE NOCASE UNIQUE,password_hash TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN('employee','manager','admin')),enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN(0,1)),must_change INTEGER NOT NULL DEFAULT 1 CHECK(must_change IN(0,1)));
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES accounts(id),csrf TEXT NOT NULL,expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,at INTEGER NOT NULL,actor_id INTEGER REFERENCES accounts(id),event TEXT NOT NULL,entity TEXT NOT NULL,entity_id INTEGER,detail TEXT NOT NULL DEFAULT '');

CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES employees(id),
    name TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS customers_owner ON customers(owner_id);

CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    name TEXT NOT NULL,
    position TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS contacts_customer ON contacts(customer_id);

CREATE TABLE IF NOT EXISTS opportunities (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    name TEXT NOT NULL,
    stage TEXT NOT NULL CHECK(stage IN ('lead','following','negotiating','won','lost')),
    notes TEXT NOT NULL DEFAULT '',
    UNIQUE(id, customer_id)
);
CREATE INDEX IF NOT EXISTS opportunities_customer ON opportunities(customer_id);

CREATE TABLE IF NOT EXISTS quotes (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    opportunity_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK(amount_cents >= 0),
    currency TEXT NOT NULL,
    tax_bps INTEGER NOT NULL CHECK(tax_bps BETWEEN 0 AND 10000),
    status TEXT NOT NULL CHECK(status IN ('draft','sent','accepted','rejected')),
    valid_until TEXT NOT NULL DEFAULT '',
    FOREIGN KEY(opportunity_id, customer_id) REFERENCES opportunities(id, customer_id)
);
CREATE INDEX IF NOT EXISTS quotes_opportunity ON quotes(opportunity_id);

CREATE TABLE IF NOT EXISTS contracts (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    opportunity_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    number TEXT NOT NULL DEFAULT '',
    amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
    currency TEXT NOT NULL,
    tax_bps INTEGER NOT NULL CHECK(tax_bps BETWEEN 0 AND 10000),
    starts_on TEXT NOT NULL,
    ends_on TEXT NOT NULL CHECK(ends_on >= starts_on),
    terms TEXT NOT NULL DEFAULT '',
    FOREIGN KEY(opportunity_id, customer_id) REFERENCES opportunities(id, customer_id)
);
CREATE INDEX IF NOT EXISTS contracts_opportunity ON contracts(opportunity_id);

CREATE TABLE IF NOT EXISTS payment_milestones (
    id INTEGER PRIMARY KEY,
    contract_id INTEGER NOT NULL REFERENCES contracts(id),
    name TEXT NOT NULL,
    due_on TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK(amount_cents > 0)
);
CREATE INDEX IF NOT EXISTS payment_milestones_contract ON payment_milestones(contract_id);
CREATE INDEX IF NOT EXISTS audit_entity ON audit(entity, entity_id, id);

CREATE TABLE IF NOT EXISTS project_templates (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    stages TEXT NOT NULL
);
INSERT INTO project_templates(name, stages)
SELECT '标准交付', '项目启动' || char(10) || '实施交付' || char(10) || '验收'
WHERE NOT EXISTS (SELECT 1 FROM project_templates);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY,
    contract_id INTEGER NOT NULL REFERENCES contracts(id),
    name TEXT NOT NULL,
    owner_id INTEGER NOT NULL REFERENCES employees(id),
    planned_hundredths INTEGER NOT NULL CHECK(planned_hundredths >= 0),
    status TEXT NOT NULL CHECK(status IN ('planned','active','paused','done'))
);
CREATE INDEX IF NOT EXISTS projects_contract ON projects(contract_id);
CREATE INDEX IF NOT EXISTS projects_owner ON projects(owner_id);

CREATE TABLE IF NOT EXISTS project_members (
    project_id INTEGER NOT NULL REFERENCES projects(id),
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    PRIMARY KEY(project_id, employee_id)
);
CREATE INDEX IF NOT EXISTS project_members_employee ON project_members(employee_id, project_id);

CREATE TABLE IF NOT EXISTS project_stages (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    sequence INTEGER NOT NULL,
    name TEXT NOT NULL,
    owner_id INTEGER NOT NULL REFERENCES employees(id),
    status TEXT NOT NULL DEFAULT 'planned' CHECK(status IN ('planned','active','paused','done')),
    UNIQUE(project_id, sequence)
);

CREATE TABLE IF NOT EXISTS project_milestones (
    id INTEGER PRIMARY KEY,
    stage_id INTEGER NOT NULL REFERENCES project_stages(id),
    name TEXT NOT NULL,
    due_on TEXT NOT NULL,
    owner_id INTEGER NOT NULL REFERENCES employees(id),
    status TEXT NOT NULL CHECK(status IN ('planned','active','paused','done'))
);
CREATE INDEX IF NOT EXISTS project_milestones_stage ON project_milestones(stage_id, due_on);

CREATE TABLE IF NOT EXISTS timesheets (
    id INTEGER PRIMARY KEY,
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    project_id INTEGER NOT NULL REFERENCES projects(id),
    week_start TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('submitted', 'returned', 'approved')),
    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision > 0),
    UNIQUE(employee_id, project_id, week_start)
);
CREATE INDEX IF NOT EXISTS timesheets_project ON timesheets(project_id, status);

CREATE TABLE IF NOT EXISTS time_entries (
    sheet_id INTEGER NOT NULL REFERENCES timesheets(id),
    work_date TEXT NOT NULL,
    description TEXT NOT NULL,
    hundredths INTEGER NOT NULL CHECK(hundredths BETWEEN 1 AND 2400),
    PRIMARY KEY(sheet_id, work_date)
);
CREATE INDEX IF NOT EXISTS time_entries_date ON time_entries(work_date);

-- Shared source for project actuals, monthly totals and labor costing.
CREATE VIEW IF NOT EXISTS approved_project_hours AS
SELECT s.id AS sheet_id, s.project_id, s.employee_id, t.work_date, t.hundredths
FROM timesheets s JOIN time_entries t ON t.sheet_id=s.id
WHERE s.status='approved';
