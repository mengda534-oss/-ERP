from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, SecretStr, StringConstraints

from app.modules.access.service import Grants

Username = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, pattern=r"^[A-Za-z0-9_.-]{1,64}$"
    ),
]
Password = Annotated[SecretStr, Field(min_length=12, max_length=128)]


class Login(BaseModel):
    username: Username
    password: SecretStr = Field(min_length=1, max_length=128)


class ChangePassword(BaseModel):
    current_password: SecretStr = Field(min_length=1, max_length=128)
    new_password: Password


class Identity(Grants):
    id: int
    username: str
    initial_admin: bool
    must_change_password: bool
    expires_at: datetime
    csrf_token: str


class ApiError(BaseModel):
    code: str
    message: str
    request_id: str
    fields: dict[str, str] | None = None
