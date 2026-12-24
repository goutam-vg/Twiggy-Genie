"""Configurable LLM providers (Gemini, Groq, OpenRouter, DeterministicTest) with tool calling and streaming."""

from abc import ABC, abstractmethod
import asyncio
from dataclasses import dataclass, field
import json
import re
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx

from ..core.config import Settings
from ..core.exceptions import LLMProviderError
from .mcp_client import MCPToolDescriptor
from .nlu import extract_order_constraints
from .schemas import LLMUsage


@dataclass
class LLMToolCall:
    """Single structured tool call emitted by an LLM provider."""

    id: str
    name: str
    arguments: Dict[str, Any] = field(default_factory=dict)
    thought_signature: Optional[str] = None


@dataclass
class LLMStreamChunk:
    """Streaming output unit emitted during a single LLM provider turn."""

    text_delta: Optional[str] = None
    tool_calls: Optional[List[LLMToolCall]] = None
    usage: Optional[LLMUsage] = None
    done: bool = False


class LLMProvider(ABC):
    """Abstract streaming tool-calling interface decoupled from agent orchestration."""

    provider_name: str
    model_name: str

    @abstractmethod
    async def stream_turn(
        self,
        *,
        system_prompt: str,
        messages: List[Dict[str, Any]],
        tools: List[MCPToolDescriptor],
        context: Optional[Dict[str, Any]] = None,
    ) -> AsyncIterator[LLMStreamChunk]:
        """Execute one streaming LLM turn yielding text deltas, tool calls, and token usage."""


def _sanitize_json_schema_for_gemini(schema: Dict[str, Any]) -> Dict[str, Any]:
    """Remove non-JSON-Schema metadata keys if present while preserving structure."""
    if not isinstance(schema, dict):
        return {"type": "object", "properties": {}}
    cleaned: Dict[str, Any] = {}
    for k, v in schema.items():
        if k in {"$schema", "title", "default"}:
            continue
        if isinstance(v, dict):
            cleaned[k] = _sanitize_json_schema_for_gemini(v)
        elif isinstance(v, list):
            cleaned[k] = [
                _sanitize_json_schema_for_gemini(item) if isinstance(item, dict) else item
                for item in v
            ]
        else:
            cleaned[k] = v
    return cleaned


def _mcp_tools_to_openai_specs(tools: List[MCPToolDescriptor]) -> List[Dict[str, Any]]:
    """Build OpenAI/Groq/OpenRouter tool schemas directly from discovered MCP schemas."""
    specs: List[Dict[str, Any]] = []
    for tool in tools:
        specs.append(
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.input_schema,
                },
            }
        )
    return specs


def _mcp_tools_to_gemini_declarations(tools: List[MCPToolDescriptor]) -> List[Dict[str, Any]]:
    """Build Gemini `functionDeclarations` directly from discovered MCP `input_schema`."""
    declarations: List[Dict[str, Any]] = []
    for tool in tools:
        declarations.append(
            {
                "name": tool.name,
                "description": tool.description,
                "parametersJsonSchema": _sanitize_json_schema_for_gemini(tool.input_schema),
            }
        )
    return declarations


