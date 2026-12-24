"""FastAPI application factory, exception handlers, and `/mcp` mount for Twiggy Genie."""

from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.database import Database

from .api.routes_auth import router as auth_router
from .api.routes_cart import router as cart_router
from .api.routes_dishes import router as dishes_router
from .api.routes_eval import router as eval_router
from .api.routes_genie import router as genie_router
from .api.routes_orders import router as orders_router
from .api.routes_profile import router as profile_router
from .api.routes_restaurants import router as restaurants_router
from .core.config import Settings, get_settings
from .core.exceptions import (
    AuthError,
    ConfirmationError,
    ConflictError,
    DuplicateEmailError,
    EligibilityError,
    ForbiddenAccessError,
    LLMProviderError,
    NotFoundError,
)
from .database import MongoDatabaseManager, ensure_indexes
from .mcp import create_mcp_server


def create_app(
    *,
    db: Optional[Database] = None,
    settings: Optional[Settings] = None,
    llm_provider: Optional[object] = None,
) -> FastAPI:
    """Create and configure the Twiggy Genie FastAPI application with `/mcp` mounted."""
    resolved_settings = settings or get_settings()

    def _get_runtime_db() -> Database:
        if getattr(app.state, "db", None) is not None:
            return app.state.db
        return app.state.db_manager.get_database()

    mcp_server = create_mcp_server(db_getter=_get_runtime_db, settings=resolved_settings)
    mcp_http_app = mcp_server.streamable_http_app()

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI):
        if db is not None:
            app_instance.state.db = db
            app_instance.state.db_manager = None
            async with mcp_server.session_manager.run():
                yield
        else:
            manager = MongoDatabaseManager(settings=resolved_settings)
            manager.ping()
            manager.ensure_collections()
            ensure_indexes(manager.get_database(), include_text_indexes=True)
            app_instance.state.db = None
            app_instance.state.db_manager = manager
            try:
                async with mcp_server.session_manager.run():
                    yield
            finally:
                manager.close()

    app = FastAPI(
        title=resolved_settings.app_name,
        version="0.7.0",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.db = db
    app.state.db_manager = None
    app.state.mcp_server = mcp_server
    app.state.genie_llm_provider = llm_provider

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Mcp-Session-Id", "Mcp-Protocol-Version", "X-Conversation-Id"],
    )

    @app.exception_handler(AuthError)
    async def handle_auth_error(_request: Request, exc: AuthError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": str(exc)},
            headers={"WWW-Authenticate": "Bearer"},
        )

    @app.exception_handler(DuplicateEmailError)
    async def handle_duplicate_email(_request: Request, exc: DuplicateEmailError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc)},
        )

    @app.exception_handler(ForbiddenAccessError)
    async def handle_forbidden(_request: Request, exc: ForbiddenAccessError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"detail": str(exc)},
        )

    @app.exception_handler(NotFoundError)
    async def handle_not_found(_request: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": str(exc)},
        )

    @app.exception_handler(ConflictError)
    async def handle_conflict(_request: Request, exc: ConflictError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc)},
        )

    @app.exception_handler(EligibilityError)
    async def handle_eligibility(_request: Request, exc: EligibilityError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": str(exc)},
        )

    @app.exception_handler(ConfirmationError)
    async def handle_confirmation(_request: Request, exc: ConfirmationError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": str(exc)},
        )

    @app.exception_handler(ValueError)
    async def handle_value_error(_request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": str(exc)},
        )

    @app.exception_handler(LLMProviderError)
    async def handle_llm_provider_error(_request: Request, exc: LLMProviderError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": str(exc)},
        )

    @app.get("/health", tags=["system"])
    def health_check() -> dict[str, str]:
        return {"status": "ok", "service": resolved_settings.app_name}

    app.include_router(auth_router)
    app.include_router(profile_router)
    app.include_router(eval_router)
    app.include_router(restaurants_router)
    app.include_router(dishes_router)
    app.include_router(cart_router)
    app.include_router(orders_router)
    app.include_router(genie_router)

    # Mount Streamable HTTP MCP endpoint (`/mcp`) after REST routers so `/mcp` works directly
    # with zero trailing-slash redirect and without shadowing `/api/*` or `/health`.
    app.mount("/", mcp_http_app)

    return app


app = create_app()
