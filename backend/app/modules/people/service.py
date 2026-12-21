from fastapi import HTTPException
from sqlalchemy import case, column, select, table, text
from sqlalchemy.exc import IntegrityError

from app.core.numbering import allocate
from app.modules.access.scope import Relations, scoped
from app.modules.access.service import audit, check_revision, grants
from app.modules.auth.service import hasher, matches

from .schemas import EmployeeCreate, Reset

# Snapshot names as well as IDs so that renaming a unit preserves earlier attribution.
ASSIGNMENT = """SELECT e.*,concat_ws(' / ',b.name,d.name) department,p.name position,
    m.name manager,p.role,a.username,a.enabled,a.revision account_revision
    FROM employees e JOIN departments d ON d.id=e.department_id
    LEFT JOIN branches b ON b.id=d.branch_id JOIN positions p ON p.id=e.position_id
    LEFT JOIN employees m ON m.id=e.manager_id LEFT JOIN accounts a ON a.id=e.account_id"""


def visible(db, actor):
    admin = "accounts.manage" in grants(db, actor).capabilities
    fields = [
        "id",
        "number",
        "name",
        "department",
        "position",
        "revision",
        "department_id",
        "manager_id",
        "manager",
    ]
    if admin:
        fields.extend(
            ["position_id", "account_id", "username", "enabled", "account_revision"]
        )
    rows = text(ASSIGNMENT).columns(*(column(key) for key in fields)).subquery("staff")
    if admin:
        return select(rows)
    allowed = scoped(
        db, actor, select(rows.c.id), "people.read", staff_relations(rows, actor)
    ).cte("allowed")
    ids = select(allowed.c.id)
    manager = case((rows.c.manager_id.in_(ids), rows.c.manager)).label("manager")
    return select(
        rows.c.id,
        rows.c.number,
        rows.c.name,
        rows.c.department,
        rows.c.position,
        rows.c.revision,
        manager,
    ).where(rows.c.id.in_(ids))


def staff_relations(rows, actor):
    employees = table(
        "employees",
        column("id"),
        column("account_id"),
        column("department_id"),
        column("manager_id"),
    )
    me = select(employees).where(employees.c.account_id == actor).cte("me")
    direct = select(employees.c.id).where(employees.c.manager_id.in_(select(me.c.id)))
    reports = direct.cte("reports", recursive=True)
    reports = reports.union(
        select(employees.c.id).join(reports, employees.c.manager_id == reports.c.id)
    )
    return Relations(
        own=rows.c.id.in_(select(me.c.id)),
        department=rows.c.department_id.in_(select(me.c.department_id)),
        direct=rows.c.id.in_(direct),
        indirect=rows.c.id.in_(select(reports.c.id)),
    )


def execute(db, sql, params):
    try:
        return db.execute(text(sql), params).mappings().one()
    except IntegrityError as exc:
        if exc.orig.sqlstate == "23505":
            raise HTTPException(409, "名称、工号或账号已存在或已关联。") from exc
        if exc.orig.sqlstate == "23514":
            raise HTTPException(422, "请检查组织与汇报关系。") from exc
        if exc.orig.sqlstate == "23503":
            raise HTTPException(422, "请检查公司、所属机构和任职关联。") from exc
        raise


def record(db, actor, request, kind, action, row, reason, before=None):
    def summary(item):
        if not item:
            return {}
        values = dict(item)
        if values.get("role"):
            values["roles"] = [values["role"]]
        return values

    audit(
        db,
        actor=actor,
        request_id=request.state.request_id,
        action=action,
        target_type=kind,
        target_id=str(row["id"]),
        revision=row["revision"],
        reason=reason,
        before=summary(before),
        after=summary(row),
    )


