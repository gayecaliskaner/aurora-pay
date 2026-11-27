"""Comprehensive tests for services/core — Aurora Pay M4."""

import logging
import pytest
from decimal import Decimal
from fastapi.testclient import TestClient
from services.core import store
from services.core.main import app

client = TestClient(app, raise_server_exceptions=False)
D = lambda v: Decimal(str(v))  # noqa: E731


@pytest.fixture(autouse=True)
def _reset_store():
    store.reset()
    yield
    store.reset()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _acc(account_id, balance, owner="Test", iban=None):
    return client.post("/accounts", json={
        "id": account_id,
        "owner_name": owner,
        "iban": iban or f"TR00{account_id}",
        "balance": balance,
    })


def _transfer(amount, src="A", dst="B", key=None):
    headers = {"Idempotency-Key": key} if key else {}
    return client.post(
        "/transfers",
        json={"from_account": src, "to_account": dst, "amount": amount},
        headers=headers,
    )


def _balance(account_id):
    return D(client.get(f"/accounts/{account_id}").json()["balance"])


def _assert_error_envelope(resp, status, code):
    """Verify error uses our envelope format, not FastAPI's default 'detail' key."""
    assert resp.status_code == status, f"expected {status}, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert "detail" not in body, f"FastAPI default error format used instead of custom envelope: {body}"
    assert body.get("error", {}).get("code") == code, f"expected code '{code}', got: {body}"


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

def test_health_returns_ok():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# Accounts — happy path
# ---------------------------------------------------------------------------

def test_create_account_success():
    resp = _acc("A", 500, owner="Ali Veli", iban="TR001234567890")
    assert resp.status_code == 201
    body = resp.json()
    assert body["id"] == "A"
    assert body["owner_name"] == "Ali Veli"
    assert body["iban"] == "TR001234567890"
    assert D(body["balance"]) == D("500")


def test_get_account_success():
    _acc("A", 100)
    resp = client.get("/accounts/A")
    assert resp.status_code == 200
    assert resp.json()["id"] == "A"


def test_account_balance_stored_as_decimal():
    _acc("A", "100.10")
    body = client.get("/accounts/A").json()
    assert D(body["balance"]) == D("100.10")


def test_create_account_zero_balance_allowed():
    resp = _acc("A", 0)
    assert resp.status_code == 201
    assert D(resp.json()["balance"]) == D("0")


# ---------------------------------------------------------------------------
# Accounts — negative
# ---------------------------------------------------------------------------

def test_create_account_duplicate_id_returns_409():
    _acc("A", 500)
    resp = _acc("A", 999)
    _assert_error_envelope(resp, 409, "ACCOUNT_ALREADY_EXISTS")


def test_create_account_duplicate_does_not_overwrite_balance():
    _acc("A", 500)
    _acc("A", 1)  # duplicate attempt
    assert _balance("A") == D("500")


def test_create_account_negative_balance_returns_422():
    resp = _acc("A", -10)
    _assert_error_envelope(resp, 422, "VALIDATION_ERROR")


def test_get_account_not_found_returns_404():
    resp = client.get("/accounts/NOPE")
    _assert_error_envelope(resp, 404, "ACCOUNT_NOT_FOUND")


def test_create_account_missing_required_field_422():
    # iban is missing
    resp = client.post("/accounts", json={"id": "A", "owner_name": "X", "balance": 100})
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Transfers — happy path
# ---------------------------------------------------------------------------

def test_transfer_success_balances_updated():
    _acc("A", 1000)
    _acc("B", 0)
    _transfer(100)
    # fee for 100: 100 * 0.005 = 0.50 → A pays 100.50, B receives 100
    assert _balance("A") == D("899.50")
    assert _balance("B") == D("100")


def test_transfer_returns_201_with_correct_fields():
    _acc("A", 1000)
    _acc("B", 0)
    resp = _transfer(100)
    assert resp.status_code == 201
    body = resp.json()
    assert body["from_account"] == "A"
    assert body["to_account"] == "B"
    assert D(body["amount"]) == D("100")
    assert D(body["fee"]) == D("0.50")
    assert body["status"] == "COMPLETED"
    assert "id" in body


def test_transfer_fee_low_rate():
    """amount=100 → fee = 100 × 0.005 = 0.50"""
    _acc("A", 500)
    _acc("B", 0)
    resp = _transfer(100)
    assert D(resp.json()["fee"]) == D("0.50")


def test_transfer_fee_threshold_1000():
    """amount=1000 → fee = 1000 × 0.0025 = 2.50 (>= threshold uses lower rate)"""
    _acc("A", 2000)
    _acc("B", 0)
    resp = _transfer(1000)
    assert D(resp.json()["fee"]) == D("2.50")


