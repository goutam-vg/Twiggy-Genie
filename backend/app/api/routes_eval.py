"""AccioJob automated evaluation token route (`POST /api/eval/token`)."""

from fastapi import APIRouter, Depends

from ..schemas import EvalTokenRequest, EvalTokenResponse
from ..services.auth_service import AuthService
from .dependencies import get_auth_service

router = APIRouter(prefix="/api/eval", tags=["evaluation"])


@router.post("/token", response_model=EvalTokenResponse)
def issue_eval_token(
    payload: EvalTokenRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> EvalTokenResponse:
    """Create a fresh isolated user for evaluation and return `{token}` only."""
    return auth_service.create_eval_token(payload)
