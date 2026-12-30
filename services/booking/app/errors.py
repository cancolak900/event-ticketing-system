import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import OperationalError, TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException

log = logging.getLogger("booking")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details


class ErrorBody(BaseModel):
    code: str = Field(description="Stable, for programs", examples=["VALIDATION_ERROR"])
    message: str = Field(description="For people", examples=["Some fields are not valid."])
    details: dict | None = Field(default=None, examples=[{"fields": [{"field": "quantity", "message": "…"}]}])


class ErrorResponse(BaseModel):
    error: ErrorBody


def _response(status: int, code: str, message: str, details=None, headers=None) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "details": details}}
    return JSONResponse(jsonable_encoder(body), status_code=status, headers=headers)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    def api_error(_: Request, e: ApiError):
        return _response(e.status, e.code, e.message, e.details)

    @app.exception_handler(RequestValidationError)
    def validation_error(_: Request, e: RequestValidationError):
        fields = [{"field": ".".join(str(p) for p in x["loc"][1:]), "message": x["msg"]} for x in e.errors()]
        return _response(422, "VALIDATION_ERROR", "Some fields are not valid.", {"fields": fields})

    @app.exception_handler(HTTPException)
    def http_error(_: Request, e: HTTPException):
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(e.status_code, "HTTP_ERROR")
        return _response(e.status_code, code, str(e.detail), headers=e.headers)

    @app.exception_handler(OperationalError)
    @app.exception_handler(PoolTimeout)
    def database_unavailable(_: Request, e: Exception):
        log.error("database unavailable: %s", type(e).__name__)
        return _response(503, "DATABASE_UNAVAILABLE", "Bookings are not available right now. Try again shortly.",
                         headers={"Retry-After": "5"})

    @app.exception_handler(Exception)
    def unexpected(_: Request, e: Exception):
        log.exception("unexpected error", exc_info=e)
        return _response(500, "INTERNAL_ERROR", "Something went wrong.")
