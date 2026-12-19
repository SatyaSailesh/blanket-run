from uuid import uuid4

import logging

from fastapi import FastAPI, Request
from starlette.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.responses import Response

from .contracts.blanket_run import Error
from .repositories import RuleViolation

ERRORS = {
    400: ("INVALID_REQUEST", "Invalid request"),
    401: ("UNAUTHENTICATED", "Unauthenticated"),
    403: ("FORBIDDEN", "Forbidden"),
    404: ("NOT_FOUND", "Not found"),
    405: ("METHOD_NOT_ALLOWED", "Method not allowed"),
    409: ("CONFLICT", "Conflict"),
    422: ("VALIDATION_ERROR", "Validation failed"),
    500: ("INTERNAL_ERROR", "Internal server error"),
    503: ("DEPENDENCY_UNAVAILABLE", "Dependency unavailable"),
}
# Routing errors and unexpected failures are outside the operation response list.
ERROR_RESPONSES = {
    status: {"model": Error, "description": message}
    for status, (_, message) in ERRORS.items()
    if status not in {405, 500}
}


def error_response(
    status: int, headers: dict[str, str] | None = None, *, detail: str | None = None,
) -> JSONResponse:
    code, message = ERRORS.get(status, ("HTTP_ERROR", "Request failed"))
    body = Error(code=code, message=detail or message, request_id=str(uuid4()))
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


class ApiCORS(CORSMiddleware):
    def preflight_response(self, request_headers: Headers) -> Response:
        response = super().preflight_response(request_headers)
        if response.status_code == 400:
            # Middleware rejections bypass FastAPI's exception handlers.
            headers = {k: v for k, v in response.headers.items() if not k.startswith("content-")}
            return error_response(400, headers)
        return response


def register_errors(app: FastAPI) -> None:
    @app.exception_handler(RuleViolation)
    async def rule_error(request: Request, exc: RuleViolation) -> JSONResponse:
        actor = getattr(request.state, "mutation_actor", None)
        if exc.status == 409 and actor:
            # This is a rejected HTTP attempt, outside the rolled-back transaction.
            try:
                await run_in_threadpool(request.app.state.repository.record_conflict,
                                        actor, request.scope["route"].operation_id)
            except RuleViolation:
                logging.getLogger(__name__).warning("Could not record rejected operation")
        return error_response(exc.status, detail=str(exc))

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return error_response(exc.status_code, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(422)

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        return error_response(500)
