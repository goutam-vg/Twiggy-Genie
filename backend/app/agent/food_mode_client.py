"""Authenticated client helper for switching active food mode via `/api/me/food-mode`."""

from typing import Optional
import httpx


async def submit_food_mode_update(
    *,
    base_url: str,
    bearer_token: str,
    food_mode: Optional[str],
    transport: Optional[httpx.AsyncBaseTransport] = None,
    timeout_seconds: float = 10.0,
) -> Optional[dict]:
    """Call `PATCH /api/me/food-mode` using the user's authenticated Bearer token."""
    url = f"{base_url.rstrip('/')}/api/me/food-mode"
    headers = {"Authorization": f"Bearer {bearer_token.strip()}"}
    client_kwargs = {
        "headers": headers,
        "timeout": httpx.Timeout(timeout_seconds, connect=5.0),
        "trust_env": False,
    }
    if transport is not None:
        client_kwargs["transport"] = transport

    async with httpx.AsyncClient(**client_kwargs) as client:
        resp = await client.patch(url, json={"food_mode": food_mode})
        resp.raise_for_status()
        return resp.json()
