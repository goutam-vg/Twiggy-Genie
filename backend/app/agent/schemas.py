"""Typed request, trace, conversation, and SSE event schemas for Genie Agent."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..models import ConversationMessage


class AgentEventType(str, Enum):
    """Supported Server-Sent Events emitted by `POST /api/genie/chat`."""

    MESSAGE_START = "message_start"
    MESSAGE_DELTA = "message_delta"
    TOOL_CALL_STARTED = "tool_call_started"
    TOOL_CALL_COMPLETED = "tool_call_completed"
    TOOL_CALL_FAILED = "tool_call_failed"
    CART_UPDATED = "cart_updated"
    FOOD_MODE_UPDATED = "food_mode_updated"
    RECOMMENDATIONS_CREATED = "recommendations_created"
    ORDER_PREVIEW_CREATED = "order_preview_created"
    CONFIRMATION_REQUIRED = "confirmation_required"
    ORDER_PLACED = "order_placed"
    ORDER_STATUS_UPDATED = "order_status_updated"
    CLARIFICATION_REQUIRED = "clarification_required"
    ERROR = "error"
    MESSAGE_COMPLETED = "message_completed"


class GenieChatRequest(BaseModel):
    """Payload accepted by `POST /api/genie/chat`."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: Optional[str] = Field(default=None, max_length=128)

    @field_validator("message")
    @classmethod
    def validate_non_blank_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("message cannot be empty or whitespace")
        return cleaned

    @field_validator("conversation_id")
    @classmethod
    def clean_conversation_id(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class LLMUsage(BaseModel):
    """Token accounting reported by an LLM provider."""

    model_config = ConfigDict(extra="forbid")

    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ToolTraceRecord(BaseModel):
    """Redacted execution record for a single MCP tool call."""

    model_config = ConfigDict(extra="forbid")

    id: str
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None
    duration_ms: int = 0
    status: Literal["completed", "failed", "blocked"] = "completed"
    result_summary: Optional[str] = None
    error: Optional[str] = None


class PendingConfirmationState(BaseModel):
    """Pending order confirmation tied strictly to user, conversation, and cart version."""

    model_config = ConfigDict(extra="ignore")

    confirmation_id: str
    user_id: str
    conversation_id: str
    cart_version: int
    restaurant_id: str
    restaurant_name: str
    items: List[Dict[str, Any]] = Field(default_factory=list)
    subtotal: int
    total: int
    eta_minutes: int
    requires_high_value_approval: bool = False
    high_value_approved: bool = False
    high_value_prompt_count: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime


class ConversationSummary(BaseModel):
    """Summary metadata returned by `GET /api/genie/conversations`."""

    model_config = ConfigDict(extra="forbid")

    id: str
    title: Optional[str] = None
    message_count: int
    last_restaurant_id: Optional[str] = None
    last_restaurant_name: Optional[str] = None
    has_pending_confirmation: bool = False
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    """List of conversations owned by the authenticated user."""

    model_config = ConfigDict(extra="forbid")

    total: int
    conversations: List[ConversationSummary]


class ConversationDetailResponse(BaseModel):
    """Detailed persisted conversation history returned to its owner."""

    model_config = ConfigDict(extra="forbid")

    id: str
    user_id: str
    title: Optional[str] = None
    messages: List[ConversationMessage] = Field(default_factory=list)
    pending_clarification: Optional[Dict[str, Any]] = None
    pending_confirmation: Optional[Dict[str, Any]] = None
    pending_mode_switch: Optional[Dict[str, Any]] = None
    last_restaurant_id: Optional[str] = None
    last_restaurant_name: Optional[str] = None
    active_constraints: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime
