from __future__ import annotations

import re
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_DOWN, InvalidOperation
from typing import List, Optional

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

app = FastAPI()

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CUSTOMER_ID_RE = re.compile(r"^C\d{6}$")

DEFAULT_DAILY_LIMIT = Decimal("10000.00")
DEFAULT_PER_TRANSFER_LIMIT = Decimal("5000.00")

TWO_PLACES = Decimal("0.01")

# ---------------------------------------------------------------------------
# In-memory storage
# ---------------------------------------------------------------------------

# customer_id -> {"daily_limit": Decimal, "per_transfer_limit": Decimal}
_limits: dict[str, dict] = {}

# customer_id -> date -> Decimal  (approved usage per day)
_usage: dict[str, dict[date, Decimal]] = defaultdict(lambda: defaultdict(Decimal))

# customer_id -> list of {"occurred_on": date, "amount": Decimal, "description": str}
_statements: dict[str, list] = defaultdict(list)


def reset() -> None:
    """Clear all in-memory state. Used by tests for isolation."""
    _limits.clear()
    _usage.clear()
    _statements.clear()

# ---------------------------------------------------------------------------
# Error helpers
# ---------------------------------------------------------------------------

def _error_response(code: str, message: str, status: int = 422) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message}},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return _error_response("VALIDATION_ERROR", str(exc.errors()))


@app.exception_handler(422)
async def http_422_handler(request: Request, exc):
    return _error_response("VALIDATION_ERROR", str(exc.detail))


# ---------------------------------------------------------------------------
# Amount parsing helper
# ---------------------------------------------------------------------------

def _parse_amount(value: str) -> Decimal:
    """Parse and validate a monetary amount string.
    Raises ValueError with a descriptive message on invalid input.
    """
    if not value or not isinstance(value, str):
        raise ValueError("Amount must be a non-empty string")
    # Allow digits, optional single dot, up to 2 decimal places
    if not re.fullmatch(r"\d+(\.\d{1,2})?", value):
        raise ValueError(f"Invalid amount format: {value!r}")
    try:
        d = Decimal(value)
    except InvalidOperation:
        raise ValueError(f"Invalid amount: {value!r}")
    if d <= 0:
        raise ValueError("Amount must be greater than zero")
    return d.quantize(TWO_PLACES)


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class PutLimitsRequest(BaseModel):
    daily_limit: str
    per_transfer_limit: str


class LimitsResponse(BaseModel):
    customer_id: str
    daily_limit: str
    per_transfer_limit: str
    source: str


class AuthorizeRequest(BaseModel):
    amount: str
    occurred_on: str  # YYYY-MM-DD; required per API-SPEC-limits.yaml
    description: Optional[str] = None


class AuthorizeResponse(BaseModel):
    customer_id: str
    allowed: bool
    reason: Optional[str]
    remaining_daily: str


class StatementEntry(BaseModel):
    occurred_on: str
    amount: str
    description: str


class StatementResponse(BaseModel):
    customer_id: str
    from_date: str = Field(serialization_alias="from")
    to_date: str = Field(serialization_alias="to")
    entries: List[StatementEntry]
    total: str

    model_config = {"populate_by_name": True}


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------

def _validate_customer_id(customer_id: str):
    if not CUSTOMER_ID_RE.match(customer_id):
        return _error_response(
            "VALIDATION_ERROR",
            f"Invalid customer_id: {customer_id!r}. Must match C followed by exactly 6 digits.",
        )
    return None


def _get_limits(customer_id: str) -> tuple[Decimal, Decimal, str]:
    if customer_id in _limits:
        rec = _limits[customer_id]
        return rec["daily_limit"], rec["per_transfer_limit"], "custom"
    return DEFAULT_DAILY_LIMIT, DEFAULT_PER_TRANSFER_LIMIT, "default"


def _fmt(d: Decimal) -> str:
    return str(d.quantize(TWO_PLACES))


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.put("/limits/{customer_id}")
async def put_limits(customer_id: str, body: PutLimitsRequest):
    err = _validate_customer_id(customer_id)
    if err:
        return err

    # Parse limits
    try:
        daily = _parse_amount(body.daily_limit)
    except ValueError as e:
        return _error_response("VALIDATION_ERROR", str(e))

    try:
        per_transfer = _parse_amount(body.per_transfer_limit)
    except ValueError as e:
        return _error_response("VALIDATION_ERROR", str(e))

    # Business rule: per_transfer_limit <= daily_limit
    if per_transfer > daily:
        return _error_response(
            "VALIDATION_ERROR",
            "per_transfer_limit must be <= daily_limit",
        )

    _limits[customer_id] = {
        "daily_limit": daily,
        "per_transfer_limit": per_transfer,
    }

    return JSONResponse(
        status_code=200,
        content={
            "customer_id": customer_id,
            "daily_limit": _fmt(daily),
            "per_transfer_limit": _fmt(per_transfer),
            "source": "custom",
        },
    )


