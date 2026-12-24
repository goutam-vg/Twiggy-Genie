"""Shared helpers for parsing SSE streams and driving multi-turn Genie tests over `/mcp`."""

import json
from typing import Any, Dict, List, Optional, Tuple

import httpx


def parse_sse_events(raw_text: str) -> List[Dict[str, Any]]:
    """Parse raw `text/event-stream` response body into ordered event objects."""
    events: List[Dict[str, Any]] = []
    current_event: Optional[str] = None
    data_lines: List[str] = []

    for line in raw_text.splitlines():
        if line == "":
            if current_event or data_lines:
                raw_data = "\n".join(data_lines)
                payload = json.loads(raw_data) if raw_data else {}
                events.append({"event": current_event or payload.get("type"), "payload": payload})
                current_event = None
                data_lines = []
            continue
        if line.startswith("event:"):
            current_event = line[len("event:") :].strip()
        elif line.startswith("data:"):
            data_lines.append(line[len("data:") :].strip())

    if current_event or data_lines:
        raw_data = "\n".join(data_lines)
        payload = json.loads(raw_data) if raw_data else {}
        events.append({"event": current_event or payload.get("type"), "payload": payload})

    return events


def chat_sse_via_client(
    client: Any,
    token: str,
    message: str,
    *,
    conversation_id: Optional[str] = None,
) -> Tuple[int, List[Dict[str, Any]], Dict[str, Any]]:
    """Send a chat request via FastAPI TestClient or httpx.Client and return (status, events, completed_data)."""
    body: Dict[str, Any] = {"message": message}
    if conversation_id is not None:
        body["conversation_id"] = conversation_id

    resp = client.post(
        "/api/genie/chat",
        headers={"Authorization": f"Bearer {token}"},
        json=body,
    )
    if resp.status_code != 200:
        return resp.status_code, [], {"detail": resp.text}

    events = parse_sse_events(resp.text)
    completed = next(
        (ev["payload"]["data"] for ev in reversed(events) if ev["event"] == "message_completed"),
        {},
    )
    return resp.status_code, events, completed
