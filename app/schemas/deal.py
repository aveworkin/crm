from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


DealStatus = Literal[
    "new",
    "in_progress",
    "won",
    "lost",
]


class DealCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    client_id: int = Field(gt=0)

    title: str = Field(
        min_length=1,
        max_length=150,
    )

    description: str | None = Field(
        default=None,
        max_length=5000,
    )

    amount: Decimal = Field(
        ge=0,
        max_digits=12,
        decimal_places=2,
    )

    currency: str = Field(
        default="EUR",
        min_length=3,
        max_length=3,
        pattern=r"^[A-Z]{3}$",
    )

    status: DealStatus = "new"

    expected_close_date: date | None = None


class DealUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    client_id: int | None = Field(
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

    amount: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=12,
        decimal_places=2,
    )

    currency: str | None = Field(
        default=None,
        min_length=3,
        max_length=3,
        pattern=r"^[A-Z]{3}$",
    )

    status: DealStatus | None = None

    expected_close_date: date | None = None

    @model_validator(mode="after")
    def validate_required_fields(self):
        required_fields = (
            "client_id",
            "title",
            "amount",
            "currency",
            "status",
        )

        for field in required_fields:
            if (
                field in self.model_fields_set
                and getattr(self, field) is None
            ):
                raise ValueError(f"{field} cannot be null")

        return self


class DealRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    client_id: int
    title: str
    description: str | None
    amount: Decimal
    currency: str
    status: DealStatus
    expected_close_date: date | None
    created_at: datetime
    updated_at: datetime
