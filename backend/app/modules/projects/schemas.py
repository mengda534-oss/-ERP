from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.customers.schemas import Contract, Day, Owner
from app.modules.people.schemas import Id, Input, Name, Named, Saved

Hours = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]
Percent = Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)]


class Template(Named):
    stages: list[Name] = Field(min_length=1, max_length=40)


class TemplateRow(Template):
    id: int


class Candidate(Owner):
    lead: bool
    member: bool
    self_account: bool
    can_threshold: bool


class Create(Named):
    submission: UUID
    contract_id: Id
    customer_id: Id
    contract_revision: Id
    kind: Name
    starts_on: Day
    ends_on: Day
    hours: Hours
    threshold: Percent = Decimal(20)
    lead_id: Id
    member_ids: list[Id] = Field(default_factory=list)
    template_id: Id


class Change(Input):
    revision: Id
    reason: Name


class Transfer(Change):
    lead_id: Id
    keep_previous: bool = False


class Stage(Named):
    id: Id
    owner_id: Id
    starts_on: Day
    ends_on: Day
    done: bool


class Milestone(Named):
    id: Id | None = None
    stage_id: Id
    owner_id: Id
    due_on: Day
    done: bool = False


class Edit(Change):
    name: Name | None = None
    kind: Name | None = None
    starts_on: Day | None = None
    ends_on: Day | None = None
    hours: Hours | None = None
    threshold: Percent | None = None
    member_ids: list[Id] | None = None
    stage: Stage | None = None
    milestone: Milestone | None = None


class Summary(Saved):
    number: str
    name: str
    customer_id: int
    customer: str
    contract_id: int
    contract_number: str
    contract_revision: int
    kind: str
    starts_on: date
    ends_on: date
    hours: Decimal
    threshold: Decimal
    status: str
    lead_id: int
    lead: str
    template_id: int


class Task(BaseModel):
    id: int
    name: str
    owner_id: int
    owner: str
    done: bool


class StageRow(Task):
    starts_on: date
    ends_on: date


class MilestoneRow(Task):
    stage_id: int
    due_on: date


class Snapshot(Summary):
    members: list[Owner]
    stages: list[StageRow]
    milestones: list[MilestoneRow]


class History(BaseModel):
    revision: int
    reason: str
    actor_id: int
    created_at: datetime
    snapshot: Snapshot
    transferred: int | None
    keep_previous: bool | None


class Project(Snapshot):
    history: list[History]
    contract: Contract | None
    can_edit: bool
    can_threshold: bool
    employee_id: int | None
