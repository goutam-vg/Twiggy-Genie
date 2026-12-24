"""Official Python MCP SDK Streamable HTTP client adapter with schema discovery and validation."""

from contextlib import AsyncExitStack
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import time
from typing import Any, Dict, List, Optional

import httpx
import jsonschema
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

SENSITIVE_KEY_TOKENS = (
    "password",
    "secret",
    "token",
    "authorization",
    "api_key",
    "confirmation_id",
    "confirmation_hash",
    "delivery_address",
    "delivery_lat",
    "delivery_lng",
    "email",
)


def redact_sensitive_data(value: Any) -> Any:
    """Recursively redact credentials, private addresses, and raw confirmation secrets."""
    if isinstance(value, dict):
        sanitized: Dict[str, Any] = {}
        for k, v in value.items():
            key_lower = str(k).lower()
            if any(tok in key_lower for tok in SENSITIVE_KEY_TOKENS):
                sanitized[k] = "<redacted>" if v not in (None, "") else v
            else:
                sanitized[k] = redact_sensitive_data(v)
        return sanitized
    if isinstance(value, list):
        return [redact_sensitive_data(item) for item in value]
    return value


def _coerce_whole_floats_to_int(value: Any, schema: Dict[str, Any]) -> Any:
    """Coerce model-emitted whole floats (e.g., 300.0) when JSON schema expects integer."""
    if not isinstance(value, dict) or not isinstance(schema, dict):
        return value
    properties = schema.get("properties") or {}
    coerced = dict(value)
    for key, val in coerced.items():
        if val is None or isinstance(val, bool):
            continue
        prop_schema = properties.get(key)
        if not isinstance(prop_schema, dict):
            continue
        expects_int = prop_schema.get("type") == "integer" or any(
            isinstance(opt, dict) and opt.get("type") == "integer"
            for opt in (prop_schema.get("anyOf") or [])
        )
        if expects_int and isinstance(val, float) and val.is_integer():
            coerced[key] = int(val)
    return coerced


@dataclass
class MCPToolDescriptor:
    """Discovered MCP tool definition from `/mcp` `tools/list`."""

    name: str
    description: str
    input_schema: Dict[str, Any]
    output_schema: Optional[Dict[str, Any]] = None
    annotations: Optional[Dict[str, Any]] = None


@dataclass
class MCPToolInvocationResult:
    """Normalized result returned from an authenticated MCP `tools/call`."""

    ok: bool
    tool_name: str
    data: Optional[Dict[str, Any]]
    error: Optional[str]
    started_at: datetime
    completed_at: datetime
    duration_ms: int
    summary: str


