"""Transfer business logic."""

import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from . import fees, reports, store
from .models import AccountCreate, TransferRequest

logger = logging.getLogger("aurora.core")


class CoreError(Exception):
    """Base class for domain errors."""

    def __init__(self, code: str, message: str, http_status: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


def create_account(data: AccountCreate) -> dict:
    if data.id in store.accounts:
        raise CoreError("ACCOUNT_ALREADY_EXISTS", "Account already exists", 409)
    account = data.model_dump(mode="json")
    # Keep balance as Decimal in store for arithmetic; re-parse after json dump
    account["balance"] = data.balance
    store.accounts[data.id] = account
    return serialise(account)


def execute_transfer(req: TransferRequest, idempotency_key: str | None = None) -> dict:
    # Bug 1 fix: idempotency guard
    if idempotency_key is not None:
        cached = store.idempotency.get(idempotency_key)
        if cached is not None:
            return cached

    # Bug 2 fix: validate everything before touching balances
    if req.from_account not in store.accounts:
        raise CoreError("ACCOUNT_NOT_FOUND", "Sender account not found", 404)
    if req.to_account not in store.accounts:
        raise CoreError("ACCOUNT_NOT_FOUND", "Recipient account not found", 404)
    if req.from_account == req.to_account:
        raise CoreError("VALIDATION_ERROR", "Sender and recipient must be different", 422)

    src = store.accounts[req.from_account]
    dst = store.accounts[req.to_account]

    fee = fees.fee_for(req.amount)
    total = req.amount + fee

    if src["balance"] < total:
        raise CoreError("INSUFFICIENT_FUNDS", "Insufficient funds", 409)

    # All checks passed — apply the transfer atomically
    src["balance"] = src["balance"] - total
    dst["balance"] = dst["balance"] + req.amount

    logger.info(
        "Transfer started: from_account=%s new_balance=%s",
        req.from_account,
        src["balance"],
    )

    transfer = {
        "id": str(uuid.uuid4()),
        "from_account": req.from_account,
        "to_account": req.to_account,
        "amount": req.amount,
        "fee": fee,
        "currency": req.currency,
        "status": "COMPLETED",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    store.transfers[transfer["id"]] = transfer
    reports.record_transfer(transfer, src["owner_name"])

    logger.info(
        "Transfer completed: transfer_id=%s from_account=%s to_account=%s",
        transfer["id"],
        req.from_account,
        req.to_account,
    )

    result = serialise(transfer)

    if idempotency_key is not None:
        store.idempotency[idempotency_key] = result

    return result


def serialise(obj: dict) -> dict:
    """Return a JSON-safe copy (Decimal → str)."""
    return {k: str(v) if isinstance(v, Decimal) else v for k, v in obj.items()}