def save_employee(db, actor, request, data, employee_id=None):
    old = None
    reason = "岗位调整"
    if isinstance(data, EmployeeCreate):
        values = data.model_dump(exclude={"account"})
        values["number"] = allocate(db, "employees", data.number)
    else:
        old = (
            db.execute(
                text(ASSIGNMENT + " WHERE e.id=:id FOR UPDATE OF e"),
                {"id": employee_id},
            )
            .mappings()
            .one_or_none()
        )
        check_revision(old and old["revision"], data)
        reason = data.reason
        changes = data.model_dump(
            exclude_unset=True, exclude={"revision", "reason", "account"}
        )
        if old["account_id"] and ("account_id" in changes or data.account):
            raise HTTPException(409, "已绑定的账号不能换绑。")
        values = {**old, **changes}
        if not all(values[k] for k in ("name", "department_id", "position_id")):
            raise HTTPException(422, "姓名、部门和岗位必填。")
        if values["manager_id"] and db.scalar(
            text("""WITH RECURSIVE chain AS (
            SELECT id,manager_id FROM employees WHERE id=:manager_id
            UNION SELECT e.id,e.manager_id FROM employees e JOIN chain c ON c.manager_id=e.id)
            SELECT EXISTS(SELECT FROM chain WHERE id=:id)"""),
            values,
        ):
            raise HTTPException(422, "直属上级不能是本人或下属。")
    if data.account:
        if values["account_id"]:
            raise HTTPException(422, "创建和关联账号只能选一项。")
        account = execute(
            db,
            "INSERT INTO accounts(username,password_hash) VALUES (:username,:hash) RETURNING id,revision,enabled,must_change_password",
            {
                "username": data.account.username,
                "hash": hasher.hash(data.account.password.get_secret_value()),
            },
        )
        values["account_id"] = account["id"]
        record(db, actor, request, "account", "account.create", account, reason)
    elif data.account_id and not db.scalar(
        text("SELECT enabled FROM accounts WHERE id=:id FOR UPDATE"),
        {"id": data.account_id},
    ):
        raise HTTPException(422, "请选择启用的账号。")
    if old:
        sql = """UPDATE employees SET name=:name,department_id=:department_id,position_id=:position_id,
        manager_id=:manager_id,account_id=:account_id,revision=revision+1 WHERE id=:id RETURNING id"""
    else:
        sql = """INSERT INTO employees(number,name,department_id,position_id,manager_id,account_id)
        VALUES (:number,:name,:department_id,:position_id,:manager_id,:account_id) RETURNING id"""
    key = execute(db, sql, values)
    row = db.execute(text(ASSIGNMENT + " WHERE e.id=:id"), key).mappings().one()
    if not old or any(
        old[k] != row[k] for k in ("department_id", "position_id", "manager_id")
    ):
        db.execute(
            text("""INSERT INTO assignment_history
        (employee_id,revision,actor_id,department_id,position_id,manager_id,department,position,manager)
        VALUES (:id,:revision,:actor,:department_id,:position_id,:manager_id,:department,:position,:manager)"""),
            dict(row, actor=actor),
        )
    record(
        db,
        actor,
        request,
        "employee",
        "employee.update" if old else "employee.create",
        row,
        reason,
        old,
    )
    db.commit()
    return {"id": row["id"], "revision": row["revision"], "number": row["number"]}


def change_account(db, actor, request, id, data):
    params = {"id": id}
    old = (
        db.execute(text("SELECT * FROM accounts WHERE id=:id FOR UPDATE"), params)
        .mappings()
        .one_or_none()
    )
    check_revision(old and old["revision"], data)
    if not old["enabled"]:
        raise HTTPException(409, "账号已停用。")
    if isinstance(data, Reset):
        password = data.password.get_secret_value()
        if matches(old["password_hash"], password):
            raise HTTPException(422, "临时密码须与当前密码不同。")
        params["hash"] = hasher.hash(password)
        update = "password_hash=:hash,must_change_password=true"
        action = "account.reset"
    else:
        if not db.scalar(
            text("""SELECT EXISTS(SELECT FROM accounts a JOIN account_roles r ON r.account_id=a.id
            WHERE a.enabled AND r.role='admin' AND a.id<>:id)"""),
            params,
        ):
            raise HTTPException(409, "请至少保留一位启用的系统管理员。")
        update = "enabled=false"
        action = "account.disable"
    row = execute(
        db,
        f"UPDATE accounts SET {update},revision=revision+1 WHERE id=:id RETURNING id,revision,enabled,must_change_password",
        params,
    )
    record(db, actor, request, "account", action, row, data.reason, old)
    db.commit()
    return dict(row)
