import json
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

Reason = Literal["岗位调整", "临时支援", "授权回收", "制度调整"]


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)
    reason: Reason


class RoleChange(Change):
    roles: set[str]


class PermissionChange(Change):
    capabilities: set[str]


class Grants(BaseModel):
    roles: dict[str, str]
    capabilities: list[str]
    scopes: dict[str, set[str]]

    def require(self, capability: str) -> set[str]:
        if not self.scopes.get(capability):
            raise HTTPException(403, "缺少操作权限。")
        return self.scopes[capability]


def grants(db: Session, account_id: int) -> Grants:
    rows = db.execute(
        text("""
        SELECT r.code,r.name,c.capability,c.scope FROM account_roles a
        JOIN roles r ON r.code=a.role
        LEFT JOIN role_capabilities c ON c.role=r.code AND c.enabled
        WHERE a.account_id=:id ORDER BY r.code,c.capability
    """),
        {"id": account_id},
    )
    roles = {}
    scopes: dict[str, set[str]] = {}
    for code, name, capability, scope in rows:
        roles[code] = name
        if capability:
            scopes.setdefault(capability, set()).add(scope)
    return Grants(roles=roles, capabilities=sorted(scopes), scopes=scopes)


def audit(
    db: Session,
    *,
    actor: int,
    request_id: str,
    action: str,
    target_type: str,
    target_id: str,
    revision: int,
    reason: Reason | Literal["首次初始化"],
    before: dict,
    after: dict,
):
    # 摘要只允许字典中已有的授权编码。新业务需显式定义安全字段。
    def summary(values):
        result = {}
        for key in ("roles", "capabilities"):
            if key in values:
                allowed = set(db.scalars(text(f"SELECT code FROM {key}")))
                result[key] = sorted(allowed.intersection(values[key]))
        return json.dumps(result)

    db.execute(
        text("""INSERT INTO audit_events
        (actor_id,request_id,action,target_type,target_id,revision,reason,before,after)
        VALUES (:actor,:request,:action,:kind,:target,:revision,:reason,
                CAST(:old AS jsonb),CAST(:new AS jsonb))"""),
        {
            "actor": actor,
            "request": request_id,
            "action": action,
            "kind": target_type,
            "target": target_id,
            "revision": revision,
            "reason": reason,
            "old": summary(before),
            "new": summary(after),
        },
    )


def check_revision(current, change):
    if current is None:
        raise HTTPException(404, "记录不可用。")
    if current != change.revision:
        raise HTTPException(409, "授权已变更，请刷新。")


def assign(
    db: Session, actor: int, request_id: str, account_id: int, change: RoleChange
):
    params = {"id": account_id}
    revision = db.scalar(
        text("SELECT revision FROM accounts WHERE id=:id FOR UPDATE"), params
    )
    check_revision(revision, change)
    previous = set(grants(db, account_id).roles)
    if not change.roles.issubset(db.scalars(text("SELECT code FROM roles"))):
        raise HTTPException(422, {"roles": "角色无效。"})
    if "admin" in previous - change.roles and not db.scalar(
        text("""SELECT EXISTS(
        SELECT FROM accounts a JOIN account_roles r ON a.id=r.account_id
        WHERE a.enabled AND r.role='admin' AND a.id<>:id)"""),
        params,
    ):
        raise HTTPException(409, "请至少保留一位启用的系统管理员。")
    for role in previous - change.roles:
        db.execute(
            text("DELETE FROM account_roles WHERE account_id=:id AND role=:role"),
            {"id": account_id, "role": role},
        )
    for role in change.roles - previous:
        db.execute(
            text("INSERT INTO account_roles VALUES (:id,:role)"),
            {"id": account_id, "role": role},
        )
    if previous != change.roles:
        db.execute(text("UPDATE accounts SET revision=revision+1 WHERE id=:id"), params)
        audit(
            db,
            actor=actor,
            request_id=request_id,
            action="account.roles",
            target_type="account",
            target_id=str(account_id),
            revision=revision + 1,
            reason=change.reason,
            before={"roles": previous},
            after={"roles": change.roles},
        )


def configure(
    db: Session, actor: int, request_id: str, role: str, change: PermissionChange
):
    params = {"role": role}
    revision = db.scalar(
        text("SELECT revision FROM roles WHERE code=:role FOR UPDATE"), params
    )
    check_revision(revision, change)
    options = dict(
        db.execute(
            text("SELECT capability,enabled FROM role_capabilities WHERE role=:role"),
            params,
        ).all()
    )
    if role == "admin" or not change.capabilities.issubset(options):
        raise HTTPException(403, "仅可配置岗位允许的业务能力。")
    previous = {key for key, value in options.items() if value}
    if previous == change.capabilities:
        return
    db.execute(
        text(
            "UPDATE role_capabilities SET enabled=(capability=ANY(:codes)) WHERE role=:role"
        ),
        {"role": role, "codes": list(change.capabilities)},
    )
    db.execute(text("UPDATE roles SET revision=revision+1 WHERE code=:role"), params)
    audit(
        db,
        actor=actor,
        request_id=request_id,
        action="role.permissions",
        target_type="role",
        target_id=role,
        revision=revision + 1,
        reason=change.reason,
        before={"capabilities": previous},
        after={"capabilities": change.capabilities},
    )