@app.get("/limits/{customer_id}")
async def get_limits(customer_id: str):
    err = _validate_customer_id(customer_id)
    if err:
        return err

    daily, per_transfer, source = _get_limits(customer_id)
    return JSONResponse(
        status_code=200,
        content={
            "customer_id": customer_id,
            "daily_limit": _fmt(daily),
            "per_transfer_limit": _fmt(per_transfer),
            "source": source,
        },
    )


@app.post("/limits/{customer_id}/authorize")
async def authorize(customer_id: str, body: AuthorizeRequest):
    err = _validate_customer_id(customer_id)
    if err:
        return err

    # Parse amount
    try:
        amount = _parse_amount(body.amount)
    except ValueError as e:
        return _error_response("VALIDATION_ERROR", str(e))

    # Parse occurred_on (required)
    try:
        txn_date = date.fromisoformat(body.occurred_on)
    except ValueError:
        return _error_response(
            "VALIDATION_ERROR",
            f"Invalid date format: {body.occurred_on!r}. Use YYYY-MM-DD.",
        )

    daily_limit, per_transfer_limit, _ = _get_limits(customer_id)
    used_today = _usage[customer_id][txn_date]
    remaining = daily_limit - used_today

    # Check limits — per_transfer has priority
    per_transfer_exceeded = amount > per_transfer_limit
    daily_exceeded = (used_today + amount) > daily_limit

    if per_transfer_exceeded:
        return JSONResponse(
            status_code=200,
            content={
                "customer_id": customer_id,
                "allowed": False,
                "reason": "PER_TRANSFER_LIMIT_EXCEEDED",
                "remaining_daily": _fmt(remaining),
            },
        )

    if daily_exceeded:
        return JSONResponse(
            status_code=200,
            content={
                "customer_id": customer_id,
                "allowed": False,
                "reason": "DAILY_LIMIT_EXCEEDED",
                "remaining_daily": _fmt(remaining),
            },
        )

    # Approved
    _usage[customer_id][txn_date] += amount
    remaining_after = daily_limit - _usage[customer_id][txn_date]

    description = body.description or ""
    _statements[customer_id].append(
        {"occurred_on": txn_date, "amount": amount, "description": description}
    )

    return JSONResponse(
        status_code=200,
        content={
            "customer_id": customer_id,
            "allowed": True,
            "reason": None,
            "remaining_daily": _fmt(remaining_after),
        },
    )


@app.get("/statements/{customer_id}")
async def get_statement(
    customer_id: str,
    from_: str = Query(alias="from"),
    to: str = Query(),
):
    err = _validate_customer_id(customer_id)
    if err:
        return err

    # Parse dates
    try:
        from_date = date.fromisoformat(from_)
    except ValueError:
        return _error_response(
            "VALIDATION_ERROR",
            f"Invalid from date: {from_!r}. Use YYYY-MM-DD.",
        )
    try:
        to_date = date.fromisoformat(to)
    except ValueError:
        return _error_response(
            "VALIDATION_ERROR",
            f"Invalid to date: {to!r}. Use YYYY-MM-DD.",
        )

    if from_date > to_date:
        return _error_response(
            "VALIDATION_ERROR",
            "'from' date must not be after 'to' date.",
        )

    entries = [
        e
        for e in _statements[customer_id]
        if from_date <= e["occurred_on"] <= to_date
    ]
    # Sort by occurred_on ascending; insertion order preserved for same day (stable sort)
    entries.sort(key=lambda e: e["occurred_on"])

    total = sum((e["amount"] for e in entries), Decimal("0"))

    return JSONResponse(
        status_code=200,
        content={
            "customer_id": customer_id,
            "from": str(from_date),
            "to": str(to_date),
            "entries": [
                {
                    "occurred_on": str(e["occurred_on"]),
                    "amount": _fmt(e["amount"]),
                    "description": e["description"],
                }
                for e in entries
            ],
            "total": _fmt(total),
        },
    )
