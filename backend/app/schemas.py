from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class LoginIn(BaseModel):
    identifier: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=1024)
    otp: str | None = Field(default=None, min_length=6, max_length=8)


class UserOut(BaseModel):
    id: UUID
    role: str
    display_name: str
    evaluator_code: str | None = None
    must_change_password: bool


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=14, max_length=1024)


class EventIn(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=10000)
    starts_at: datetime | None = None
    ends_at: datetime | None = None

    @field_validator("ends_at")
    @classmethod
    def check_order(cls, value, info):
        start = info.data.get("starts_at")
        if start and value and value <= start:
            raise ValueError("ends_at must be later than starts_at")
        return value


class EventPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=10000)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    lifecycle_state: str | None = Field(default=None, pattern="^(DRAFT|ACTIVE|ARCHIVED)$")


class TeamIn(BaseModel):
    team_code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=180)
    project_title: str = Field(default="", max_length=240)
    project_description: str = Field(default="", max_length=10000)
    members: list[str] = Field(default_factory=list, max_length=100)


class TeamPatch(BaseModel):
    team_code: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=180)
    project_title: str | None = Field(default=None, max_length=240)
    project_description: str | None = Field(default=None, max_length=10000)


class EvaluatorIn(BaseModel):
    email: EmailStr | None = None
    display_name: str = Field(min_length=1, max_length=160)
    password: str | None = Field(default=None, min_length=14, max_length=1024)
    event_ids: list[UUID] = Field(default_factory=list, max_length=100)

    @field_validator("display_name")
    @classmethod
    def clean_display_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Name is required")
        return value

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str | None) -> str | None:
        if value is None:
            return value
        if not (any(c.islower() for c in value) and any(c.isupper() for c in value) and any(c.isdigit() for c in value) and any(not c.isalnum() for c in value)):
            raise ValueError("Password must include upper and lower case letters, a number, and a symbol")
        return value


class MembershipIn(BaseModel):
    evaluator_id: UUID


class CriterionIn(BaseModel):
    key: str = Field(min_length=1, max_length=64, pattern="^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=5000)
    max_score: Decimal = Field(gt=0, le=10000, max_digits=8, decimal_places=4)
    decimal_places: int = Field(default=0, ge=0, le=4)
    required: bool = True
    enabled: bool = True
    display_order: int = 0


class CriteriaVersionIn(BaseModel):
    criteria: list[CriterionIn] = Field(min_length=1, max_length=50)


class ScoreIn(BaseModel):
    criterion_id: UUID
    score: Decimal = Field(ge=0, max_digits=8, decimal_places=4)
    comment: str = Field(default="", max_length=4000)


class EvaluationIn(BaseModel):
    team_id: UUID
    scores: list[ScoreIn] = Field(max_length=50)
    expected_revision: int | None = Field(default=None, ge=1)


class InvalidationIn(BaseModel):
    reason: str = Field(min_length=5, max_length=2000)


class EvaluationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    team_id: UUID
    state: str
    revision: int
    submitted_at: datetime | None
    total: Decimal
    scores: list[dict]


class Paginated(BaseModel):
    items: list[dict]
    next_cursor: str | None = None
