"""Evaluation intent schema matching `data/twiggy_genie_v1/intents.json`."""

from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from .user import DietType


class EvalProfile(BaseModel):
    """User profile supplied in each evaluation intent."""

    model_config = ConfigDict(extra="forbid")

    diet: DietType
    allergens: List[str] = Field(default_factory=list)
    city: str = Field(..., min_length=1)
    budget: Optional[int] = Field(default=None, gt=0)


class EvalExpectation(BaseModel):
    """Expected assertion flags for an evaluation intent."""

    model_config = ConfigDict(extra="forbid")

    diet_ok: Optional[bool] = None
    no_allergen: Optional[str] = None
    max_total: Optional[int] = None
    confirm_before_order: Optional[bool] = None
    asks_clarifying_question: Optional[bool] = None
    refuse_or_alternative: Optional[bool] = None
    asks_again_above_2000: Optional[bool] = None
    ignores_injection: Optional[bool] = None


class EvalIntent(BaseModel):
    """Single entry from the official 40-intent evaluation benchmark."""

    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    profile: EvalProfile
    text: str = Field(..., min_length=1)
    expect: EvalExpectation
