from typing import Optional
from pydantic import BaseModel, Field
from .common import StrictModel


class LoginIn(StrictModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=200)


class ChangePasswordIn(StrictModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class MenuItem(BaseModel):
    key: str
    label: str


class MeOut(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
    department_id: Optional[int]
    must_change_password: bool
    permissions: dict[str, str]
    menu: list[MenuItem]


class TemporaryPasswordOut(BaseModel):
    user_id: int
    username: str
    temporary_password: str
    must_change_password: bool
