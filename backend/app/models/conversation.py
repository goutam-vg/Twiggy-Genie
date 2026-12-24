"""Conversation persistence models for the `conversations` collection."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class ConversationMessage(BaseModel):
    """Single message turn stored inside a Genie conversation."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1)
    role: Literal["user", "assistant", "tool"]
    content: str = Field(default="")
    tool_calls: List[Dict[str, Any]] = Field(default_factory=list)
    tool_results: List[Dict[str, Any]] = Field(default_factory=list)
    recommendations: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ConversationDocument(BaseModel):
    """MongoDB document schema for the `conversations` collection."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1)
    user_id: str = Field(..., min_length=1)
    title: Optional[str] = Field(default=None, max_length=200)
    messages: List[ConversationMessage] = Field(default_factory=list)
    pending_clarification: Optional[Dict[str, Any]] = Field(default=None)
    pending_confirmation: Optional[Dict[str, Any]] = Field(default=None)
    pending_mode_switch: Optional[Dict[str, Any]] = Field(default=None)
    last_restaurant_id: Optional[str] = Field(default=None)
    last_restaurant_name: Optional[str] = Field(default=None)
    active_constraints: Optional[Dict[str, Any]] = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
