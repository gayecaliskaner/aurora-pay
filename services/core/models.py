from decimal import Decimal, ROUND_HALF_UP
from pydantic import BaseModel, field_validator


class AccountCreate(BaseModel):
    id: str
    owner_name: str
    iban: str
    balance: Decimal
    currency: str = "TRY"

    @field_validator("balance", mode="before")
    @classmethod
    def validate_balance(cls, v):
        v = Decimal(str(v))
        if v < 0:
            raise ValueError("balance must be non-negative")
        return v


class TransferRequest(BaseModel):
    from_account: str
    to_account: str
    amount: Decimal
    currency: str = "TRY"
    note: str | None = None

    @field_validator("amount", mode="before")
    @classmethod
    def validate_amount(cls, v):
        try:
            v = Decimal(str(v))
        except Exception:
            raise ValueError(f"invalid amount: {v!r}")
        if v <= 0:
            raise ValueError("amount must be positive")
        # Reject more than 2 decimal places
        if v != v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP):
            raise ValueError("amount must have at most 2 decimal places")
        return v


class ArchiveRequest(BaseModel):
    filename: str
