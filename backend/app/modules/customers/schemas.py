from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints

from app.modules.people.schemas import Id, Input, Name, Named, Saved


class Owner(BaseModel):
    id: int
    number: str
    name: str


class CustomerCreate(Named):
    owner_id: Id


class Rename(Named):
    revision: Id


class Transfer(Input):
    revision: Id
    owner_id: Id


class Customer(Saved):
    name: str
    owner_id: int
    owner: str


class Stamp(BaseModel):
    actor_id: int
    created_at: datetime


class Handover(Transfer, Stamp):
    previous_id: int
    previous: str
    owner: str


class ContactData(Named):
    channel: Name


class ContactCreate(ContactData):
    customer_id: Id


class ContactEdit(ContactData):
    revision: Id


class Contact(ContactCreate, Saved):
    pass


def calendar_day(value):
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError("日期格式应为 YYYY-MM-DD")
    return date.fromisoformat(value)


Day = Annotated[date, BeforeValidator(calendar_day)]
Money = Annotated[str, Field(pattern=r"^[0-9]{1,16}([.][0-9]{1,2})?$")]
Rate = Annotated[str, Field(pattern=r"^[01]([.][0-9]{1,6})?$")]
Currency = Literal["CNY", "USD", "EUR", "HKD"]
Number = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_upper=True, pattern=r"^[a-zA-Z0-9一-龥._/-]{1,64}$"
    ),
]


class Terms(Input):
    starts_on: Day
    ends_on: Day
    currency: Currency
    gross: Money
    tax_rate: Rate
    tax: Money


class ContractCreate(Terms):
    customer_id: Id
    number: Number | None = None


class Amendment(Input):
    revision: Id
    starts_on: Day | None = None
    ends_on: Day | None = None
    currency: Currency | None = None
    gross: Money | None = None
    tax_rate: Rate | None = None
    tax: Money | None = None


class Contract(Saved):
    customer_id: int
    number: str
    starts_on: date
    ends_on: date
    currency: Currency
    gross: Decimal
    tax_rate: Decimal
    tax: Decimal


class Version(Stamp):
    snapshot: Contract
