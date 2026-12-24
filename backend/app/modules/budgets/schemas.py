from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Attribution = Literal["软件", "硬件", "公共"]
Money = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=2)]
Year = Annotated[int, Field(ge=2000, le=2200)]


def cents(value: Decimal) -> Decimal:
    if value.as_tuple().exponent < -2:
        raise ValueError("金额最多保留两位小数。")
    return value.quantize(Decimal("0.01"))


class LineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    year: Year
    month: int = Field(ge=1, le=12)
    category_code: str = Field(min_length=1, max_length=40)
    attribution: Attribution
    amount: Money

    _whole_cents = field_validator("amount")(cents)


class Allocation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    year: Year
    category_code: str = Field(min_length=1, max_length=40)
    attribution: Attribution
    total: Money
    months: list[int] | None = Field(default=None, max_length=12)

    _whole_cents = field_validator("total")(cents)

    @field_validator("months")
    @classmethod
    def distinct_months(cls, value):
        if value is not None:
            if not value or any(not 1 <= month <= 12 for month in value):
                raise ValueError("月份应在 1 至 12 之间。")
            if len(set(value)) != len(value):
                raise ValueError("月份不能重复。")
        return value


class Create(BaseModel):
    model_config = ConfigDict(extra="forbid")
    submission: UUID
    kind: Literal["初始", "调整"] = "初始"
    reason: str = Field(default="", max_length=120)
    base_version_id: int | None = Field(default=None, ge=1)
    lines: list[LineInput] = Field(default_factory=list, max_length=2000)
    allocations: list[Allocation] = Field(default_factory=list, max_length=200)


class Save(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)
    idempotency_key: UUID
    reason: str = Field(default="", max_length=120)
    lines: list[LineInput] = Field(default_factory=list, max_length=2000)
    allocations: list[Allocation] = Field(default_factory=list, max_length=200)


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)
    idempotency_key: UUID
    year: Year | None = None
    month: int | None = Field(default=None, ge=1, le=12)

    @model_validator(mode="after")
    def pair(self):
        if (self.year is None) != (self.month is None):
            raise ValueError("请同时提供年份和月份。")
        return self


class ContractView(BaseModel):
    id: int
    number: str
    revision: int
    currency: str
    gross: Decimal
    tax: Decimal
    tax_rate: Decimal
    starts_on: date
    ends_on: date


class ProjectView(BaseModel):
    id: int
    number: str
    name: str
    customer: str
    contract_id: int
    contract_number: str
    contract_revision: int
    currency: str
    lead_id: int
    lead: str
    kind: str
    starts_on: date
    ends_on: date
    hours: Decimal
    threshold: Decimal
    status: str
    contract: ContractView | None
    can_edit: bool
    can_confirm: bool
    comparison_status: str
    comparison_message: str
    income_basis: str
    approval_basis: str


class Category(BaseModel):
    code: str
    name: str
    category: str
    sort_order: int


class Line(BaseModel):
    year: int
    month: int
    category_code: str
    attribution: str
    amount: Decimal


class VersionSummary(BaseModel):
    id: int
    budget_id: int
    project_id: int
    version_no: int
    label: str
    kind: str
    status: str
    revision: int
    reason: str
    base_version_id: int | None
    fork_from_id: int | None
    actor_id: int
    actor: str
    creator_id: int
    created_at: datetime
    updated_at: datetime
    confirmed_at: datetime | None
    contract_id: int
    contract_revision: int
    currency: str
    threshold: Decimal
    affected_months: list[str] | None
    before_revenue: Decimal | None
    after_revenue: Decimal | None
    before_cost: Decimal | None
    after_cost: Decimal | None
    total_revenue: Decimal
    total_cost: Decimal
    gross: Decimal
    open_months: list[str]


class VersionDetail(VersionSummary):
    lines: list[Line]


class Baseline(BaseModel):
    id: int
    project_id: int
    version_id: int
    version_no: int
    year: int
    month: int
    revenue: Decimal
    cost: Decimal
    gross: Decimal
    margin: Decimal | None
    low_margin: bool
    zero_income_with_cost: bool
    actor_id: int
    actor: str
    confirmed_at: datetime
    current: bool


class Workspace(BaseModel):
    project: ProjectView
    categories: list[Category]
    versions: list[VersionSummary]
    version: VersionDetail | None
    baselines: list[Baseline]
    active_version_id: int | None


class Created(BaseModel):
    id: int
    budget_id: int
    project_id: int
    version_no: int
    revision: int
    status: str
    idempotent: bool = False


class Saved(BaseModel):
    id: int
    budget_id: int
    project_id: int
    version_no: int
    revision: int
    status: str
    forked: bool
    idempotent: bool = False


class Confirmed(BaseModel):
    version_id: int
    version_status: str
    revision: int
    baselines: list[Baseline]
    idempotent: bool = False
