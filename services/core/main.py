"""Aurora Core: account and transfer API."""

from fastapi import FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from . import reports, service, store
from .models import AccountCreate, ArchiveRequest, TransferRequest
from .service import CoreError, serialise

app = FastAPI(title="Aurora Core", version="0.1.0")


def _error(code: str, message: str, status: int) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return _error("VALIDATION_ERROR", str(exc.errors()[0].get("msg", "Validation error")), 422)


@app.exception_handler(CoreError)
async def core_error_handler(request: Request, exc: CoreError):
    return _error(exc.code, exc.message, exc.http_status)


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    return _error("INTERNAL_ERROR", "Beklenmeyen bir hata oluştu", 500)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/accounts", status_code=201)
def create_account(data: AccountCreate):
    return service.create_account(data)


@app.get("/accounts/{account_id}")
def get_account(account_id: str):
    account = store.accounts.get(account_id)
    if account is None:
        raise CoreError("ACCOUNT_NOT_FOUND", "Account not found", 404)
    return serialise(account)


@app.post("/transfers", status_code=201)
def create_transfer(req: TransferRequest, idempotency_key: str | None = Header(default=None)):
    return service.execute_transfer(req, idempotency_key)


@app.get("/transfers/{transfer_id}")
def get_transfer(transfer_id: str):
    transfer = store.transfers.get(transfer_id)
    if transfer is None:
        raise CoreError("TRANSFER_NOT_FOUND", "Transfer not found", 404)
    return serialise(transfer)


@app.get("/reports/transfers")
def transfers_by_owner(owner: str):
    return reports.find_transfers_by_owner(owner)


@app.post("/reports/archive")
def archive(req: ArchiveRequest):
    return {"exit_code": reports.archive_statements(req.filename)}
