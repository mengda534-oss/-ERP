"""Allocate business numbers in the same transaction as the new record."""

from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import Numeric, cast, func, text


class NumberedResult(BaseModel):
    id: int
    revision: int
    number: str


def allocate(
    db, kind: Literal["employees", "contracts", "projects"], supplied: str | None
):
    # All creates, including imports with an explicit number, share the series lock.
    if kind == "employees":
        lock, prefix, width, limit = 5006, "", 3, 32
        statement = text(
            "SELECT max(number::numeric) FROM employees WHERE number ~ '^[0-9]+$'"
        )
    elif kind == "projects":
        lock, prefix, width, limit = 5008, "XM-", 4, 64
        statement = text(
            "SELECT max(substr(number,4)::numeric) FROM projects WHERE number ~ '^XM-[0-9]+$'"
        )
    else:
        lock, prefix, width, limit = 5007, "HT-", 4, 64
        statement = text(
            "SELECT max(substr(number,4)::numeric) FROM contracts WHERE number ~ '^HT-[0-9]+$'"
        )
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock})
    if supplied is not None:
        return supplied
    serial = int(db.scalar(statement) or 0) + 1
    number = prefix + str(serial).zfill(width)
    if len(number) > limit:
        raise HTTPException(409, "自动编号已达到长度上限，请指定原编号。")
    return number


def number_order(number):
    # Sort the numeric suffix numerically even for unpadded legacy numbers.
    return (
        func.regexp_replace(number, "[0-9]+$", ""),
        cast(func.substring(number, "[0-9]+$"), Numeric).nulls_first(),
        number,
    )
