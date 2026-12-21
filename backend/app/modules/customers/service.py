from decimal import ROUND_HALF_UP, Decimal, localcontext

from fastapi import HTTPException
from sqlalchemy import column, func, insert, select, table, text, update
from sqlalchemy.exc import IntegrityError

from app.core.numbering import allocate, number_order
from app.modules.access.scope import detail, scoped
from app.modules.people.service import record, staff_relations

from .schemas import Contract

staff = table(
    "employees",
    column("id"),
    column("number"),
    column("name"),
    column("department_id"),
    column("manager_id"),
)
customers = table(
    "customers", column("id"), column("name"), column("owner_id"), column("revision")
)
contacts = table(
    "contacts",
    column("id"),
    column("customer_id"),
    column("name"),
    column("channel"),
    column("revision"),
)
contracts = table("contracts", *(column(key) for key in Contract.model_fields))


def owners(db, actor):
    rows = staff.alias("owner")
    return scoped(
        db,
        actor,
        select(rows.c.id, rows.c.number, rows.c.name),
        "customers.manage",
        staff_relations(rows, actor),
    )


def accessible(db, actor, resource=customers):
    allowed = owners(db, actor).subquery()
    base = customers.join(allowed, customers.c.owner_id == allowed.c.id)
    if resource is customers:
        return select(customers, allowed.c.name.label("owner")).select_from(base)
    return select(resource).select_from(
        base.join(resource, resource.c.customer_id == customers.c.id)
    )


def get_row(db, actor, resource, id, lock=False):
    query = accessible(db, actor, resource).where(resource.c.id == id)
    if lock:
        query = query.with_for_update(of=resource)
    return detail(db, query)._mapping


def page(db, query, paging):
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    columns = query.selected_columns
    order = number_order(columns.number) if "number" in columns else (columns.id,)
    items = (
        db.execute(
            query.order_by(*order)
            .limit(paging.page_size)
            .offset((paging.page - 1) * paging.page_size)
        )
        .mappings()
        .all()
    )
    return dict(items=items, total=total, **paging.model_dump())


def amounts(values):
    if values["starts_on"] > values["ends_on"]:
        raise HTTPException(422, "合同开始日期不能晚于结束日期。")
    gross, rate, tax = (Decimal(values[key]) for key in ("gross", "tax_rate", "tax"))
    if gross <= 0 or not 0 <= rate <= 1 or not 0 <= tax < gross:
        raise HTTPException(422, "含税金额应大于税额，税率应在 0 至 1 之间。")
    with localcontext() as context:
        context.prec = 40
        expected = (gross * rate / (1 + rate)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    if tax != expected:
        raise HTTPException(422, f"按含税金额和税率计算，税额应为 {expected}。")
    return dict(values, gross=gross, tax_rate=rate, tax=tax)


def persist(db, actor, request, resource, values, action, reason, old=None):
    if old is None:
        if resource is contracts:
            values["number"] = allocate(db, "contracts", values["number"])
        statement = insert(resource).values(**values)
    else:
        statement = (
            update(resource)
            .where(resource.c.id == old["id"])
            .values(**values, revision=old["revision"] + 1)
        )
    try:
        row = db.execute(statement.returning(*resource.c)).mappings().one()
    except IntegrityError as exc:
        if resource is contracts and exc.orig.sqlstate == "23505":
            raise HTTPException(409, "合同号已存在。") from exc
        raise
    if resource is contracts:
        db.execute(
            text("""INSERT INTO contract_revisions(contract_id,revision,actor_id,snapshot)
            VALUES (:id,:revision,:actor,CAST(:snapshot AS jsonb))"""),
            {
                "id": row["id"],
                "revision": row["revision"],
                "actor": actor,
                "snapshot": Contract.model_validate(row).model_dump_json(),
            },
        )
    if action == "customer.transfer":
        db.execute(
            text("""INSERT INTO customer_transfers(customer_id,revision,actor_id,previous_id,owner_id)
            VALUES (:id,:revision,:actor,:previous,:owner_id)"""),
            dict(row, actor=actor, previous=old["owner_id"]),
        )
    record(db, actor, request, resource.name, action, row, reason, old)
    db.commit()
    return row
