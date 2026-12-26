from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.budgets.schemas import (
    Attribution,
    Category,
    Year,
    cents,
)
from app.modules.budgets.schemas import ProjectView as BudgetProjectView

Money = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=2)]


class SourceRecordInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category_code: str = Field(min_length=1, max_length=40)
    attribution: Attribution
    amount: Money
    source_type: Literal["人工"] = "人工"
    source_reference: str = Field(min_length=1, max_length=160)
    reason: str = Field(min_length=1, max_length=240)

    _whole_cents = field_validator("amount")(cents)


class VarianceReasonInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category_code: str = Field(min_length=1, max_length=40)
    attribution: Attribution
    reason: str = Field(default="", max_length=240)


class Create(BaseModel):
    model_config = ConfigDict(extra="forbid")
    submission: UUID
    year: Year
    month: int = Field(ge=1, le=12)
    reason: str = Field(default="", max_length=240)


class Save(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)
    idempotency_key: UUID
    reason: str = Field(default="", max_length=240)
    income_records: list[SourceRecordInput] = Field(
        default_factory=list, max_length=500
    )
    cost_records: list[SourceRecordInput] = Field(default_factory=list, max_length=500)
    variance_reasons: list[VarianceReasonInput] = Field(
        default_factory=list, max_length=200
    )


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)
    idempotency_key: UUID


class Correct(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)
    idempotency_key: UUID
    reason: str = Field(min_length=1, max_length=240)
    income_records: list[SourceRecordInput] = Field(
        default_factory=list, max_length=500
    )
    cost_records: list[SourceRecordInput] = Field(default_factory=list, max_length=500)
    variance_reasons: list[VarianceReasonInput] = Field(
        default_factory=list, max_length=200
    )


class ProjectView(BudgetProjectView):
    can_correct: bool


class MonthOption(BaseModel):
    year: int
    month: int
    key: str
    label: str
    has_baseline: bool
    baseline_id: int | None
    baseline_version_no: int | None
    baseline_revenue: Decimal | None
    baseline_cost: Decimal | None
    baseline_gross: Decimal | None
    baseline_margin: Decimal | None
    active_settlement_id: int | None
    draft_settlement_id: int | None
    settlement_status: str


class SettlementSummary(BaseModel):
    id: int
    project_id: int
    year: int
    month: int
    version_no: int
    label: str
    kind: str
    status: str
    revision: int
    reason: str
    baseline_id: int | None
    budget_version_id: int | None
    budget_version_no: int | None
    budget_revenue: Decimal
    budget_cost: Decimal
    budget_gross: Decimal
    budget_margin: Decimal | None
    threshold: Decimal
    currency: str
    actual_revenue: Decimal
    actual_cost: Decimal
    actual_gross: Decimal
    revenue_variance: Decimal
    cost_variance: Decimal
    gross_variance: Decimal
    actual_margin: Decimal | None
    margin_variance: Decimal | None
    income_record_count: int
    cost_record_count: int
    created_by: int
    actor: str
    created_at: datetime
    updated_at: datetime
    confirmed_by: int | None
    confirmed_by_name: str | None
    confirmed_at: datetime | None
    base_settlement_id: int | None
    superseded_by_id: int | None


class SourceRecord(BaseModel):
    id: int
    category_code: str
    attribution: str
    amount: Decimal
    source_type: str
    source_line_no: int
    source_reference: str
    reason: str


class Line(BaseModel):
    id: int
    category_code: str
    category_name: str
    category: str
    attribution: str
    budget_amount: Decimal
    actual_amount: Decimal
    variance_amount: Decimal
    variance_reason: str
    source_type: str
    source_snapshot: list[dict[str, Any]]


class SettlementDetail(SettlementSummary):
    lines: list[Line]
    income_records: list[SourceRecord]
    cost_records: list[SourceRecord]


class EffectiveTotals(BaseModel):
    confirmed_months: int
    revenue: Decimal
    cost: Decimal
    gross: Decimal
    margin: Decimal | None


class Workspace(BaseModel):
    project: ProjectView
    categories: list[Category]
    months: list[MonthOption]
    settlements: list[SettlementSummary]
    selected: SettlementDetail | None
    effective: EffectiveTotals
    notices: list[str]


class Created(BaseModel):
    id: int
    project_id: int
    year: int
    month: int
    version_no: int
    label: str
    status: str
    revision: int
    baseline_id: int | None
    idempotent: bool = False


class Saved(BaseModel):
    id: int
    project_id: int
    year: int
    month: int
    version_no: int
    label: str
    status: str
    revision: int
    baseline_id: int | None
    idempotent: bool = False


class Action(BaseModel):
    settlement: SettlementDetail
    idempotent: bool = False