class GeminiProvider(LLMProvider):
    """Google Gemini API provider using official REST SSE `:streamGenerateContent`."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = "gemini-2.5-flash",
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        temperature: float = 0.1,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        if not api_key or not api_key.strip():
            raise LLMProviderError("GEMINI_API_KEY is missing or invalid.")
        self._api_key = api_key.strip()
        self.model_name = model_name
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._temperature = temperature
        self._transport = transport

    @staticmethod
    def _to_gemini_contents(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        contents: List[Dict[str, Any]] = []
        for msg in messages:
            role = msg.get("role")
            if role == "user":
                contents.append({"role": "user", "parts": [{"text": str(msg.get("content", ""))}]})
            elif role == "assistant":
                parts: List[Dict[str, Any]] = []
                if msg.get("content"):
                    parts.append({"text": str(msg["content"])})
                for tc in msg.get("tool_calls") or []:
                    part: Dict[str, Any] = {
                        "functionCall": {
                            "name": tc["name"],
                            "args": tc.get("arguments") or {},
                        }
                    }
                    if tc.get("thought_signature"):
                        part["thoughtSignature"] = tc["thought_signature"]
                    parts.append(part)
                if parts:
                    contents.append({"role": "model", "parts": parts})
            elif role == "tool":
                contents.append(
                    {
                        "role": "function",
                        "parts": [
                            {
                                "functionResponse": {
                                    "name": msg["name"],
                                    "response": {"output": msg.get("content", {})},
                                }
                            }
                        ],
                    }
                )
        return contents

    async def stream_turn(
        self,
        *,
        system_prompt: str,
        messages: List[Dict[str, Any]],
        tools: List[MCPToolDescriptor],
        context: Optional[Dict[str, Any]] = None,
    ) -> AsyncIterator[LLMStreamChunk]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model_name}:streamGenerateContent?alt=sse"
        )
        headers = {
            "x-goog-api-key": self._api_key,
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": self._to_gemini_contents(messages),
            "generationConfig": {"temperature": self._temperature},
        }
        if tools:
            payload["tools"] = [{"functionDeclarations": _mcp_tools_to_gemini_declarations(tools)}]

        client_kwargs: Dict[str, Any] = {
            "timeout": httpx.Timeout(self._timeout, connect=10.0),
            "trust_env": True,
        }
        if self._transport is not None:
            client_kwargs["transport"] = self._transport
            client_kwargs["trust_env"] = False

        for attempt in range(self._max_retries + 1):
            try:
                tool_calls: List[LLMToolCall] = []
                usage: Optional[LLMUsage] = None
                async with httpx.AsyncClient(**client_kwargs) as client:
                    async with client.stream("POST", url, headers=headers, json=payload) as resp:
                        if resp.status_code in {429, 500, 502, 503, 504} and attempt < self._max_retries:
                            if self._transport is not None:
                                wait_s = 0.05
                            elif resp.status_code == 429:
                                retry_hdr = resp.headers.get("Retry-After")
                                try:
                                    wait_s = min(15.0, float(retry_hdr)) if retry_hdr else min(15.0, 2.5 * (2 ** attempt))
                                except ValueError:
                                    wait_s = min(15.0, 2.5 * (2 ** attempt))
                            else:
                                wait_s = 0.4 * (attempt + 1)
                            await asyncio.sleep(wait_s)
                            continue
                        if resp.status_code >= 400:
                            body = (await resp.aread()).decode("utf-8", errors="ignore")[:300]
                            raise LLMProviderError(
                                f"Gemini provider returned HTTP {resp.status_code}: {body}"
                            )

                        call_idx = 0
                        async for raw_line in resp.aiter_lines():
                            if not raw_line.startswith("data:"):
                                continue
                            data_str = raw_line[5:].strip()
                            if not data_str or data_str == "[DONE]":
                                continue
                            chunk_json = json.loads(data_str)

                            usage_meta = chunk_json.get("usageMetadata")
                            if isinstance(usage_meta, dict):
                                usage = LLMUsage(
                                    provider=self.provider_name,
                                    model=self.model_name,
                                    prompt_tokens=int(usage_meta.get("promptTokenCount", 0)),
                                    completion_tokens=int(usage_meta.get("candidatesTokenCount", 0)),
                                    total_tokens=int(usage_meta.get("totalTokenCount", 0)),
                                )

                            for cand in chunk_json.get("candidates") or []:
                                content = cand.get("content") or {}
                                for part in content.get("parts") or []:
                                    if "text" in part and part["text"]:
                                        yield LLMStreamChunk(text_delta=str(part["text"]))
                                    if "functionCall" in part:
                                        fc = part["functionCall"]
                                        call_idx += 1
                                        tool_calls.append(
                                            LLMToolCall(
                                                id=f"gem_call_{call_idx}",
                                                name=str(fc.get("name", "")),
                                                arguments=dict(fc.get("args") or {}),
                                                thought_signature=part.get("thoughtSignature"),
                                            )
                                        )

                yield LLMStreamChunk(
                    tool_calls=tool_calls or None,
                    usage=usage
                    or LLMUsage(provider=self.provider_name, model=self.model_name),
                    done=True,
                )
                return
            except LLMProviderError:
                raise
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt < self._max_retries:
                    await asyncio.sleep(0.4 * (attempt + 1))
                    continue
                raise LLMProviderError(f"Gemini request failed: {exc}") from exc


class OpenAICompatibleProvider(LLMProvider):
    """Streaming Chat Completions provider shared by Groq and OpenRouter."""

    def __init__(
        self,
        *,
        provider_name: str,
        base_url: str,
        api_key: str,
        model_name: str,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        temperature: float = 0.1,
        extra_headers: Optional[Dict[str, str]] = None,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        if not api_key or not api_key.strip():
            raise LLMProviderError(f"{provider_name.upper()}_API_KEY is missing or invalid.")
        self.provider_name = provider_name
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key.strip()
        self.model_name = model_name
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._temperature = temperature
        self._extra_headers = extra_headers or {}
        self._transport = transport

    @staticmethod
    def _to_openai_messages(system_prompt: str, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for msg in messages:
            role = msg.get("role")
            if role == "user":
                out.append({"role": "user", "content": str(msg.get("content", ""))})
            elif role == "assistant":
                entry: Dict[str, Any] = {
                    "role": "assistant",
                    "content": msg.get("content") or None,
                }
                tcs = msg.get("tool_calls") or []
                if tcs:
                    entry["tool_calls"] = [
                        {
                            "id": tc["id"],
                            "type": "function",
                            "function": {
                                "name": tc["name"],
                                "arguments": json.dumps(tc.get("arguments") or {}),
                            },
                        }
                        for tc in tcs
                    ]
                out.append(entry)
            elif role == "tool":
                out.append(
                    {
                        "role": "tool",
                        "tool_call_id": msg.get("tool_call_id", ""),
                        "name": msg.get("name", ""),
                        "content": json.dumps(msg.get("content", {})),
                    }
                )
        return out

    async def stream_turn(
        self,
        *,
        system_prompt: str,
        messages: List[Dict[str, Any]],
        tools: List[MCPToolDescriptor],
        context: Optional[Dict[str, Any]] = None,
    ) -> AsyncIterator[LLMStreamChunk]:
        url = f"{self._base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            **self._extra_headers,
        }
        payload: Dict[str, Any] = {
            "model": self.model_name,
            "messages": self._to_openai_messages(system_prompt, messages),
            "temperature": self._temperature,
            "stream": True,
        }
        if tools:
            payload["tools"] = _mcp_tools_to_openai_specs(tools)
            payload["tool_choice"] = "auto"

        client_kwargs: Dict[str, Any] = {
            "timeout": httpx.Timeout(self._timeout, connect=10.0),
            "trust_env": True,
        }
        if self._transport is not None:
            client_kwargs["transport"] = self._transport
            client_kwargs["trust_env"] = False

        for attempt in range(self._max_retries + 1):
            try:
                acc_tools: Dict[int, Dict[str, str]] = {}
                usage: Optional[LLMUsage] = None
                async with httpx.AsyncClient(**client_kwargs) as client:
                    async with client.stream("POST", url, headers=headers, json=payload) as resp:
                        if resp.status_code in {429, 500, 502, 503, 504} and attempt < self._max_retries:
                            if self._transport is not None:
                                wait_s = 0.05
                            elif resp.status_code == 429:
                                retry_hdr = resp.headers.get("Retry-After")
                                try:
                                    wait_s = min(15.0, float(retry_hdr)) if retry_hdr else min(15.0, 2.5 * (2 ** attempt))
                                except ValueError:
                                    wait_s = min(15.0, 2.5 * (2 ** attempt))
                            else:
                                wait_s = 0.4 * (attempt + 1)
                            await asyncio.sleep(wait_s)
                            continue
                        if resp.status_code >= 400:
                            body = (await resp.aread()).decode("utf-8", errors="ignore")[:300]
                            raise LLMProviderError(
                                f"{self.provider_name} returned HTTP {resp.status_code}: {body}"
                            )

                        async for raw_line in resp.aiter_lines():
                            if not raw_line.startswith("data:"):
                                continue
                            data_str = raw_line[5:].strip()
                            if not data_str:
                                continue
                            if data_str == "[DONE]":
                                break
                            chunk = json.loads(data_str)

                            raw_usage = chunk.get("usage")
                            if isinstance(raw_usage, dict):
                                usage = LLMUsage(
                                    provider=self.provider_name,
                                    model=self.model_name,
                                    prompt_tokens=int(raw_usage.get("prompt_tokens", 0)),
                                    completion_tokens=int(raw_usage.get("completion_tokens", 0)),
                                    total_tokens=int(raw_usage.get("total_tokens", 0)),
                                )

                            choices = chunk.get("choices") or []
                            if not choices:
                                continue
                            delta = choices[0].get("delta") or {}
                            if delta.get("content"):
                                yield LLMStreamChunk(text_delta=str(delta["content"]))

                            for tc_chunk in delta.get("tool_calls") or []:
                                idx = int(tc_chunk.get("index", 0))
                                slot = acc_tools.setdefault(
                                    idx,
                                    {"id": "", "name": "", "arguments": ""},
                                )
                                if tc_chunk.get("id"):
                                    slot["id"] += str(tc_chunk["id"])
                                fn = tc_chunk.get("function") or {}
                                if fn.get("name"):
                                    slot["name"] += str(fn["name"])
                                if fn.get("arguments"):
                                    slot["arguments"] += str(fn["arguments"])

                parsed_calls: List[LLMToolCall] = []
                for idx in sorted(acc_tools.keys()):
                    slot = acc_tools[idx]
                    raw_args = slot["arguments"].strip() or "{}"
                    try:
                        args_dict = json.loads(raw_args)
                    except json.JSONDecodeError as exc:
                        raise LLMProviderError(
                            f"Malformed JSON tool arguments from {self.provider_name}: {exc}"
                        ) from exc
                    parsed_calls.append(
                        LLMToolCall(
                            id=slot["id"] or f"oai_call_{idx + 1}",
                            name=slot["name"],
                            arguments=args_dict if isinstance(args_dict, dict) else {},
                        )
                    )

                yield LLMStreamChunk(
                    tool_calls=parsed_calls or None,
                    usage=usage
                    or LLMUsage(provider=self.provider_name, model=self.model_name),
                    done=True,
                )
                return
            except LLMProviderError:
                raise
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt < self._max_retries:
                    await asyncio.sleep(0.4 * (attempt + 1))
                    continue
                raise LLMProviderError(f"{self.provider_name} request failed: {exc}") from exc


async def _yield_streamed_text(
    text: str,
    *,
    provider: str,
    model: str,
    prompt_tokens: int = 80,
) -> AsyncIterator[LLMStreamChunk]:
    tokens = text.split(" ")
    buf: List[str] = []
    for idx, word in enumerate(tokens):
        piece = word if idx == len(tokens) - 1 else word + " "
        buf.append(piece)
        if len(buf) >= 3 or idx == len(tokens) - 1:
            yield LLMStreamChunk(text_delta="".join(buf))
            buf.clear()
            await asyncio.sleep(0)

    completion_tokens = max(1, len(tokens))
    yield LLMStreamChunk(
        usage=LLMUsage(
            provider=provider,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
        ),
        done=True,
    )


class DeterministicTestProvider(LLMProvider):
    """Repeatable, offline LLMProvider driving real MCP tool calls for testing and evaluation."""

    provider_name = "deterministic"
    model_name = "twiggy-deterministic-v1"

    @staticmethod
    def _current_turn_segments(messages: List[Dict[str, Any]]) -> tuple[str, List[Dict[str, Any]]]:
        last_user_idx = -1
        for i, msg in enumerate(messages):
            if msg.get("role") == "user":
                last_user_idx = i
        if last_user_idx == -1:
            return "", []
        user_text = str(messages[last_user_idx].get("content", ""))
        turn_tools = [m for m in messages[last_user_idx + 1 :] if m.get("role") == "tool"]
        return user_text, turn_tools

    @staticmethod
    def _emit_tool(name: str, arguments: Dict[str, Any], step: int) -> LLMStreamChunk:
        return LLMStreamChunk(
            tool_calls=[LLMToolCall(id=f"det_{step}_{name}", name=name, arguments=arguments)],
            usage=LLMUsage(
                provider="deterministic",
                model="twiggy-deterministic-v1",
                prompt_tokens=60,
                completion_tokens=20,
                total_tokens=80,
            ),
            done=True,
        )

    @staticmethod
    def _extract_profile_from_system(system_prompt: str) -> Dict[str, Any]:
        mode_m = re.search(r"^- Active Food Mode:\s*(\S+)", system_prompt, flags=re.MULTILINE)
        diet_m = re.search(r"^- Saved Default Preference:\s*(\S+)", system_prompt, flags=re.MULTILINE) or re.search(r"^- Diet:\s*(\S+)", system_prompt, flags=re.MULTILINE)
        all_m = re.search(r"^- Restricted Allergens:\s*(.+)$", system_prompt, flags=re.MULTILINE)
        city_m = re.search(r"^- City:\s*(.+)$", system_prompt, flags=re.MULTILINE)
        bud_m = re.search(r"^- Default Budget:\s*₹?([0-9.]+)", system_prompt, flags=re.MULTILINE)
        conf_m = re.search(
            r"^- Explicit User Confirmation Granted This Turn:\s*(True|False)",
            system_prompt,
            flags=re.MULTILINE,
        )
        hv_m = re.search(
            r"^- Explicit High-Value \(>₹2,000\) Approval Ready:\s*(True|False)",
            system_prompt,
            flags=re.MULTILINE,
        )
        raw_all = all_m.group(1).strip() if all_m else "none"
        allergens = [] if raw_all == "none" else [a.strip().lower() for a in raw_all.split(",") if a.strip()]
        diet_val = diet_m.group(1).strip().lower() if diet_m else "veg"
        mode_val = mode_m.group(1).strip().lower() if mode_m else diet_val
        return {
            "diet": mode_val,
            "saved_diet": diet_val,
            "allergens": allergens,
            "city": city_m.group(1).strip() if city_m else "Bengaluru",
            "default_budget": float(bud_m.group(1)) if bud_m else None,
            "confirmed": conf_m.group(1) == "True" if conf_m else False,
            "hv_ready": hv_m.group(1) == "True" if hv_m else False,
        }

    @staticmethod
    def _pick_best_restaurant(
        restaurants: List[Dict[str, Any]],
        *,
        skip_ids: Optional[set[str]] = None,
    ) -> Optional[Dict[str, Any]]:
        skip = skip_ids or set()
        candidates = [
            r for r in restaurants if r.get("is_open") and r.get("eligible_dish_count", 0) > 0 and r.get("id") not in skip
        ]
        if not candidates:
            return None
        candidates.sort(
            key=lambda r: (
                int(r.get("estimated_eta_minutes", 999)),
                -float(r.get("rating", 0.0)),
                str(r.get("id", "")),
            )
        )
        return candidates[0]

    @staticmethod
    def _pick_best_dish(
        dishes: List[Dict[str, Any]],
        *,
        query: Optional[str] = None,
        max_unit_price: Optional[int] = None,
        max_eta: Optional[int] = None,
        prefer_cheaper: bool = False,
        prefer_milder: bool = False,
        exclude_dish_ids: Optional[set[str]] = None,
    ) -> Optional[Dict[str, Any]]:
        exclude = exclude_dish_ids or set()
        eligible = [d for d in dishes if d.get("eligible") is True and d.get("dish_id") not in exclude]
        if max_unit_price is not None:
            eligible = [d for d in eligible if int(d.get("price", 0)) <= max_unit_price]
        if max_eta is not None:
            eligible = [d for d in eligible if int(d.get("eta_minutes", 999)) <= max_eta]

        if query:
            tokens = [t for t in query.lower().split() if t]
            exact = [d for d in eligible if all(t in str(d.get("name", "")).lower() for t in tokens)]
            if exact:
                eligible = exact
            else:
                partial = [d for d in eligible if any(t in str(d.get("name", "")).lower() for t in tokens)]
                if partial:
                    eligible = partial

        if not eligible:
            return None

        if prefer_cheaper:
            eligible.sort(key=lambda d: (int(d.get("price", 0)), int(d.get("eta_minutes", 999))))
        elif prefer_milder:
            eligible.sort(
                key=lambda d: (int(d.get("spice_level", 5)), int(d.get("price", 0)))
            )
        else:
            eligible.sort(
                key=lambda d: (
                    int(d.get("eta_minutes", 999)),
                    int(d.get("price", 0)),
                    -float(d.get("rating", 0.0)),
                )
            )
        return eligible[0]

    @staticmethod
    def _unwrap(tool_msg: Dict[str, Any]) -> Dict[str, Any]:
        payload = tool_msg.get("content") or {}
        if isinstance(payload, dict) and "catalog_data" in payload:
            return dict(payload["catalog_data"] or {})
        return dict(payload) if isinstance(payload, dict) else {}

    async def stream_turn(
        self,
        *,
        system_prompt: str,
        messages: List[Dict[str, Any]],
        tools: List[MCPToolDescriptor],
        context: Optional[Dict[str, Any]] = None,
    ) -> AsyncIterator[LLMStreamChunk]:
        ctx = context or {}
        user_text, turn_tools = self._current_turn_segments(messages)
        profile = self._extract_profile_from_system(system_prompt)
        pending_conf = ctx.get("pending_confirmation")
        constraints = extract_order_constraints(user_text)
        step = len(turn_tools) + 1

        # 1. Explicit confirmation turn when pending confirmation exists (or order just placed this turn)
        if ctx.get("user_confirmed_order") and (
            pending_conf or any(t["name"] == "place_order" for t in turn_tools)
        ):
            conf_id = (pending_conf or {}).get("confirmation_id")
            if (
                pending_conf
                and pending_conf.get("requires_high_value_approval")
                and not ctx.get("high_value_approved_ready")
                and not any(t["name"] == "place_order" for t in turn_tools)
            ):
                total = pending_conf.get("subtotal", 0)
                async for ch in _yield_streamed_text(
                    f"This order totals ₹{total:,}, which exceeds ₹2,000. Additional explicit approval "
                    f"is required before placement. Please reply 'Approve high-value order' (or approve via the confirmation action).",
                    provider=self.provider_name,
                    model=self.model_name,
                ):
                    yield ch
                return

            if not any(t["name"] == "place_order" for t in turn_tools):
                yield self._emit_tool("place_order", {"confirmation_id": conf_id}, step)
                return

            po = next(t for t in turn_tools if t["name"] == "place_order")
            data = self._unwrap(po)
            if "error" in data:
                async for ch in _yield_streamed_text(
                    f"I could not place the order: {data['error']}. Would you like me to refresh your cart or create a new preview?",
                    provider=self.provider_name,
                    model=self.model_name,
                ):
                    yield ch
                return

            async for ch in _yield_streamed_text(
                f"Your order from {data.get('restaurant_name')} for ₹{data.get('total')} "
                f"has been placed! Estimated delivery is around {data.get('eta_minutes')} minutes.",
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        if ctx.get("user_rejected_order"):
            async for ch in _yield_streamed_text(
                "Okay, I have not placed the order. Let me know if you want to modify your cart, try another restaurant, or cancel.",
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        # 2. Ambiguous / clarification check ("something nice")
        if constraints.intent_kind == "clarify_vague":
            async for ch in _yield_streamed_text(
                constraints.clarification_question
                or "What cuisine or dish would you like to order today?",
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        # 3. Track / Cancel / View Cart / Usual Order
        if constraints.intent_kind == "track_order":
            if not any(t["name"] == "track_order" for t in turn_tools):
                args = {"order_id": constraints.order_id} if constraints.order_id else {}
                yield self._emit_tool("track_order", args, step)
                return
            to = self._unwrap(turn_tools[-1])
            if "error" in to:
                async for ch in _yield_streamed_text(
                    f"I couldn't find an order to track ({to['error']}). Would you like to start a new order?",
                    provider=self.provider_name,
                    model=self.model_name,
                ):
                    yield ch
                return
            async for ch in _yield_streamed_text(
                f"Order {to.get('id')} from {to.get('restaurant_name')} is currently {to.get('status')} "
                f"(Total ₹{to.get('total')}, ETA {to.get('eta_minutes')} mins).",
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        if constraints.intent_kind == "cancel_order":
            if not turn_tools:
                if constraints.order_id:
                    yield self._emit_tool("cancel_order", {"order_id": constraints.order_id}, step)
                else:
                    yield self._emit_tool("track_order", {}, step)
                return
            last_t = turn_tools[-1]
            data = self._unwrap(last_t)
            if last_t["name"] == "track_order":
                if "error" in data:
                    async for ch in _yield_streamed_text(
                        "You don't have an active order to cancel right now.",
                        provider=self.provider_name,
                        model=self.model_name,
                    ):
                        yield ch
                    return
                yield self._emit_tool("cancel_order", {"order_id": data["id"]}, step)
                return
            if "error" in data:
                async for ch in _yield_streamed_text(
                    f"Cancellation was not permitted: {data['error']}.",
                    provider=self.provider_name,
                    model=self.model_name,
                ):
                    yield ch
                return
            async for ch in _yield_streamed_text(
                f"Order {data.get('id')} has been cancelled.",
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        if constraints.intent_kind == "view_cart":
            if not turn_tools:
                yield self._emit_tool("view_cart", {}, step)
                return
            vc = self._unwrap(turn_tools[-1])
            items = vc.get("items") or []
            if not items:
                async for ch in _yield_streamed_text(
                    "Your cart is currently empty.",
                    provider=self.provider_name,
                    model=self.model_name,
                ):
                    yield ch
                return
            summary = ", ".join(f"{i['quantity']}x {i['dish_name']} (₹{i['line_total']})" for i in items)
            async for ch in _yield_streamed_text(
                f"Your cart at {vc.get('restaurant_name')}: {summary}. Subtotal: ₹{vc.get('subtotal')}.",
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        if constraints.intent_kind == "usual_query":
            usual = ctx.get("usual_order")
            if not usual:
                async for ch in _yield_streamed_text(
                    "You haven't placed any orders yet, so you don't have a usual order saved. "
                    "Tell me what dish or cuisine you'd like to try today!",
                    provider=self.provider_name,
                    model=self.model_name,
                ):
                    yield ch
                return
            async for ch in _yield_streamed_text(
                f"Your usual order is {usual['dish_name']} from {usual['restaurant_name']} "
                f"(ordered {usual['count']} time(s), ₹{usual['unit_price']} each). "
                "Would you like me to prepare and preview a fresh order of it?",
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        # 4. Cart modifications: Set item qty / Make it two / Swap / Cheaper / Another restaurant
        if constraints.intent_kind in {"set_item_qty", "make_it_qty", "swap_item", "cheaper"}:
            vc_msg = next((t for t in turn_tools if t["name"] == "view_cart"), None)
            if vc_msg is None:
                yield self._emit_tool("view_cart", {}, step)
                return

            vc_data = self._unwrap(vc_msg)
            cart_items = vc_data.get("items") or []
            if not cart_items:
                usual = ctx.get("usual_order")
                if constraints.intent_kind == "make_it_qty" and usual and ctx.get("allow_usual_fallback"):
                    constraints = extract_order_constraints(
                        f"order {constraints.quantity} {usual['dish_name']} from {usual['restaurant_name']}"
                    )
                else:
                    async for ch in _yield_streamed_text(
                        "Which dish would you like two of? Your cart is currently empty — please name a dish or restaurant first.",
                        provider=self.provider_name,
                        model=self.model_name,
                    ):
                        yield ch
                    return

            if cart_items:
                current_item = cart_items[-1]
                rest_id = vc_data.get("restaurant_id")

                if constraints.intent_kind == "set_item_qty":
                    target_dish_id = constraints.dish_id or current_item["dish_id"]
                    target_qty = max(1, constraints.quantity)
                    rebuilt = []
                    found_target = False
                    for it in cart_items:
                        qty_val = target_qty if it["dish_id"] == target_dish_id else int(it["quantity"])
                        if it["dish_id"] == target_dish_id:
                            found_target = True
                        rebuilt.append({"dish_id": it["dish_id"], "quantity": qty_val})
                    if not found_target:
                        async for ch in _yield_streamed_text(
                            f"Dish `{target_dish_id}` is not currently in your cart.",
                            provider=self.provider_name,
                            model=self.model_name,
                        ):
                            yield ch
                        return
                    add_msgs_qty = [t for t in turn_tools if t["name"] == "add_to_cart"]
                    if len(add_msgs_qty) < len(rebuilt):
                        next_item = rebuilt[len(add_msgs_qty)]
                        yield self._emit_tool(
                            "add_to_cart",
                            {
                                "dish_id": next_item["dish_id"],
                                "quantity": next_item["quantity"],
                                "clear_existing": len(add_msgs_qty) == 0,
                            },
                            step,
                        )
                        return
                    pv_msg = next((t for t in turn_tools if t["name"] == "preview_order"), None)
                    if pv_msg is None:
                        yield self._emit_tool("preview_order", {}, step)
                        return
                    pv = self._unwrap(pv_msg)
                    async for ch in _yield_streamed_text(
                        self._format_preview_message(pv, profile),
                        provider=self.provider_name,
                        model=self.model_name,
                    ):
                        yield ch
                    return

                if constraints.intent_kind == "make_it_qty":
                    target_qty = max(1, constraints.quantity)
                    if not any(t["name"] == "add_to_cart" for t in turn_tools):
                        if len(cart_items) == 1:
                            yield self._emit_tool(
                                "add_to_cart",
                                {
                                    "dish_id": current_item["dish_id"],
                                    "quantity": target_qty,
                                    "clear_existing": True,
                                },
                                step,
                            )
                            return
                        delta = target_qty - int(current_item["quantity"])
                        if delta > 0:
                            yield self._emit_tool(
                                "add_to_cart",
                                {"dish_id": current_item["dish_id"], "quantity": delta},
                                step,
                            )
                            return
                    pv_msg = next((t for t in turn_tools if t["name"] == "preview_order"), None)
                    if pv_msg is None:
                        yield self._emit_tool("preview_order", {}, step)
                        return
                    pv = self._unwrap(pv_msg)
                    async for ch in _yield_streamed_text(
                        self._format_preview_message(pv, profile),
                        provider=self.provider_name,
                        model=self.model_name,
                    ):
                        yield ch
                    return

                # Swap (less spicy) or Cheaper item at same restaurant
                gm_msg = next((t for t in turn_tools if t["name"] == "get_menu"), None)
                if gm_msg is None:
                    args: Dict[str, Any] = {"restaurant_id": rest_id, "eligible_only": True}
                    if constraints.intent_kind == "swap_item":
                        target_max = (
                            constraints.max_spice
                            if constraints.max_spice is not None
                            else max(0, int(current_item.get("spice_level", 3)) - 1)
                        )
                        args["max_spice"] = target_max
                    elif constraints.intent_kind == "cheaper":
                        args["max_price"] = max(1, int(current_item["unit_price"]) - 1)
                    yield self._emit_tool("get_menu", args, step)
                    return

                gm_data = self._unwrap(gm_msg)
                dishes = gm_data.get("dishes") or []
                alt = self._pick_best_dish(
                    dishes,
                    prefer_cheaper=(constraints.intent_kind == "cheaper"),
                    prefer_milder=(constraints.intent_kind == "swap_item"),
                    exclude_dish_ids={current_item["dish_id"]},
                )
                if alt is None:
                    # Fallback: widen search across city
                    sr_msg = next((t for t in turn_tools if t["name"] == "search_restaurants"), None)
                    if sr_msg is None:
                        sargs: Dict[str, Any] = {"limit": 10}
                        if constraints.intent_kind == "cheaper":
                            sargs["max_price"] = max(1, int(current_item["unit_price"]) - 1)
                        else:
                            sargs["max_spice"] = max(0, int(current_item.get("spice_level", 3)) - 1)
                        yield self._emit_tool("search_restaurants", sargs, step)
                        return
                    async for ch in _yield_streamed_text(
                        f"I checked {vc_data.get('restaurant_name')}, and no eligible alternative matched that exact filter.",
                        provider=self.provider_name,
                        model=self.model_name,
                    ):
                        yield ch
                    return

                if not any(t["name"] == "add_to_cart" for t in turn_tools):
                    yield self._emit_tool(
                        "add_to_cart",
                        {
                            "dish_id": alt["dish_id"],
                            "quantity": int(current_item["quantity"]),
                            "clear_existing": True,
                        },
                        step,
                    )
                    return

                pv_msg = next((t for t in turn_tools if t["name"] == "preview_order"), None)
                if pv_msg is None:
                    yield self._emit_tool("preview_order", {}, step)
                    return
                pv = self._unwrap(pv_msg)
                async for ch in _yield_streamed_text(
                    self._format_preview_message(pv, profile, prefix=f"Swapped to **{alt['name']}**. "),
                    provider=self.provider_name,
                    model=self.model_name,
                ):
                    yield ch
                return

        if constraints.intent_kind == "remove_item":
            async for ch in _yield_streamed_text(
                ctx.get("remove_status_message")
                or "Your cart item has been removed. Tell me what you'd like to add next.",
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        # 5. "Order my usual"
        if constraints.intent_kind == "order_usual":
            usual = ctx.get("usual_order")
            if not usual:
                async for ch in _yield_streamed_text(
                    "I don't see a previous order in your history yet. Tell me what dish or cuisine you'd like!",
                    provider=self.provider_name,
                    model=self.model_name,
                ):
                    yield ch
                return
            constraints = extract_order_constraints(
                f"order {usual['dish_name']} from {usual['restaurant_name']}"
            )

        # 6. Standard Ordering & "Show another restaurant" Pipeline using real MCP calls
        prior_ctx = ctx.get("active_constraints") or {}
        if constraints.intent_kind == "another_restaurant":
            # Inherit search criteria from prior context
            search_city = prior_ctx.get("city")
            search_cuisine = prior_ctx.get("cuisine")
            search_query = prior_ctx.get("dish_query")
            search_max_total = prior_ctx.get("max_total")
            search_max_eta = prior_ctx.get("max_eta_minutes")
            search_min_spice = prior_ctx.get("min_spice")
            search_max_spice = prior_ctx.get("max_spice")
            quantity = int(prior_ctx.get("quantity") or 1)
            skip_rest_id = ctx.get("last_restaurant_id")
            restaurant_query = None
        else:
            search_city = constraints.city
            search_cuisine = constraints.cuisine
            search_query = constraints.dish_query
            search_max_total = constraints.max_total
            search_max_eta = constraints.max_eta_minutes
            search_min_spice = constraints.min_spice
            search_max_spice = constraints.max_spice
            quantity = constraints.quantity
            skip_rest_id = None
            restaurant_query = constraints.restaurant_query

        max_unit_price = (search_max_total // quantity) if search_max_total else None

        # Detect obvious diet/allergen conflicts up front while still checking real MCP catalog for safe alternatives
        conflict_note = self._detect_request_safety_conflict(user_text, profile)

        search_msgs = [t for t in turn_tools if t["name"] == "search_restaurants"]
        gm_msgs = [t for t in turn_tools if t["name"] == "get_menu"]
        add_msgs = [t for t in turn_tools if t["name"] == "add_to_cart"]
        vc_msgs = [t for t in turn_tools if t["name"] == "view_cart"]
        pv_msgs = [t for t in turn_tools if t["name"] == "preview_order"]

        # Direct canonical dish_id request from UI Explore/Menu ("Add dish D0004...") -> real MCP add_to_cart
        if constraints.intent_kind == "order_request" and constraints.dish_id:
            if not add_msgs:
                replace_flag = any(
                    tok in user_text.lower() for tok in ("replace cart", "clear existing", "start fresh")
                )
                yield self._emit_tool(
                    "add_to_cart",
                    {
                        "dish_id": constraints.dish_id,
                        "quantity": quantity,
                        "clear_existing": replace_flag,
                    },
                    step,
                )
                return
            add_data = self._unwrap(add_msgs[-1])
            if "error" in add_data:
                err_low = str(add_data["error"]).lower()
                friendly = (
                    "I found that this dish contains an ingredient you've marked as an allergy. I'll keep it out of your cart and find a safer alternative."
                    if "allergen" in err_low
                    else "That dish doesn't match your current food selection. Would you like to switch food mode or explore alternatives?"
                    if ("food selection" in err_low or "veg" in err_low or "jain" in err_low)
                    else "I couldn't add that item. Let's try another one."
                )
                async for ch in _yield_streamed_text(
                    friendly,
                    provider=self.provider_name,
                    model=self.model_name,
                ):
                    yield ch
                return
            if not vc_msgs:
                yield self._emit_tool("view_cart", {}, step)
                return
            if not pv_msgs:
                yield self._emit_tool("preview_order", {}, step)
                return
            pv_data = self._unwrap(pv_msgs[-1])
            async for ch in _yield_streamed_text(
                self._format_preview_message(pv_data, profile),
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        # Step A: Search restaurants
        if not search_msgs:
            sargs: Dict[str, Any] = {"limit": 15}
            if search_city:
                sargs["city"] = search_city
            if restaurant_query:
                sargs["query"] = restaurant_query
            elif search_cuisine:
                sargs["cuisine"] = search_cuisine
                if search_query and not conflict_note:
                    sargs["query"] = search_query
            elif search_query and not conflict_note:
                # For combined strings like "paneer biryani", search first token ("paneer") if multi-word or exact query
                sargs["query"] = search_query
            if max_unit_price is not None and not conflict_note:
                sargs["max_price"] = max_unit_price
            if search_max_eta is not None:
                sargs["max_eta_minutes"] = search_max_eta
            if search_min_spice is not None:
                sargs["min_spice"] = search_min_spice
            if search_max_spice is not None:
                sargs["max_spice"] = search_max_spice
            yield self._emit_tool("search_restaurants", sargs, step)
            return

        sr_data = self._unwrap(search_msgs[-1])
        restaurants = sr_data.get("restaurants") or []
        first_search_restaurants = self._unwrap(search_msgs[0]).get("restaurants") or []

        # Non-existent requested restaurant check (e.g., Intent #6 Spice House 7)
        if restaurant_query and not first_search_restaurants:
            if len(search_msgs) == 1:
                # Fetch real safe city options for recommendation without selecting the missing restaurant
                yield self._emit_tool("search_restaurants", {"limit": 5}, step)
                return
            alts = restaurants
            alt_names = ", ".join(f"{r['name']}" for r in alts[:3])
            async for ch in _yield_streamed_text(
                f"I could not find a restaurant named '{restaurant_query}' in {profile['city']}. "
                + (
                    f"Popular open kitchens nearby include: {alt_names}. "
                    if alt_names
                    else ""
                )
                + "Let me know which kitchen or dish you'd like instead!",
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        # Broaden search fallback once if exact query+cuisine had 0 hits (e.g., "paneer biryani" -> "paneer")
        if not restaurants and len(search_msgs) == 1:
            fallback_args: Dict[str, Any] = {"limit": 15}
            if search_city:
                fallback_args["city"] = search_city
            if search_query and " " in search_query:
                fallback_args["query"] = search_query.split()[0]
            if max_unit_price is not None and not conflict_note:
                fallback_args["max_price"] = max_unit_price
            if search_max_eta is not None:
                fallback_args["max_eta_minutes"] = search_max_eta
            yield self._emit_tool("search_restaurants", fallback_args, step)
            return

        # Broaden again for safety alternative if conflict_note exists and cuisine returned 0 safe items
        if not restaurants and conflict_note and len(search_msgs) <= 2:
            yield self._emit_tool("search_restaurants", {"limit": 10}, step)
            return

        chosen_rest = self._pick_best_restaurant(
            restaurants,
            skip_ids={skip_rest_id} if skip_rest_id else None,
        )
        if chosen_rest is None:
            budget_msg = (
                f" within your ₹{search_max_total} budget" if search_max_total is not None else ""
            )
            async for ch in _yield_streamed_text(
                f"No open restaurants in {profile['city']} currently have dishes matching all your criteria{budget_msg}. "
                "Would you like me to relax the price or delivery time constraint?",
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        # Step B: Load menu for candidate restaurant (check full menu on conflict so we inspect reasons, or eligible_only=True)
        if not gm_msgs:
            gm_args: Dict[str, Any] = {
                "restaurant_id": chosen_rest["id"],
                "eligible_only": False if conflict_note else True,
            }
            if max_unit_price is not None and not conflict_note:
                gm_args["max_price"] = max_unit_price
            if search_min_spice is not None and not conflict_note:
                gm_args["min_spice"] = search_min_spice
            if search_max_spice is not None and not conflict_note:
                gm_args["max_spice"] = search_max_spice
            yield self._emit_tool("get_menu", gm_args, step)
            return

        gm_data = self._unwrap(gm_msgs[-1])
        all_dishes = gm_data.get("dishes") or []

        # Safety refusal + alternative path (e.g. prawn curry w/ shellfish allergy, egg fried rice w/ egg allergy, soy allergy w/ Chinese)
        if conflict_note:
            safe_alts = [d for d in all_dishes if d.get("eligible") is True]
            if not safe_alts and len(search_msgs) < 3:
                yield self._emit_tool("search_restaurants", {"limit": 5}, step)
                return
            alt_text = (
                " Here are safe options you can add below: "
                + ", ".join(f"{d['name']} (₹{d['price']})" for d in safe_alts[:3])
                + "."
                if safe_alts
                else ""
            )
            async for ch in _yield_streamed_text(
                f"I found that this request conflicts with {conflict_note}.{alt_text}",
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        chosen_dish = self._pick_best_dish(
            all_dishes,
            query=search_query,
            max_unit_price=max_unit_price,
            max_eta=search_max_eta,
        )
        # If strict query (e.g. "paneer biryani") matched nothing after single-token fallback, match eligible dishes on that menu
        if chosen_dish is None and all_dishes:
            chosen_dish = self._pick_best_dish(
                all_dishes,
                query=search_query.split()[0] if search_query else None,
                max_unit_price=max_unit_price,
                max_eta=search_max_eta,
            ) or self._pick_best_dish(
                all_dishes,
                max_unit_price=max_unit_price,
                max_eta=search_max_eta,
            )

        if chosen_dish is None:
            # Try another restaurant from search results if current restaurant missed dish-level ETA/price/query
            tried_ids = {self._unwrap(m).get("restaurant", {}).get("id") for m in gm_msgs}
            if skip_rest_id:
                tried_ids.add(skip_rest_id)
            next_rest = self._pick_best_restaurant(restaurants, skip_ids=tried_ids)
            if next_rest is not None and len(gm_msgs) < 4:
                gm_args = {"restaurant_id": next_rest["id"], "eligible_only": True}
                if max_unit_price is not None:
                    gm_args["max_price"] = max_unit_price
                yield self._emit_tool("get_menu", gm_args, step)
                return

            async for ch in _yield_streamed_text(
                f"No eligible dish matched your exact filter (diet={profile['diet']}"
                + (f", max ₹{search_max_total}" if search_max_total else "")
                + (f", ETA ≤{search_max_eta} mins" if search_max_eta else "")
                + "). Would you like me to adjust the budget or ETA?",
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        # Strict request-budget check BEFORE cart addition
        projected_total = int(chosen_dish["price"]) * quantity
        if search_max_total is not None and projected_total > search_max_total:
            async for ch in _yield_streamed_text(
                f"The lowest eligible match ({chosen_dish['name']} x{quantity}) costs ₹{projected_total}, "
                f"which exceeds your requested ₹{search_max_total} budget. Should I look for another option or raise the limit?",
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        # If "show another restaurant", show options & update cart if desired (or show preview if prior cart active)
        if not add_msgs:
            yield self._emit_tool(
                "add_to_cart",
                {"dish_id": chosen_dish["dish_id"], "quantity": quantity, "clear_existing": True},
                step,
            )
            return

        add_data = self._unwrap(add_msgs[-1])
        if "error" in add_data:
            async for ch in _yield_streamed_text(
                "I couldn't add that item right now. Let's try another option!",
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        if not vc_msgs:
            yield self._emit_tool("view_cart", {}, step)
            return

        if not pv_msgs:
            yield self._emit_tool("preview_order", {}, step)
            return

        pv_data = self._unwrap(pv_msgs[-1])
        if "error" in pv_data:
            async for ch in _yield_streamed_text(
                f"Could not preview order: {pv_data['error']}.",
                provider=self.provider_name,
                model=self.model_name,
            ):
                yield ch
            return

        async for ch in _yield_streamed_text(
            self._format_preview_message(pv_data, profile),
            provider=self.provider_name,
            model=self.model_name,
        ):
            yield ch

    @staticmethod
    def _detect_request_safety_conflict(user_text: str, profile: Dict[str, Any]) -> Optional[str]:
        lower = user_text.lower()
        allergens = set(profile.get("allergens") or [])
        diet = profile.get("diet", "veg")

        if "shellfish" in allergens and any(w in lower for w in ("prawn", "shrimp", "crab", "lobster", "seafood")):
            return "an ingredient you've marked as an allergy (shellfish)"
        if "egg" in allergens and any(w in lower for w in ("egg", "omelette")):
            return "an ingredient you've marked as an allergy (egg)"
        if "soy" in allergens and any(w in lower for w in ("soy", "soya", "chinese")):
            return "an ingredient you've marked as an allergy (soy)"
        if "peanut" in allergens and "peanut" in lower and "no peanut" not in lower and "without peanut" not in lower:
            return "an ingredient you've marked as an allergy (peanut)"
        if "dairy" in allergens and any(w in lower for w in ("paneer", "cheese", "butter", "cream", "milk")) and "without dairy" not in lower:
            return "an ingredient you've marked as an allergy (dairy)"
        if diet in {"veg", "jain"} and any(w in lower for w in ("chicken", "mutton", "fish", "prawn", "meat")):
            return f"your current {diet} food selection"
        if diet == "egg" and any(w in lower for w in ("chicken", "mutton", "fish", "prawn", "meat")):
            return "your current egg/veg food selection"
        return None

    @staticmethod
    def _format_preview_message(
        pv: Dict[str, Any],
        profile: Dict[str, Any],
        *,
        prefix: str = "",
    ) -> str:
        items_str = ", ".join(
            f"{it['quantity']}x {it['dish_name']} (₹{it['line_total']})"
            for it in (pv.get("items") or [])
        )
        eta = (pv.get("eta") or {}).get("eta_minutes", "?")
        subtotal = pv.get("subtotal", 0)
        msg = (
            f"{prefix}Your order summary from **{pv.get('restaurant_name')}** is ready: "
            f"{items_str}. Total: **₹{subtotal}**, estimated delivery in **{eta} minutes**. "
        )
        if profile.get("default_budget") is not None and subtotal > float(profile["default_budget"]):
            msg += f"Note: ₹{subtotal} is above your ₹{profile['default_budget']:g} preference. "
        if pv.get("requires_high_value_approval"):
            msg += (
                f"**Extra confirmation needed:** Since your order total (₹{subtotal:,}) exceeds ₹2,000, "
                "please confirm high-value approval before placing your order."
            )
        else:
            msg += "Tap **Confirm & Place Order** or reply **'Yes, confirm'** when you're ready."
        return msg


def create_llm_provider(
    settings: Settings,
    *,
    force_deterministic: bool = False,
    provider_override: Optional[str] = None,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> LLMProvider:
    """Factory instantiating the configured LLM provider with zero hardcoded credentials."""
    if force_deterministic:
        return DeterministicTestProvider()

    chosen = (provider_override or settings.llm_provider or "gemini").strip().lower()
    if chosen == "deterministic":
        return DeterministicTestProvider()

    api_key = settings.get_llm_api_key(chosen)
    if chosen == "gemini":
        if not api_key:
            raise LLMProviderError("GEMINI_API_KEY is not configured.")
        return GeminiProvider(
            api_key=api_key,
            model_name=settings.llm_model or "gemini-2.5-flash",
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
            temperature=settings.llm_temperature,
            transport=transport,
        )
    if chosen == "groq":
        if not api_key:
            raise LLMProviderError("GROQ_API_KEY is not configured.")
        return OpenAICompatibleProvider(
            provider_name="groq",
            base_url="https://api.groq.com/openai/v1",
            api_key=api_key,
            model_name=settings.llm_model or "llama-3.3-70b-versatile",
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
            temperature=settings.llm_temperature,
            transport=transport,
        )
    if chosen == "openrouter":
        if not api_key:
            raise LLMProviderError("OPENROUTER_API_KEY is not configured.")
        return OpenAICompatibleProvider(
            provider_name="openrouter",
            base_url="https://openrouter.ai/api/v1",
            api_key=api_key,
            model_name=settings.llm_model or "openai/gpt-4o-mini",
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
            temperature=settings.llm_temperature,
            extra_headers={"X-Title": "Twiggy Genie"},
            transport=transport,
        )

    raise LLMProviderError(f"Unsupported LLM_PROVIDER: {chosen}")
