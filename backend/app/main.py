import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app.core.config import Settings
from app.core.database import database_engine, database_ready

logger = logging.getLogger("uvicorn.error")


class Health(BaseModel):
    status: Literal["ok"] = "ok"


class Ready(BaseModel):
    status: Literal["ready"] = "ready"


class ApiError(BaseModel):
    code: str
    message: str
    request_id: str


async def handle_http_error(request: Request, exc: HTTPException) -> JSONResponse:
    error = ApiError(
        code={404: "not_found", 405: "method_not_allowed", 503: "not_ready"}.get(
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

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = None
        try:
            engine = database_engine(settings.database_url)
        except (ValueError, SQLAlchemyError):
            logger.warning("数据库连接配置缺失或无效")
        app.state.engine = engine
        try:
            yield
        finally:
            if engine is not None:
                await asyncio.to_thread(engine.dispose)

    app = FastAPI(
        lifespan=lifespan,
        title="伍德项目成本管理系统",
        openapi_url="/openapi.json" if settings.app_env == "development" else None,
    )
    app.add_exception_handler(HTTPException, handle_http_error)

    @app.get("/api/v1/health", summary="检查 API 进程存活状态")
    async def health() -> Health:
        return Health()

    @app.get(
        "/api/v1/ready",
        summary="检查数据库连接和版本",
        responses={503: {"model": ApiError}},
    )
    async def ready() -> Ready:
        engine = app.state.engine
        try:
            if engine is not None and await asyncio.wait_for(
                asyncio.to_thread(database_ready, engine), timeout=3
            ):
                return Ready()
        except (SQLAlchemyError, asyncio.TimeoutError):
            pass
        raise HTTPException(503, "数据库尚未就绪")

    return app


app = create_app()
