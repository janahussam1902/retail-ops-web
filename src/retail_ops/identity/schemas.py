from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

Password = Annotated[str, Field(min_length=10, max_length=200)]
Role = Literal["admin", "operator", "viewer"]


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class MeResponse(BaseModel):
    user_id: int
    email: str
    role: str
    # null = all locations
    location_ids: list[int] | None


class UserLocationsRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    location_ids: list[int] = Field(max_length=1000)


class UserLocationsRead(BaseModel):
    email: str
    location_ids: list[int]


class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: Password
    role: Role
    location_ids: list[int] = Field(default_factory=list, max_length=1000)


class UserUpdate(BaseModel):
    role: Role | None = None
    is_active: bool | None = None
    password: Password | None = None

    @model_validator(mode="after")
    def needs_a_change(self) -> "UserUpdate":
        if self.role is None and self.is_active is None and self.password is None:
            raise ValueError("nothing to change")
        return self


class UserRead(BaseModel):
    id: int
    email: str
    role: str
    is_active: bool
    created_at: datetime
    location_ids: list[int]


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: Password
