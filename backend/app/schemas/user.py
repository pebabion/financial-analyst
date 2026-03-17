from typing import Literal

from pydantic import BaseModel


class UserResponse(BaseModel):
    id: str
    email: str
    name: str | None = None


class SettingsResponse(BaseModel):
    teller_environment: Literal["sandbox", "production"]


class UpdateSettingsRequest(BaseModel):
    teller_environment: Literal["sandbox", "production"]