class TwiggyMCPClient:
    """Per-request authenticated Streamable HTTP MCP client using the official MCP SDK."""

    def __init__(
        self,
        *,
        mcp_url: str,
        bearer_token: str,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        if not bearer_token or not bearer_token.strip():
            raise ValueError("Authenticated user bearer token is required for MCP client.")
        self._mcp_url = mcp_url
        self._bearer_token = bearer_token.strip()
        self._transport = transport
        self._timeout_seconds = timeout_seconds
        self._exit_stack: Optional[AsyncExitStack] = None
        self._session: Optional[ClientSession] = None
        self._tools: Dict[str, MCPToolDescriptor] = {}
        self.session_id: Optional[str] = None

    async def __aenter__(self) -> "TwiggyMCPClient":
        stack = AsyncExitStack()
        headers = {"Authorization": f"Bearer {self._bearer_token}"}
        client_kwargs: Dict[str, Any] = {
            "headers": headers,
            "timeout": httpx.Timeout(self._timeout_seconds, connect=10.0),
            "trust_env": False,
        }
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        try:
            http_client = await stack.enter_async_context(httpx.AsyncClient(**client_kwargs))
            read_stream, write_stream, get_session_id = await stack.enter_async_context(
                streamable_http_client(self._mcp_url, http_client=http_client)
            )
            session = await stack.enter_async_context(ClientSession(read_stream, write_stream))
            await session.initialize()
            self._exit_stack = stack
            self._session = session
            self.session_id = get_session_id()
            await self.discover_tools()
            return self
        except Exception:
            await stack.aclose()
            raise

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._exit_stack is not None:
            await self._exit_stack.aclose()
        self._exit_stack = None
        self._session = None

    async def discover_tools(self) -> List[MCPToolDescriptor]:
        """Dynamically discover available tools and schemas from `/mcp`."""
        if self._session is None:
            raise RuntimeError("MCP client session is not initialized.")
        listed = await self._session.list_tools()
        discovered: Dict[str, MCPToolDescriptor] = {}
        for tool in listed.tools:
            annotations = (
                tool.annotations.model_dump(exclude_none=True)
                if tool.annotations is not None
                else None
            )
            discovered[tool.name] = MCPToolDescriptor(
                name=tool.name,
                description=tool.description or "",
                input_schema=dict(tool.inputSchema or {"type": "object", "properties": {}}),
                output_schema=dict(tool.outputSchema) if tool.outputSchema else None,
                annotations=annotations,
            )
        self._tools = discovered
        return list(discovered.values())

    @property
    def tools(self) -> List[MCPToolDescriptor]:
        """Return currently discovered MCP tools."""
        return list(self._tools.values())

    def get_tool(self, tool_name: str) -> Optional[MCPToolDescriptor]:
        """Lookup a discovered MCP tool descriptor by name."""
        return self._tools.get(tool_name)

    def validate_arguments(self, tool_name: str, arguments: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """Validate LLM-supplied arguments strictly against the discovered MCP input schema."""
        descriptor = self._tools.get(tool_name)
        if descriptor is None:
            raise ValueError(f"Unknown MCP tool requested: {tool_name}")

        raw_args = arguments if arguments is not None else {}
        if not isinstance(raw_args, dict):
            raise ValueError(f"Arguments for `{tool_name}` must be a JSON object.")

        normalized = _coerce_whole_floats_to_int(raw_args, descriptor.input_schema)
        cleaned = {k: v for k, v in normalized.items() if v is not None}
        try:
            jsonschema.validate(instance=cleaned, schema=descriptor.input_schema)
        except jsonschema.ValidationError as exc:
            raise ValueError(f"Invalid arguments for `{tool_name}`: {exc.message}") from exc
        return cleaned

    @staticmethod
    def _extract_error_text(result: Any) -> str:
        texts: List[str] = []
        for item in getattr(result, "content", None) or []:
            text = getattr(item, "text", None)
            if text:
                texts.append(str(text))
        return " | ".join(texts).strip() or "MCP tool execution failed."

    @staticmethod
    def _extract_structured_data(result: Any) -> Dict[str, Any]:
        structured = getattr(result, "structuredContent", None)
        if isinstance(structured, dict):
            return structured
        for item in getattr(result, "content", None) or []:
            text = getattr(item, "text", None)
            if text:
                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    return {"text": text}
        return {}

    @staticmethod
    def _summarize_result(tool_name: str, ok: bool, data: Optional[Dict[str, Any]], err: Optional[str]) -> str:
        if not ok:
            return f"{tool_name} failed: {err or 'error'}"
        if not data:
            return f"{tool_name} succeeded."
        if tool_name == "search_restaurants":
            return f"Found {data.get('total', len(data.get('restaurants', [])))} matching restaurants."
        if tool_name == "get_menu":
            rest = data.get("restaurant") or {}
            return (
                f"Loaded menu for {rest.get('name', rest.get('id', 'restaurant'))}: "
                f"{data.get('eligible_dishes', 0)}/{data.get('total_dishes', 0)} eligible dishes."
            )
        if tool_name in {"add_to_cart", "view_cart"}:
            return (
                f"Cart v{data.get('version', 1)}: {data.get('item_count', 0)} item(s), "
                f"subtotal ₹{data.get('subtotal', 0)}."
            )
        if tool_name == "preview_order":
            return (
                f"Preview ready for {data.get('restaurant_name', '')}: "
                f"subtotal ₹{data.get('subtotal', 0)}, high_value={data.get('requires_high_value_approval', False)}."
            )
        if tool_name in {"place_order", "track_order", "cancel_order"}:
            return f"Order {data.get('id', '')} status={data.get('status', '')}."
        return f"{tool_name} succeeded."

    async def call_tool(
        self,
        tool_name: str,
        arguments: Optional[Dict[str, Any]] = None,
    ) -> MCPToolInvocationResult:
        """Validate args and execute a real MCP `tools/call` over `/mcp`."""
        if self._session is None:
            raise RuntimeError("MCP client session is not initialized.")

        started_at = datetime.now(timezone.utc)
        t0 = time.monotonic()

        try:
            validated_args = self.validate_arguments(tool_name, arguments)
            result = await self._session.call_tool(tool_name, validated_args)
            duration_ms = int((time.monotonic() - t0) * 1000)
            completed_at = datetime.now(timezone.utc)

            if getattr(result, "isError", False):
                err_text = self._extract_error_text(result)
                return MCPToolInvocationResult(
                    ok=False,
                    tool_name=tool_name,
                    data=None,
                    error=err_text,
                    started_at=started_at,
                    completed_at=completed_at,
                    duration_ms=duration_ms,
                    summary=self._summarize_result(tool_name, False, None, err_text),
                )

            data = self._extract_structured_data(result)
            return MCPToolInvocationResult(
                ok=True,
                tool_name=tool_name,
                data=data,
                error=None,
                started_at=started_at,
                completed_at=completed_at,
                duration_ms=duration_ms,
                summary=self._summarize_result(tool_name, True, data, None),
            )
        except Exception as exc:
            duration_ms = int((time.monotonic() - t0) * 1000)
            completed_at = datetime.now(timezone.utc)
            safe_error = str(exc)
            return MCPToolInvocationResult(
                ok=False,
                tool_name=tool_name,
                data=None,
                error=safe_error,
                started_at=started_at,
                completed_at=completed_at,
                duration_ms=duration_ms,
                summary=self._summarize_result(tool_name, False, None, safe_error),
            )
