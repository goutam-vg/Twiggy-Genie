"""Request-scoped MCP bearer authentication backed by AuthService."""

from collections.abc import Callable

import anyio
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.fastmcp.exceptions import ToolError
from pymongo.database import Database

from ..core.config import Settings
from ..core.exceptions import AuthError
from ..models import UserDocument
from ..repositories import TokenRevocationRepository, UserRepository
from ..services import AuthService


class TwiggyTokenVerifier(TokenVerifier):
    """Official MCP SDK TokenVerifier delegating to Twiggy AuthService."""

    def __init__(self, db_getter: Callable[[], Database], settings: Settings) -> None:
        self._db_getter = db_getter
        self._settings = settings

    async def verify_token(self, token: str) -> AccessToken | None:
        """Verify JWT signature, expiry, revocation status, and active user record."""
        db = self._db_getter()
        auth_service = AuthService(
            user_repo=UserRepository(db),
            revocation_repo=TokenRevocationRepository(db),
            settings=self._settings,
        )
        try:
            ctx = await anyio.to_thread.run_sync(auth_service.authenticate_token, token)
        except AuthError:
            return None
        except Exception:
            return None

        return AccessToken(
            token=token,
            client_id=ctx.user.id,
            scopes=["twiggy:user"],
            expires_at=int(ctx.token_payload.exp.timestamp()),
            subject=ctx.user.id,
            claims={
                "jti": ctx.token_payload.jti,
                "role": ctx.token_payload.role,
            },
        )


async def resolve_authenticated_user(
    db_getter: Callable[[], Database],
    settings: Settings,
) -> UserDocument:
    """Resolve the active UserDocument strictly from request-scoped bearer context."""
    access_token = get_access_token()
    if access_token is None or not access_token.token:
        raise ToolError("Authentication required: missing bearer token.")

    db = db_getter()
    auth_service = AuthService(
        user_repo=UserRepository(db),
        revocation_repo=TokenRevocationRepository(db),
        settings=settings,
    )
    try:
        ctx = await anyio.to_thread.run_sync(
            auth_service.authenticate_token,
            access_token.token,
        )
        return ctx.user
    except AuthError as exc:
        raise ToolError(str(exc)) from exc