def test_transfer_fee_above_threshold():
    """amount=1234.56 → fee = 1234.56 × 0.0025 = 3.0864 → rounds to 3.09"""
    _acc("A", 2000)
    _acc("B", 0)
    resp = _transfer("1234.56")
    assert D(resp.json()["fee"]) == D("3.09")


# ---------------------------------------------------------------------------
# Transfers — boundary / mutation killers
# ---------------------------------------------------------------------------

def test_fee_exactly_at_threshold_uses_lower_rate():
    """1000.00 is >= 1000, so rate is 0.0025, fee = 2.50 (not 5.00)."""
    _acc("A", 2000)
    _acc("B", 0)
    resp = _transfer("1000.00")
    assert resp.status_code == 201
    assert D(resp.json()["fee"]) == D("2.50"), "1000.00 should use lower rate (0.25%), not higher (0.50%)"


def test_fee_just_below_threshold():
    """999.99 < 1000, so rate is 0.005, fee = 999.99 × 0.005 = 4.99995 → rounds to 5.00"""
    _acc("A", 2000)
    _acc("B", 0)
    resp = _transfer("999.99")
    assert resp.status_code == 201
    assert D(resp.json()["fee"]) == D("5.00"), "999.99 should use higher rate (0.50%)"


def test_fee_rounding_half_up():
    """3.00 × 0.005 = 0.015 → ROUND_HALF_UP → 0.02 (not 0.01)"""
    _acc("A", 100)
    _acc("B", 0)
    resp = _transfer("3.00")
    assert resp.status_code == 201
    assert D(resp.json()["fee"]) == D("0.02"), "ROUND_HALF_UP: 0.015 should round to 0.02"


def test_fee_deducted_from_balance():
    """Fee must actually be deducted from sender's balance, not just reported."""
    _acc("A", 1000)
    _acc("B", 0)
    resp = _transfer("100")
    fee = D(resp.json()["fee"])
    expected_balance = D("1000") - D("100") - fee
    assert _balance("A") == expected_balance


# ---------------------------------------------------------------------------
# Transfers — negative / validation
# ---------------------------------------------------------------------------

def test_transfer_insufficient_funds_409():
    _acc("A", 50)
    _acc("B", 0)
    resp = _transfer(100)
    _assert_error_envelope(resp, 409, "INSUFFICIENT_FUNDS")


def test_transfer_covers_amount_but_not_fee_409():
    """A has exactly 100, transfer 100 — total with fee exceeds balance."""
    _acc("A", 100)
    _acc("B", 0)
    resp = _transfer(100)
    _assert_error_envelope(resp, 409, "INSUFFICIENT_FUNDS")


def test_transfer_unknown_sender_404():
    _acc("B", 100)
    resp = _transfer(10, src="GHOST", dst="B")
    _assert_error_envelope(resp, 404, "ACCOUNT_NOT_FOUND")


def test_transfer_unknown_recipient_404():
    """Sender balance must remain unchanged when recipient doesn't exist."""
    _acc("A", 500)
    resp = _transfer(100, src="A", dst="GHOST")
    _assert_error_envelope(resp, 404, "ACCOUNT_NOT_FOUND")
    assert _balance("A") == D("500")


def test_transfer_negative_amount_422():
    _acc("A", 500)
    _acc("B", 0)
    resp = _transfer(-50)
    _assert_error_envelope(resp, 422, "VALIDATION_ERROR")


def test_transfer_zero_amount_422():
    _acc("A", 500)
    _acc("B", 0)
    resp = _transfer(0)
    _assert_error_envelope(resp, 422, "VALIDATION_ERROR")


def test_transfer_string_amount_422():
    _acc("A", 500)
    _acc("B", 0)
    resp = client.post("/transfers", json={"from_account": "A", "to_account": "B", "amount": "abc"})
    _assert_error_envelope(resp, 422, "VALIDATION_ERROR")


def test_transfer_too_many_decimals_422():
    _acc("A", 500)
    _acc("B", 0)
    resp = client.post("/transfers", json={"from_account": "A", "to_account": "B", "amount": "1.234"})
    _assert_error_envelope(resp, 422, "VALIDATION_ERROR")


def test_transfer_self_422():
    """Self-transfer must be rejected with 422 VALIDATION_ERROR."""
    _acc("A", 1000)
    resp = client.post("/transfers", json={"from_account": "A", "to_account": "A", "amount": 100})
    _assert_error_envelope(resp, 422, "VALIDATION_ERROR")
    assert _balance("A") == D("1000"), "balance must not change on self-transfer rejection"


def test_transfer_missing_body_422():
    resp = client.post("/transfers", json={})
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Idempotency — mutation killers
# ---------------------------------------------------------------------------

def test_idempotency_same_key_charges_once():
    """Same Idempotency-Key played twice — B receives 100 only once."""
    _acc("A", 2000)
    _acc("B", 0)
    r1 = _transfer(100, key="k1")
    r2 = _transfer(100, key="k1")
    assert r1.status_code == 201
    assert r2.status_code == 201
    # Same transfer id returned on replay
    assert r1.json()["id"] == r2.json()["id"]
    # Balance charged only once
    assert _balance("B") == D("100")
    assert _balance("A") == D("2000") - D("100") - D(r1.json()["fee"])


def test_idempotency_different_keys_are_separate():
    """Different Idempotency-Keys create two distinct transfers."""
    _acc("A", 2000)
    _acc("B", 0)
    r1 = _transfer(100, key="k1")
    r2 = _transfer(100, key="k2")
    assert r1.json()["id"] != r2.json()["id"]
    assert _balance("B") == D("200")


def test_idempotency_no_key_not_deduplicated():
    """Requests without an Idempotency-Key are always separate transfers."""
    _acc("A", 2000)
    _acc("B", 0)
    r1 = _transfer(100)
    r2 = _transfer(100)
    assert r1.json()["id"] != r2.json()["id"]
    assert _balance("B") == D("200")


# ---------------------------------------------------------------------------
# Atomicity
# ---------------------------------------------------------------------------

def test_failed_transfer_no_transfer_record():
    """A failed transfer must not leave a record in store.transfers."""
    _acc("A", 10)
    _acc("B", 0)
    _transfer(1000)  # insufficient funds
    assert len(store.transfers) == 0


def test_failed_transfer_balances_unchanged():
    """Balances must not change when transfer fails."""
    _acc("A", 50)
    _acc("B", 100)
    _transfer(200)  # insufficient funds
    assert _balance("A") == D("50")
    assert _balance("B") == D("100")


# ---------------------------------------------------------------------------
# Decimal precision
# ---------------------------------------------------------------------------

def test_balance_exact_after_decimal_transfer():
    """A:100.10, transfer 10.10 → fee = 10.10×0.005 = 0.0505 → 0.05 (ROUND_HALF_UP) → A:89.95"""
    _acc("A", "100.10")
    _acc("B", 0)
    resp = _transfer("10.10")
    fee = D(resp.json()["fee"])
    expected = D("100.10") - D("10.10") - fee
    assert _balance("A") == expected


def test_no_float_drift_repeated_transfers():
    """10 transfers of 0.10 → B should have exactly 1.00 (no float drift)."""
    _acc("A", 100)
    _acc("B", 0)
    for _ in range(10):
        _transfer("0.10")
    assert _balance("B") == D("1.00")


# ---------------------------------------------------------------------------
# PII — logs must not contain personal data
# ---------------------------------------------------------------------------

def test_logs_no_pii(caplog):
    """Logs must not contain owner names or IBANs."""
    _acc("A", 1000, owner="Ayse Demir", iban="TR544675118651433004071029")
    _acc("B", 0, owner="Mehmet Arslan", iban="TR142771657106125823036929")
    with caplog.at_level(logging.DEBUG):
        _transfer(100)
    sensitive = [
        "Ayse Demir",
        "Mehmet Arslan",
        "TR544675118651433004071029",
        "TR142771657106125823036929",
    ]
    leaked = [s for s in sensitive if s in caplog.text]
    assert not leaked, f"PII found in logs: {leaked}"


# ---------------------------------------------------------------------------
# Get transfer
# ---------------------------------------------------------------------------

def test_get_transfer_success():
    _acc("A", 1000)
    _acc("B", 0)
    created = _transfer(100)
    tid = created.json()["id"]
    resp = client.get(f"/transfers/{tid}")
    assert resp.status_code == 200
    assert resp.json()["id"] == tid


def test_get_transfer_not_found_404():
    resp = client.get("/transfers/does-not-exist")
    _assert_error_envelope(resp, 404, "TRANSFER_NOT_FOUND")


# ---------------------------------------------------------------------------
# Reports endpoint
# ---------------------------------------------------------------------------

def test_transfers_by_owner_returns_list():
    _acc("A", 1000, owner="Alice")
    _acc("B", 0)
    _transfer(50)
    resp = client.get("/reports/transfers?owner=Alice")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)
    assert len(resp.json()) >= 1
