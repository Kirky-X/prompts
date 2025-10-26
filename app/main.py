# app/main.py (修复日志时间和健康检查)
"""
FastAPI主应用
负责应用初始化、配置加载、中间件和API路由集成
优化：全局异常处理器统一JSON返回；添加更多异常处理
"""
import time  # 修复import
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api import prompts, roles
from .config import settings
from .database import db
from .dependencies import get_db_session, get_embedding_service
from .exceptions import (
    ConcurrencyException,
    InvalidDataException,
    PromptNotFoundException,
    ValidationError,
    VersionNotFoundException,
)


# =================================================================
# 1. 应用生命周期管理
# =================================================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    应用启动/关闭钩子：初始化数据库连接、日志等
    """
    # 启动时
    logger.info(f"启动 {settings.api_title} v{settings.api_version}")
    if not db.check_connection():
        logger.error("数据库连接失败，应用启动中止")
        raise RuntimeError("Database connection failed")

    # 关闭时
    yield
    db.close()
    logger.info("应用关闭")


# =================================================================
# 2. 初始化FastAPI应用
# =================================================================
app = FastAPI(
    title=settings.api_title,
    description=settings.api_description,
    version=settings.api_version,
    lifespan=lifespan,  # 使用生命周期管理
)

# 添加CORS中间件（优化：支持跨域，如果前端分离）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产时限制具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =================================================================
# 3. 设置全局异常处理器（优化：统一处理所有异常，返回JSON错误）
# =================================================================
@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    logger.warning(f"HTTP错误 {exc.status_code}: {request.url} - {exc.detail}")
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=exc.headers,
    )


@app.exception_handler(PromptNotFoundException)
async def prompt_not_found_handler(request: Request, exc: PromptNotFoundException):
    logger.warning(f"Prompt未找到: {request.url} - {str(exc)}")
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(VersionNotFoundException)
async def version_not_found_handler(request: Request, exc: VersionNotFoundException):
    logger.warning(f"版本未找到: {request.url} - {str(exc)}")
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(ConcurrencyException)
async def concurrency_handler(request: Request, exc: ConcurrencyException):
    logger.warning(f"并发冲突: {request.url} - {str(exc)}")
    return JSONResponse(
        status_code=409,
        content={"detail": "资源已被他人修改，请刷新后重试。" + str(exc)},
    )


@app.exception_handler(InvalidDataException)
async def invalid_data_handler(request: Request, exc: InvalidDataException):
    logger.warning(f"无效数据: {request.url} - {str(exc)}")
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(ValidationError)
async def validation_exception_handler(
    request: Request, exc: ValidationError
) -> JSONResponse:
    """处理Pydantic验证错误"""
    return JSONResponse(
        status_code=422,
        content={
            "error": "Validation Error",
            "details": exc.errors,
            "message": "请求数据验证失败",
        },
    )


# 通用500处理器（优化：捕获未处理异常）
@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """处理所有未捕获的异常"""
    logger.error(
        f"未处理的异常: {str(exc)}",
        extra={"path": str(request.url), "method": request.method},
    )
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal Server Error",
            "message": "服务器内部错误，请稍后重试",
        },
    )


# =================================================================
# 4. 请求日志中间件（优化：添加请求追踪）
# =================================================================
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()  # 修复
    response = await call_next(request)
    process_time = time.time() - start_time  # 修复
    client_host = request.client.host if request.client else "unknown"
    logger.info(
        f"{client_host} - '{request.method} {request.url.path} "
        f"{response.status_code} {process_time * 1000:.0f}ms'"
    )
    return response


# =================================================================
# 5. 集成API路由
# =================================================================
app.include_router(prompts.router, prefix="/api/v1")
app.include_router(roles.router, prefix="/api/v1")


# =================================================================
# 6. 健康检查和元数据端点（优化：添加数据库健康检查）
# =================================================================
@app.get("/", tags=["Health Check"])
def read_root():
    """
    根路径，用于简单的服务健康检查。
    """
    return {
        "status": "ok",
        "service": settings.api_title,
        "version": settings.api_version,
        "environment": settings.environment,
    }


@app.get("/health", tags=["Health Check"])
def health_check(
    session: Session = Depends(get_db_session),
    embedding_svc=Depends(get_embedding_service),
):
    """
    详细健康检查，包括数据库连接和Embedding服务。
    """
    health_status = {"status": "healthy", "database": "ok", "embedding_service": "ok"}

    try:
        session.execute(text("SELECT 1"))
    except Exception as e:
        health_status["database"] = "error"
        health_status["status"] = "unhealthy"
        raise HTTPException(status_code=503, detail=f"Database unhealthy: {str(e)}")

    try:
        # 简单Embedding检查
        embedding_svc.generate_embedding("test")  # 轻量测试
    except Exception as e:
        # Embedding服务失败不应该导致整个服务不可用
        health_status["embedding_service"] = "warning"
        logger.warning(f"Embedding service warning: {str(e)}")

    return health_status


@app.get("/stats", tags=["Health Check"])
def get_stats(session: Session = Depends(get_db_session)):
    """
    获取系统统计（从services导入，但这里简化）。
    """
    from .services import PromptService

    service = PromptService(session)
    stats = service.get_statistics()
    return stats


logger.info(f"'{settings.api_title}' API 初始化完成。")
