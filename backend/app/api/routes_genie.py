"""Streaming chat and conversation persistence routes for the Genie AI Agent."""

from typing import Optional

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import httpx
from pymongo.database import Database

from ..agent import GenieOrchestrator, create_llm_provider
from ..agent.schemas import (
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationSummary,
    GenieChatRequest,
)
from ..core.config import Settings
from ..core.exceptions import ForbiddenAccessError, MissingTokenError, NotFoundError
from ..repositories import ConversationRepository
from ..services import AuthService
from .dependencies import get_app_settings, get_auth_service, get_db

router = APIRouter(prefix="/api/genie", tags=["genie"])
_BEARER_SCHEME = HTTPBearer(auto_error=False)


def _require_authenticated_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(_BEARER_SCHEME),
    auth_service: AuthService = Depends(get_auth_service),
):
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise MissingTokenError()
    token = credentials.credentials.strip()
    ctx = auth_service.authenticate_token(token)
    return ctx.user, token


class _TestClientMCPTransport(httpx.AsyncBaseTransport):
    """ASGITransport wrapper used only under Starlette TestClient where GET SSE blocks."""

    def __init__(self, app) -> None:
        self._inner = httpx.ASGITransport(app=app)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(status_code=405, request=request)
        return await self._inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self._inner.aclose()


def _resolve_internal_targets(
    request: Request,
    settings: Settings,
) -> tuple[str, str, Optional[httpx.AsyncBaseTransport]]:
    """Determine live HTTP or in-process ASGI targets for `/mcp` and REST endpoints."""
    hostname = (request.url.hostname or "").lower()
    if hostname == "testserver":
        return (
            "http://localhost:8000",
            "http://localhost:8000/mcp",
            _TestClientMCPTransport(request.app),
        )
    forwarded_proto = (
        (request.headers.get("x-forwarded-proto") or "")
        .split(",")[0]
        .strip()
        .lower()
    )
    scheme = forwarded_proto if forwarded_proto in {"http", "https"} else request.url.scheme
    base = f"{scheme}://{request.url.netloc}".rstrip("/")
    if settings.mcp_server_url and settings.mcp_server_url != "http://localhost:8000/mcp":
        return (base, settings.mcp_server_url.strip().rstrip("/"), None)
    if (
        settings.mcp_resource_server_url
        and settings.mcp_resource_server_url != "http://localhost:8000/mcp"
    ):
        return (base, settings.mcp_resource_server_url.strip().rstrip("/"), None)
    return (base, f"{base}/mcp", None)


@router.post("/chat")
async def genie_chat(
    payload: GenieChatRequest,
    request: Request,
    auth_pair=Depends(_require_authenticated_token),
    db: Database = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> StreamingResponse:
    """Stream Genie AI responses and genuine MCP tool-call traces over Server-Sent Events."""
    user, bearer_token = auth_pair
    api_base_url, mcp_url, transport = _resolve_internal_targets(request, settings)

    provider_override = getattr(request.app.state, "genie_llm_provider", None)
    llm_provider = (
        provider_override
        if provider_override is not None
        else create_llm_provider(settings)
    )

    orchestrator = GenieOrchestrator(
        db=db,
        settings=settings,
        llm_provider=llm_provider,
        mcp_url=mcp_url,
        api_base_url=api_base_url,
        http_transport=transport,
    )
    conversation = orchestrator.resolve_conversation(
        user=user,
        conversation_id=payload.conversation_id,
        initial_title=payload.message,
    )

    return StreamingResponse(
        orchestrator.stream_chat(
            user=user,
            bearer_token=bearer_token,
            conversation=conversation,
            message=payload.message,
            is_disconnected_fn=request.is_disconnected,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "X-Conversation-Id": conversation.id,
        },
    )


@router.get("/conversations", response_model=ConversationListResponse)
def list_conversations(
    auth_pair=Depends(_require_authenticated_token),
    db: Database = Depends(get_db),
) -> ConversationListResponse:
    """List conversations belonging strictly to the authenticated user."""
    user, _ = auth_pair
    repo = ConversationRepository(db)
    docs = repo.list_for_user(user.id, limit=50)
    summaries = [
        ConversationSummary(
            id=doc.id,
            title=doc.title,
            message_count=len(doc.messages),
            last_restaurant_id=doc.last_restaurant_id,
            last_restaurant_name=doc.last_restaurant_name,
            has_pending_confirmation=doc.pending_confirmation is not None,
            created_at=doc.created_at,
            updated_at=doc.updated_at,
        )
        for doc in docs
    ]
    return ConversationListResponse(total=len(summaries), conversations=summaries)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation(
    conversation_id: str,
    auth_pair=Depends(_require_authenticated_token),
    db: Database = Depends(get_db),
) -> ConversationDetailResponse:
    """Fetch full history and state of a user-owned conversation."""
    user, _ = auth_pair
    repo = ConversationRepository(db)
    doc = repo.get_by_id_raw(conversation_id)
    if doc is None:
        raise NotFoundError(f"Conversation `{conversation_id}` not found.")
    if doc.user_id != user.id:
        raise ForbiddenAccessError("Cannot access another user's conversation.")
    return ConversationDetailResponse(
        id=doc.id,
        user_id=doc.user_id,
        title=doc.title,
        messages=doc.messages,
        pending_clarification=doc.pending_clarification,
        pending_confirmation=doc.pending_confirmation,
        last_restaurant_id=doc.last_restaurant_id,
        last_restaurant_name=doc.last_restaurant_name,
        active_constraints=doc.active_constraints,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str,
    auth_pair=Depends(_require_authenticated_token),
    db: Database = Depends(get_db),
) -> Response:
    """Delete a conversation only if owned by the authenticated user."""
    user, _ = auth_pair
    repo = ConversationRepository(db)
    doc = repo.get_by_id_raw(conversation_id)
    if doc is None:
        raise NotFoundError(f"Conversation `{conversation_id}` not found.")
    if doc.user_id != user.id:
        raise ForbiddenAccessError("Cannot delete another user's conversation.")
    repo.delete_for_user(conversation_id, user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
