"""SQLite persistence and access rules for the local ERP account module."""
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

ROLES = {"employee": "员工", "manager": "经理", "admin": "管理员"}
PASSWORD_ROUNDS = 600_000
SESSION_LIFETIME = 8 * 60 * 60

class InputError(ValueError):
    pass

def password_hash(value):
    if not 12 <= len(value) <= 128 or not value.strip():
        raise InputError("密码须包含 12 至 128 个字符。")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", value.encode(), salt, PASSWORD_ROUNDS)
    return salt.hex() + ":" + digest.hex()

def verify_password(value, encoded):
    if not 12 <= len(value) <= 128:
        return False
    salt, digest = encoded.split(":")
    attempt = hashlib.pbkdf2_hmac("sha256", value.encode(), bytes.fromhex(salt), PASSWORD_ROUNDS)
    return hmac.compare_digest(attempt, bytes.fromhex(digest))

def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()

def connect(path):
    db = sqlite3.connect(path, timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db

def initialize(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with closing(connect(path)) as db:
        db.executescript("BEGIN IMMEDIATE;\n" + schema + "\nCOMMIT;")

@contextmanager
def transaction(path, write=False):
    with closing(connect(path)) as db:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        with db:
            yield db

def audit(db, actor, event, entity, entity_id=None, detail=""):
    db.execute("INSERT INTO audit(at,actor_id,event,entity,entity_id,detail) VALUES(?,?,?,?,?,?)",
               (int(time.time()), actor, event, entity, entity_id, detail))

def required_text(value, label, limit=80):
    value = value.strip()
    if not value or len(value) > limit or any(ord(c) < 32 for c in value):
        raise InputError(f"{label}须为 1 至 {limit} 个有效字符。")
    return value

def username_value(value):
    value = value.strip()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{2,39}", value):
        raise InputError("登录名须为 3 至 40 位字母、数字、点、下划线或短横线。")
    return value

def create_account(db, employee_id, username, role, password, actor):
    username = username_value(username)
    if role not in ROLES:
        raise InputError("请选择有效的员工角色。")
    account = db.execute("INSERT INTO accounts(employee_id,username,password_hash,role) VALUES(?,?,?,?)",
                         (employee_id, username, password_hash(password), role)).lastrowid
    audit(db, actor, "创建账号", "accounts", account,
          f"登录名 {username}，角色 {ROLES[role]}，状态 启用")
    return account

def revoke_sessions(db, account_id):
    db.execute("DELETE FROM sessions WHERE account_id=?", (account_id,))

def update_account(db, account, username, role, enabled, actor):
    if account["role"] == "admin" and account["enabled"] and (role != "admin" or not enabled):
        if not db.execute("SELECT 1 FROM accounts WHERE id<>? AND role='admin' AND enabled=1", (account["id"],)).fetchone():
            raise InputError("系统必须保留至少一名启用的管理员。")
    username = username_value(username)
    if role not in ROLES:
        raise InputError("请选择有效的员工角色。")
    changes = []
    if account["username"] != username:
        changes.append(f"登录名 {account['username']} → {username}")
    if account["role"] != role:
        changes.append(f"角色 {ROLES[account['role']]} → {ROLES[role]}")
    if account["enabled"] != enabled:
        changes.append(f"状态 {'启用' if account['enabled'] else '停用'} → {'启用' if enabled else '停用'}")
    db.execute("UPDATE accounts SET username=?,role=?,enabled=? WHERE id=?", (username, role, enabled, account["id"]))
    if changes:
        revoke_sessions(db, account["id"])
    audit(db, actor, "更新账号", "accounts", account["id"], "，".join(changes) if changes else "未发生字段变更")

def change_password(db, account_id, password, must_change, actor):
    db.execute("UPDATE accounts SET password_hash=?,must_change=? WHERE id=?", (password_hash(password),must_change,account_id))
    revoke_sessions(db, account_id)
    audit(db, actor, "重置密码" if must_change else "修改密码", "accounts", account_id,
          "设置临时密码，要求下次登录时修改" if must_change else "账号密码已修改")

def new_session(db, account_id):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
    db.execute("INSERT INTO sessions VALUES(?,?,?,?)", (token_hash(token),account_id,secrets.token_urlsafe(32),now+SESSION_LIFETIME))
    return token

def current_account(db, token):
    if not token:
        return None
    return db.execute("""SELECT a.id,a.employee_id,a.username,a.role,a.must_change,e.name,e.department_id,s.csrf
      FROM sessions s JOIN accounts a ON a.id=s.account_id JOIN employees e ON e.id=a.employee_id
      WHERE s.token_hash=? AND s.expires>? AND a.enabled=1""",(token_hash(token),int(time.time()))).fetchone()

def employees_visible_to(db, account, employee_id=None):
    return db.execute("""WITH RECURSIVE reports(id) AS (
      SELECT :viewer UNION SELECT e.id FROM employees e JOIN reports r ON e.manager_id=r.id WHERE :role='manager')
      SELECT e.id,e.number,e.name,p.name position,d.name department,b.name branch
      FROM employees e JOIN departments d ON d.id=e.department_id JOIN branches b ON b.id=d.branch_id
      JOIN positions p ON p.id=e.position_id WHERE (:target IS NULL OR e.id=:target) AND
      (:role='admin' OR e.id IN(SELECT id FROM reports) OR (:role='manager' AND e.department_id=:department)) ORDER BY e.number""",
      {"viewer":account["employee_id"],"role":account["role"],"department":account["department_id"],"target":employee_id}).fetchall()

def validate_manager(db, employee_id, manager_id):
    if manager_id is None:
        return
    if employee_id is not None:
        found = db.execute("WITH RECURSIVE chain(id) AS (SELECT ? UNION SELECT e.manager_id FROM employees e JOIN chain c ON e.id=c.id WHERE e.manager_id IS NOT NULL) SELECT 1 FROM chain WHERE id=?",(manager_id,employee_id)).fetchone()
        if found:
            raise InputError("直属上级不能是本人或下属。")

def bootstrap(db, username, name, password):
    if db.execute("SELECT 1 FROM accounts").fetchone():
        raise InputError("已有账号，请在管理界面维护。")
    branch = db.execute("INSERT INTO branches(name) VALUES('总部')").lastrowid
    department = db.execute("INSERT INTO departments(name,branch_id) VALUES('管理部',?)",(branch,)).lastrowid
    position = db.execute("INSERT INTO positions(name) VALUES('系统管理员')").lastrowid
    employee = db.execute("INSERT INTO employees(number,name,department_id,position_id) VALUES('ADMIN-001',?,?,?)",(required_text(name,"姓名"),department,position)).lastrowid
    account = create_account(db,employee,username,"admin",password,None)
    db.execute("UPDATE accounts SET must_change=0 WHERE id=?",(account,))
