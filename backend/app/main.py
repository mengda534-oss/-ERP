import logging
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from app.core.config import Settings

logger = logging.getLogger("uvicorn.error")


class Health(BaseModel):
    status: Literal["ok"] = "ok"


class ApiError(BaseModel):
    code: str
    message: str
    request_id: str


async def handle_http_error(request: Request, exc: HTTPException) -> JSONResponse:
    error = ApiError(
        code={404: "not_found", 405: "method_not_allowed"}.get(
            exc.status_code, "http_error"
        ),
        message=str(exc.detail),
        request_id=uuid4().hex,
    )
    logger.info("request_id=%s status=%s", error.request_id, exc.status_code)
    return JSONResponse(
        error.model_dump(), status_code=exc.status_code, headers=exc.headers
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(
        title="伍德智营 ERP",
        openapi_url="/openapi.json" if settings.app_env == "development" else None,
    )
    app.add_exception_handler(HTTPException, handle_http_error)

    @app.get("/api/v1/health", summary="检查 API 进程存活状态")
    async def health() -> Health:
        return Health()

    return app


app = create_app()
