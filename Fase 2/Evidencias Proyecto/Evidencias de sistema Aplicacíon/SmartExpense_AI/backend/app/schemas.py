from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    role: str


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=72)


class LoginIn(BaseModel):
    email: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ItemOut(BaseModel):
    description: str
    amount: float | None = None


class LineOut(BaseModel):
    text: str
    inferred: bool = False


class ReceiptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_filename: str
    status: str
    error: str | None = None
    merchant: str | None = None
    rut: str | None = None
    folio: str | None = None
    issued_on: date | None = None
    net: float | None = None
    tax: float | None = None
    total: float | None = None
    category: str = "Sin categoría"
    original_is_pdf: bool = False
    confidence: float | None = None
    damage_ratio: float | None = None
    inferred_fields: list[str] = Field(default_factory=list)
    items: list[ItemOut] = Field(default_factory=list)
    lines: list[LineOut] = Field(default_factory=list)
    created_at: datetime
    owner_email: str | None = None

    @field_validator("inferred_fields", "items", "lines", mode="before")
    @classmethod
    def empty_list(cls, value):
        return value or []


class ReceiptUpdate(BaseModel):
    merchant: str | None = Field(default=None, max_length=255)
    issued_on: date | None = None
    total: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    category: str = Field(default="Sin categoría", min_length=1, max_length=80)

    @field_validator("merchant", "category")
    @classmethod
    def trim_text(cls, value):
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("El campo no puede quedar vacío")
        return value
