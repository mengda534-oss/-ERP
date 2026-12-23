from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.access.service import Change
from app.modules.auth.schemas import Password, Username

Id = Annotated[int, Field(gt=0, le=2**63 - 1)]
Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^\x00-\x1f]+$"
    ),
]
Kind = Literal["companies", "branches", "departments", "positions"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Named(Input):
    name: Name


class UnitCreate(Named):
    branch_id: Id | None = None
    role: Literal["employee", "pm", "gm", "finance"] | None = None


class Rename(Named, Change):
    pass


class Unit(UnitCreate):
    model_config = ConfigDict(extra="ignore")
    id: int
    revision: int


class Choice(BaseModel):
    id: int
    label: str


class Organization(BaseModel):
    companies: list[Unit]
    branches: list[Unit]
    departments: list[Unit]
    positions: list[Unit]
    managers: list[Choice]
    accounts: list[Choice]


class Credentials(Input):
    username: Username
    password: Password


class EmployeeCreate(Named):
    number: (
        Annotated[
            str,
            StringConstraints(
                strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9_-]{1,32}$"
            ),
        ]
        | None
    ) = None
    department_id: Id
    position_id: Id
    manager_id: Id | None = None
    account_id: Id | None = None
    account: Credentials | None = None


class EmployeeChange(Change):
    name: Name | None = None
    department_id: Id | None = None
    position_id: Id | None = None
    manager_id: Id | None = None
    account_id: Id | None = None
    account: Credentials | None = None


class Reset(Change):
    password: Password


class Employee(BaseModel):
    id: int
    number: str
    name: str
    department: str
    position: str
    manager: str | None
    revision: int
    department_id: int | None = None
    position_id: int | None = None
    manager_id: int | None = None
    account_id: int | None = None
    username: str | None = None
    enabled: bool | None = None
    account_revision: int | None = None


class Assignment(BaseModel):
    revision: int
    created_at: datetime
    actor_id: int
    department: str
    position: str
    manager: str | None
    department_id: int
    position_id: int
    manager_id: int | None


class Saved(BaseModel):
    id: int
    revision: int
