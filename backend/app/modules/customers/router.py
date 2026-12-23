from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select, text

from app.core.numbering import NumberedResult, number_order
from app.modules.access.router import Page, Paging, lock_policy, require
from app.modules.access.scope import detail
from app.modules.access.service import check_revision
from app.modules.auth.router import Database
from app.modules.auth.schemas import ApiError
from app.modules.people.router import directory_reader
from app.modules.people.schemas import Id, Saved

from . import schemas as s
from .service import (
    accessible,
    amounts,
    contacts,
    contracts,
    customers,
    get_row,
    owners,
    page,
    persist,
)

router = APIRouter(
    prefix="/api/v1",
    tags=["客户合同"],
    responses={code: {"model": ApiError} for code in (401, 403, 404, 409, 422, 503)},
)
manage = require("customers.manage")
read = [Depends(directory_reader)]


@router.get("/customer-owners", dependencies=read)
def list_owners(db: Database, actor: int = manage) -> list[s.Owner]:
    query = owners(db, actor)
    return (
        db.execute(query.order_by(*number_order(query.selected_columns.number)))
        .mappings()
        .all()
    )


def check_owner(db, actor, id):
    allowed = owners(db, actor).subquery()
    detail(db, select(allowed).where(allowed.c.id == id))


@router.get("/customers", dependencies=read)
def list_customers(
    db: Database, paging: Paging, q: str = Query("", max_length=80), actor: int = manage
) -> Page[s.Customer]:
    query = accessible(db, actor).where(func.strpos(customers.c.name, q) > 0)
    return page(db, query, paging)


@router.get("/customers/{id}", dependencies=read)
def customer(id: Id, db: Database, actor: int = manage) -> s.Customer:
    return get_row(db, actor, customers, id)


@router.post("/customers", dependencies=read)
def create_customer(
    data: s.CustomerCreate, db: Database, request: Request, actor: int = manage
) -> Saved:
    check_owner(db, actor, data.owner_id)
    return persist(
        db, actor, request, customers, data.model_dump(), "customer.create", "客户建档"
    )


@router.patch("/customers/{id}", dependencies=read)
def rename(
    id: Id, data: s.Rename, db: Database, request: Request, actor: int = manage
) -> Saved:
    old = get_row(db, actor, customers, id, True)
    check_revision(old["revision"], data)
    return persist(
        db,
        actor,
        request,
        customers,
        {"name": data.name},
        "customer.update",
        "资料维护",
        old,
    )


@router.post("/customers/{id}/handover", dependencies=[Depends(lock_policy)])
def transfer(
    id: Id, data: s.Transfer, db: Database, request: Request, actor: int = manage
) -> Saved:
    old = get_row(db, actor, customers, id, True)
    check_revision(old["revision"], data)
    check_owner(db, actor, data.owner_id)
    if old["owner_id"] == data.owner_id:
        raise HTTPException(422, "请选择不同的负责人。")
    return persist(
        db,
        actor,
        request,
        customers,
        {"owner_id": data.owner_id},
        "customer.transfer",
        "负责人交接",
        old,
    )


@router.get("/customers/{id}/handovers", dependencies=read)
def transfers(id: Id, db: Database, actor: int = manage) -> list[s.Handover]:
    get_row(db, actor, customers, id)
    return (
        db.execute(
            text("""SELECT t.revision,t.previous_id,t.owner_id,t.actor_id,t.created_at,p.name previous,n.name owner
        FROM customer_transfers t JOIN employees p ON p.id=t.previous_id JOIN employees n ON n.id=t.owner_id
        WHERE customer_id=:id ORDER BY revision DESC"""),
            {"id": id},
        )
        .mappings()
        .all()
    )


@router.get("/contacts", dependencies=read)
def list_contacts(
    customer_id: Id, db: Database, actor: int = manage
) -> list[s.Contact]:
    get_row(db, actor, customers, customer_id)
    return (
        db.execute(
            accessible(db, actor, contacts)
            .where(contacts.c.customer_id == customer_id)
            .order_by(contacts.c.id)
        )
        .mappings()
        .all()
    )


@router.post("/contacts", dependencies=read)
def add_contact(
    data: s.ContactCreate, db: Database, request: Request, actor: int = manage
) -> Saved:
    get_row(db, actor, customers, data.customer_id)
    return persist(
        db, actor, request, contacts, data.model_dump(), "contact.create", "资料维护"
    )


@router.patch("/contacts/{id}", dependencies=read)
def edit_contact(
    id: Id, data: s.ContactEdit, db: Database, request: Request, actor: int = manage
) -> Saved:
    old = get_row(db, actor, contacts, id, True)
    check_revision(old["revision"], data)
    return persist(
        db,
        actor,
        request,
        contacts,
        data.model_dump(exclude={"revision"}),
        "contact.update",
        "资料维护",
        old,
    )


@router.get("/contracts", dependencies=read)
def list_contracts(
    db: Database,
    paging: Paging,
    customer_id: Id | None = None,
    q: str = Query("", max_length=64),
    actor: int = manage,
) -> Page[s.Contract]:
    query = accessible(db, actor, contracts).where(
        func.strpos(contracts.c.number, q.upper()) > 0
    )
    if customer_id is not None:
        get_row(db, actor, customers, customer_id)
        query = query.where(contracts.c.customer_id == customer_id)
    return page(db, query, paging)


@router.get("/contracts/{id}", dependencies=read)
def contract(id: Id, db: Database, actor: int = manage) -> s.Contract:
    return get_row(db, actor, contracts, id)


@router.post("/contracts", dependencies=read)
def sign(
    data: s.ContractCreate, db: Database, request: Request, actor: int = manage
) -> NumberedResult:
    get_row(db, actor, customers, data.customer_id)
    return persist(
        db,
        actor,
        request,
        contracts,
        amounts(data.model_dump()),
        "contract.create",
        "合同签订",
    )


@router.patch("/contracts/{id}", dependencies=read)
def revise(
    id: Id, data: s.Amendment, db: Database, request: Request, actor: int = manage
) -> Saved:
    old = get_row(db, actor, contracts, id, True)
    check_revision(old["revision"], data)
    changes = data.model_dump(exclude_unset=True, exclude={"revision"})
    if not changes or None in changes.values():
        raise HTTPException(422, "请填写修订内容。")
    terms = {key: old[key] for key in s.Terms.model_fields}
    return persist(
        db,
        actor,
        request,
        contracts,
        amounts(terms | changes),
        "contract.revise",
        "合同修订",
        old,
    )


@router.get("/contracts/{id}/history", dependencies=read)
def history(id: Id, db: Database, actor: int = manage) -> list[s.Version]:
    get_row(db, actor, contracts, id)
    return (
        db.execute(
            text("""SELECT actor_id,created_at,snapshot FROM contract_revisions
        WHERE contract_id=:id ORDER BY revision DESC"""),
            {"id": id},
        )
        .mappings()
        .all()
    )
