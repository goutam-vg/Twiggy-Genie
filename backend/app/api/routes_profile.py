"""Authenticated user profile routes (`GET /api/me`, `PATCH /api/me`)."""

from typing import Optional

from fastapi import APIRouter, Depends, Query

from ..core.exceptions import ForbiddenAccessError
from ..models import UserDocument
from ..schemas import FoodModeUpdateRequest, ProfileUpdateRequest, UserPublic
from ..services.auth_service import AuthService
from .dependencies import get_auth_service, get_current_user

router = APIRouter(prefix="/api", tags=["profile"])


@router.get("/me", response_model=UserPublic)
def get_my_profile(
    user_id: Optional[str] = Query(default=None),
    current_user: UserDocument = Depends(get_current_user),
) -> UserPublic:
    """Return the authenticated user's profile, rejecting cross-user queries."""
    if user_id is not None and user_id != current_user.id:
        raise ForbiddenAccessError("Cannot access another user's profile.")
    return UserPublic.from_user_doc(current_user)


@router.patch("/me", response_model=UserPublic)
def update_my_profile(
    payload: ProfileUpdateRequest,
    current_user: UserDocument = Depends(get_current_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> UserPublic:
    """Update the authenticated user's dietary and delivery preferences."""
    return auth_service.update_profile(current_user, payload)


@router.patch("/me/food-mode", response_model=UserPublic)
def set_my_food_mode(
    payload: FoodModeUpdateRequest,
    current_user: UserDocument = Depends(get_current_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> UserPublic:
    """Explicitly update the active food mode (`all`, `veg`, `nonveg`, `egg`, `jain`, or null) without overwriting saved default diet."""
    return auth_service.set_food_mode(current_user, payload)


@router.get("/users/{target_user_id}", response_model=UserPublic)
def get_user_by_id_restricted(
    target_user_id: str,
    current_user: UserDocument = Depends(get_current_user),
) -> UserPublic:
    """Prevent cross-user profile retrieval by ID."""
    if target_user_id != current_user.id:
        raise ForbiddenAccessError("Cannot access another user's profile.")
    return UserPublic.from_user_doc(current_user)
