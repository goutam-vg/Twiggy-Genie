"""Token revocation model for the `token_revocations` collection."""

from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field


class TokenRevocationDocument(BaseModel):
    """MongoDB document schema for revoked JWT/bearer tokens."""

    model_config = ConfigDict(extra="ignore")

    jti: str = Field(..., min_length=1)
    user_id: str = Field(..., min_length=1)
    revoked_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime
