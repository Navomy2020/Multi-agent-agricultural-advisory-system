"""Errors the API answers in the contract's shape: ``{error_code, message: {key, params}}``."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ApiError(Exception):
    """Raise it anywhere in a request; the handler below turns it into the contract's error body.
    Raising (instead of returning) also rolls the request's database transaction back."""

    def __init__(self, status: int, error_code: str, key: str, **params: Any) -> None:
        super().__init__(f"{status} {error_code}")
        self.status = status
        self.error_code = error_code
        self.key = key
        self.params = params

    def body(self) -> dict[str, Any]:
        return {"error_code": self.error_code, "message": {"key": self.key, "params": self.params}}


def bad_request() -> ApiError:
    return ApiError(400, "BAD_REQUEST", "err.bad_request")


def not_found(resource: str) -> ApiError:
    return ApiError(404, "NOT_FOUND", "err.not_found", resource=resource)


def wrong_state(state: str) -> ApiError:
    return ApiError(409, "CASE_WRONG_STATE", "err.case_wrong_state", state=state)


def answer_conflict(key: str, state: str, case_id: object) -> ApiError:
    """409 for POST /health/answer. Same code as every wrong-state error (the app already handles
    CASE_WRONG_STATE); ``key`` says why. ``params.get_case`` tells the app which call to make
    next: GET it to see where the case really stands (this is how a lost-response retry recovers)."""
    return ApiError(409, "CASE_WRONG_STATE", key, state=state, case_id=str(case_id),
                    get_case=f"/health/cases/{case_id}")


def plan_unavailable() -> ApiError:
    """500: no valid plan could be made. The reason goes to the server log, not to the farmer."""
    return ApiError(500, "PLAN_UNAVAILABLE", "err.plan.unavailable")


def validation(field: str, key: str = "err.validation") -> ApiError:
    return ApiError(422, "VALIDATION_ERROR", key, field=field)


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(exc.body(), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's own 422 body is not the contract's Error; name the first bad field instead.
        loc = exc.errors()[0]["loc"] if exc.errors() else ()
        field = str(loc[-1]) if loc else "request"
        return JSONResponse(validation(field).body(), status_code=422)
