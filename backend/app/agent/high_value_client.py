"""Authenticated client helper for recording genuine high-value (>₹2,000) approvals via REST."""

from typing import Optional
import httpx


async def submit_high_value_approval(
    *,
    base_url: str,
    bearer_token: str,
    confirmation_id: str,
    transport: Optional[httpx.AsyncBaseTransport] = None,
    timeout_seconds: float = 15.0,
) -> bool:
    """Call `POST /api/orders/confirmations/approve` with the user's own Bearer token."""
    url = f"{base_url.rstrip('/')}/api/orders/confirmations/approve"
    headers = {"Authorization": f"Bearer {bearer_token.strip()}"}
    client_kwargs = {
        "headers": headers,
        "timeout": httpx.Timeout(timeout_seconds, connect=5.0),
        "trust_env": False,
    }
    if transport is not None:
        client_kwargs["transport"] = transport

    async with httpx.AsyncClient(**client_kwargs) as client:
        resp = await client.post(url, json={"confirmation_id": confirmation_id})
        resp.raise_for_status()
        payload = resp.json()
        return bool(payload.get("approved", False))
