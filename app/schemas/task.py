from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


TaskStatus = Literal[
    "todo",
    "in_progress",
    "completed",
    "cancelled",
]

TaskPriority = Literal[
    "low",
    "medium",
    "high",
    "urgent",
]


class TaskCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    client_id: int | None = Field(
        default=None,
        gt=0,
    )

    deal_id: int | None = Field(
        default=None,
        gt=0,
    )

    title: str = Field(
        min_length=1,
        max_length=150,
    )

    description: str | None = Field(
        default=None,
        max_length=5000,
    )

    status: TaskStatus = "todo"

    priority: TaskPriority = "medium"

    due_at: datetime | None = None

    reminder_at: datetime | None = None

    @field_validator("due_at", "reminder_at")
    @classmethod
    def validate_timezone(
        cls,
        value: datetime | None,
    ) -> datetime | None:
        if value is not None and (
            value.tzinfo is None or value.utcoffset() is None
        ):
            raise ValueError("Datetime must include a timezone")

        return value

    @model_validator(mode="after")
    def validate_reminder(self):
        if (
            self.due_at is not None
            and self.reminder_at is not None
            and self.reminder_at > self.due_at
        ):
            raise ValueError(
                "Reminder cannot be later than the due date"
            )

        return self


class TaskUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    client_id: int | None = Field(
        default=None,
        gt=0,
    )

    deal_id: int | None = Field(
        default=None,
        gt=0,
    )

    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=150,
    )

    description: str | None = Field(
        default=None,
        max_length=5000,
    )

    status: TaskStatus | None = None

    priority: TaskPriority | None = None

    due_at: datetime | None = None

    reminder_at: datetime | None = None

    @field_validator("due_at", "reminder_at")
    @classmethod
    def validate_timezone(
        cls,
        value: datetime | None,
    ) -> datetime | None:
        if value is not None and (
            value.tzinfo is None or value.utcoffset() is None
        ):
            raise ValueError("Datetime must include a timezone")

        return value

    @model_validator(mode="after")
    def validate_fields(self):
        required_fields = (
            "title",
            "status",
            "priority",
        )

        for field in required_fields:
            if (
                field in self.model_fields_set
                and getattr(self, field) is None
            ):
                raise ValueError(f"{field} cannot be null")

        if (
            self.due_at is not None
            and self.reminder_at is not None
            and self.reminder_at > self.due_at
        ):
            raise ValueError(
                "Reminder cannot be later than the due date"
            )

        return self


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    client_id: int | None
    deal_id: int | None
    title: str
    description: str | None
    status: TaskStatus
    priority: TaskPriority
    due_at: datetime | None
    reminder_at: datetime | None
    reminder_sent_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
