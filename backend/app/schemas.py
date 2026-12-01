from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .features import validate_features


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=12, max_length=128)
    role: Literal["admin", "analyst", "ingestor"]


class EventIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str | None = Field(default=None, min_length=1, max_length=128)
    # `object` so that validate_features sees raw values (it rejects booleans).
    features: dict[str, object]

    @field_validator("features")
    @classmethod
    def check_features(cls, value: dict) -> dict:
        return validate_features(value)
