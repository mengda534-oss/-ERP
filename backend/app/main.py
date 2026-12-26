import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app.core.config import Settings
from app.core.database import database_engine, database_ready
from app.modules.access.router import router as access_router
from app.modules.auth.router import router
from app.modules.auth.schemas import ApiError
from app.modules.budgets.router import router as budgets_router
from app.modules.customers.router import router as customers_router
from app.modules.people.router import router as people_router
from app.modules.projects.router import router as projects_router
from app.modules.settlements.router import router as settlements_router

logger = logging.getLogger("uvicorn.error")


class Health(BaseModel):
    status: Literal["ok"] = "ok"


class Ready(BaseModel):
    status: Literal["ready"] = "ready"


async def validation_error(request: Request, exc: RequestValidationError):
    fields = {
        ".".join(map(str, e["loc"][1:])) or "body": "请检查格式或长度。"
        for e in exc.errors()
    }
    return await handle_http_error(request, HTTPException(422, fields))


async def database_error(request: Request, exc: SQLAlchemyError):
    sqlstate = getattr(getattr(exc, "orig", None), "sqlstate", None)
    logger.warning(
        "database_error request_id=%s type=%s sqlstate=%s",
        request.state.request_id,
        type(exc).__name__,
        sqlstate,
    )
    if sqlstate in ("40001", "40P01"):
        # 死锁或序列化冲突已由会话回滚；按并发修订冲突交给客户端核对重试。
        return await handle_http_error(
            request, HTTPException(409, "并发操作冲突，请刷新后重试。")
        )
    return await handle_http_error(request, HTTPException(503, "数据库尚未就绪"))


async def handle_http_error(request: Request, exc: HTTPException) -> JSONResponse:
    error = ApiError(
        fields=exc.detail if isinstance(exc.detail, dict) else None,
        code={
            401: "unauthorized",
            403: "forbidden",
            409: "conflict",
            422: "validation_error",
            404: "not_found",
            405: "method_not_allowed",
            503: "not_ready",
        }.get(exc.status_code, "http_error"),
        message="请检查输入内容。" if isinstance(exc.detail, dict) else str(exc.detail),
        request_id=request.state.request_id,
    )
    logger.info("request_id=%s status=%s", error.request_id, exc.status_code)
    return JSONResponse(
        error.model_dump(exclude_none=True),
        status_code=exc.status_code,
        headers=exc.headers,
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
    app.state.settings = settings
    app.include_router(router)
    app.include_router(access_router)
    app.include_router(people_router)
    app.include_router(customers_router)
    app.include_router(projects_router)
    app.include_router(budgets_router)
    app.include_router(settlements_router)
    app.add_exception_handler(RequestValidationError, validation_error)
    app.add_exception_handler(SQLAlchemyError, database_error)

    @app.middleware("http")
    async def protect_identity(request: Request, call_next):
        request.state.request_id = uuid4().hex
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        if request.url.path.startswith("/api/v1/"):
            response.headers["Cache-Control"] = "no-store"
        return response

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
