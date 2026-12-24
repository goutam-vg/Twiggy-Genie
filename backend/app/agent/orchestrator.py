"""Genie multi-turn orchestration engine connecting LLM providers to real MCP tools."""

import asyncio
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import re
from typing import Any, AsyncIterator, Awaitable, Callable, Dict, List, Optional
import uuid

import httpx
from pymongo.database import Database

from ..core.config import Settings
from ..core.dish_images import canonical_dish_image_key
from ..core.exceptions import ForbiddenAccessError, LLMProviderError, NotFoundError
from ..models import ConversationDocument, ConversationMessage, FoodMode, UserDocument
from ..repositories import (
    ConversationRepository,
    OrderConfirmationRepository,
    OrderRepository,
)
from .food_mode_client import submit_food_mode_update
from .high_value_client import submit_high_value_approval
from .llm_provider import LLMProvider, LLMToolCall
from .mcp_client import TwiggyMCPClient, redact_sensitive_data
from .nlu import (
    classify_confirmation_intent,
    classify_mode_switch_reply,
    extract_explicit_food_mode_request,
    extract_order_constraints,
)
from .prompts import build_system_prompt, wrap_untrusted_tool_result
from .schemas import AgentEventType, LLMUsage, ToolTraceRecord


def _ensure_utc(dt: Any) -> Optional[datetime]:
    if dt is None:
        return None
    if isinstance(dt, str):
        parsed = datetime.fromisoformat(dt.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    if isinstance(dt, datetime):
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return None


def _format_sse(event_type: AgentEventType, conversation_id: str, data: Dict[str, Any]) -> str:
    payload = {
        "type": event_type.value,
        "conversation_id": conversation_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": data,
    }
    return f"event: {event_type.value}\ndata: {json.dumps(payload, default=str)}\n\n"


def _hash_confirmation_id(confirmation_id: str) -> str:
    return hashlib.sha256(confirmation_id.strip().encode("utf-8")).hexdigest()


def _effective_mode_str(user: UserDocument) -> str:
    if user.profile.active_food_mode is not None:
        return user.profile.active_food_mode.value
    return user.profile.diet.value


def _detect_allergen_blocker(user_text: str, user: UserDocument) -> Optional[str]:
    lower = user_text.lower()
    allergens = set(user.profile.allergens or [])
    if "shellfish" in allergens and any(w in lower for w in ("prawn", "shrimp", "crab", "lobster", "seafood")):
        return "shellfish"
    if "egg" in allergens and any(w in lower for w in ("egg", "omelette")):
        return "egg"
    if "soy" in allergens and any(w in lower for w in ("soy", "soya", "chinese")):
        return "soy"
    if "peanut" in allergens and "peanut" in lower and "no peanut" not in lower and "without peanut" not in lower:
        return "peanut"
    if "dairy" in allergens and any(w in lower for w in ("paneer", "cheese", "butter", "cream", "milk")) and "without dairy" not in lower:
        return "dairy"
    if "gluten" in allergens and any(w in lower for w in ("naan", "roti", "bhature", "paratha", "noodles")) and "gluten free" not in lower and "gluten-free" not in lower:
        return "gluten"
    return None


def _detect_mode_switch_conflict(user_text: str, active_mode: str) -> Optional[tuple[str, str]]:
    """Return `(target_mode, label)` when user requests meat/egg dishes incompatible with active veg/jain mode."""
    lower = user_text.lower()
    mode = active_mode.lower()
    if mode in {"veg", "jain", "egg", "eggetarian"} and any(
        re.search(rf"\b{w}\b", lower) for w in ("chicken", "mutton", "fish", "prawn", "crab", "meat", "lamb")
    ):
        return ("nonveg", "Non-Veg")
    if mode in {"veg", "jain"} and re.search(r"\b(?:egg|eggs|omelette)\b", lower) and "eggless" not in lower and "no egg" not in lower and "without egg" not in lower:
        return ("egg", "Egg")
    return None


def _humanize_customer_error(raw_error: str) -> str:
    """Convert internal backend/MCP exceptions into warm, customer-friendly copy without losing real safety warnings."""
    low = (raw_error or "").lower()
    if "allergen" in low or "allergy" in low:
        return (
            "I found that this dish contains an ingredient you've marked as an allergy. "
            "I'll keep it out of your cart and find a safer alternative."
        )
    if "does not match your current" in low or "veg_type" in low or "jain" in low or "incompatible with" in low:
        return "That dish doesn't match your current food selection. Would you like to switch food mode or explore alternatives?"
    if "expired" in low:
        return "Your order summary has expired. Let's review your cart again."
    if "modified" in low or "changed" in low:
        return "Your cart changed since your last summary, so let's preview your updated cart."
    if "closed" in low:
        return "This restaurant isn't accepting orders right now. Let's pick another open kitchen nearby!"
    if "confirmation" in low:
        return "Your order summary needs to be refreshed before placing the order."
    return "I couldn't complete that right now. Let's try another option."


def _extract_recommendations_from_menu(data: Dict[str, Any], *, limit: int = 4) -> List[Dict[str, Any]]:
    rest = data.get("restaurant") or {}
    rest_id = str(rest.get("id") or "")
    rest_name = str(rest.get("name") or "")
    cuisine = str(rest.get("cuisine") or "")
    dishes = data.get("dishes") or []
    cards: List[Dict[str, Any]] = []
    seen_base: set[str] = set()
    for d in dishes:
        if d.get("eligible") is not True:
            continue
        name = str(d.get("name") or "")
        base = re.sub(r"\s*\((?:Combo|Large|Regular|Special)\)$", "", name, flags=re.IGNORECASE).strip().lower()
        key = f"{rest_id}:{base}"
        if key in seen_base and len(cards) < 3:
            continue
        seen_base.add(key)
        cards.append(
            {
                "dish_id": str(d.get("dish_id") or d.get("id") or ""),
                "name": name,
                "price": int(d.get("price") or 0),
                "veg_type": str(d.get("veg_type") or "veg"),
                "jain_friendly": bool(d.get("jain_friendly")),
                "spice_level": int(d.get("spice_level") or 0),
                "prep_minutes": int(d.get("prep_minutes") or 15),
                "rating": float(d.get("rating") or 4.2),
                "eta_minutes": int(d.get("eta_minutes") or 25),
                "restaurant_id": rest_id or str(d.get("restaurant_id") or ""),
                "restaurant_name": rest_name,
                "cuisine": cuisine,
                "image_key": canonical_dish_image_key(name, cuisine),
            }
        )
        if len(cards) >= limit:
            break
    return cards


class GenieOrchestrator:
    """Orchestrates multi-turn conversational ordering through the authenticated `/mcp` server."""

    MAX_TOOL_STEPS = 8
    HISTORY_WINDOW = 12

    def __init__(
        self,
        *,
        db: Database,
        settings: Settings,
        llm_provider: LLMProvider,
        mcp_url: str,
        api_base_url: str,
        http_transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self._db = db
        self._settings = settings
        self._llm = llm_provider
        self._mcp_url = mcp_url
        self._api_base_url = api_base_url.rstrip("/")
        self._http_transport = http_transport
        self._conv_repo = ConversationRepository(db)
        self._order_repo = OrderRepository(db)
        self._conf_repo = OrderConfirmationRepository(db)

    def _compute_usual_order(self, user_id: str) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
        """Summarize authenticated user's most frequently ordered dish (read-only memory)."""
        orders = self._order_repo.list_for_user(user_id, limit=25)
        if not orders:
            return None, None

        counts: Counter[tuple[str, str, str, int]] = Counter()
        for order in orders:
            for item in order.items:
                counts[(order.restaurant_id, order.restaurant_name, item.dish_name, item.unit_price)] += item.quantity

        if not counts:
            return None, None

        (rest_id, rest_name, dish_name, unit_price), total_qty = counts.most_common(1)[0]
        usual = {
            "restaurant_id": rest_id,
            "restaurant_name": rest_name,
            "dish_name": dish_name,
            "unit_price": unit_price,
            "count": total_qty,
        }
        summary = f"Most frequent dish: {dish_name} from {rest_name} (ordered qty {total_qty}, ₹{unit_price})."
        return usual, summary

    def resolve_conversation(
        self,
        *,
        user: UserDocument,
        conversation_id: Optional[str],
        initial_title: str,
    ) -> ConversationDocument:
        """Load a user-owned conversation or create a new one; reject cross-user access."""
        if conversation_id:
            raw = self._conv_repo.get_by_id_raw(conversation_id)
            if raw is None:
                raise NotFoundError(f"Conversation `{conversation_id}` not found.")
            if raw.user_id != user.id:
                raise ForbiddenAccessError("Cannot access another user's conversation.")
            return raw

        conv = ConversationDocument(
            id=f"conv_{uuid.uuid4().hex[:16]}",
            user_id=user.id,
            title=initial_title.strip()[:80] or "New Genie Order",
        )
        return self._conv_repo.create(conv)

    def _build_llm_history(self, conv: ConversationDocument, current_message: str) -> List[Dict[str, Any]]:
        history: List[Dict[str, Any]] = []
        recent = conv.messages[-self.HISTORY_WINDOW :] if conv.messages else []
        for msg in recent:
            if msg.role in {"user", "assistant"} and msg.content:
                history.append({"role": msg.role, "content": msg.content})
        history.append({"role": "user", "content": current_message})
        return history

    def _persist_conversation_state(
        self,
        *,
        conv_id: str,
        user_id: str,
        new_messages: List[ConversationMessage],
        pending_confirmation: Optional[Dict[str, Any]],
        pending_clarification: Optional[Dict[str, Any]],
        pending_mode_switch: Optional[Dict[str, Any]],
        last_restaurant_id: Optional[str],
        last_restaurant_name: Optional[str],
        active_constraints: Optional[Dict[str, Any]],
    ) -> None:
        self._conv_repo.append_messages(
            conv_id,
            user_id,
            new_messages,
            updated_fields={
                "pending_confirmation": pending_confirmation,
                "pending_clarification": pending_clarification,
                "pending_mode_switch": pending_mode_switch,
                "last_restaurant_id": last_restaurant_id,
                "last_restaurant_name": last_restaurant_name,
                "active_constraints": active_constraints,
            },
        )

    async def _delete_single_cart_item_via_rest(
        self,
        *,
        bearer_token: str,
        dish_id: str,
    ) -> None:
        """Delete single remaining cart item via authenticated REST endpoint when MCP lacks remove."""
        url = f"{self._api_base_url}/api/cart/items/{dish_id}"
        kwargs: Dict[str, Any] = {
            "headers": {"Authorization": f"Bearer {bearer_token}"},
            "timeout": httpx.Timeout(10.0, connect=5.0),
            "trust_env": False,
        }
        if self._http_transport is not None:
            kwargs["transport"] = self._http_transport
        async with httpx.AsyncClient(**kwargs) as client:
            resp = await client.delete(url)
            resp.raise_for_status()

    async def stream_chat(
        self,
        *,
        user: UserDocument,
        bearer_token: str,
        conversation: ConversationDocument,
        message: str,
        is_disconnected_fn: Optional[Callable[[], Awaitable[bool]]] = None,
    ) -> AsyncIterator[str]:
        """Run one authenticated multi-step Genie turn and yield SSE frames."""
        conv_id = conversation.id
        now = datetime.now(timezone.utc)

        yield _format_sse(
            AgentEventType.MESSAGE_START,
            conv_id,
            {
                "conversation_id": conv_id,
                "provider": self._llm.provider_name,
                "model": self._llm.model_name,
            },
        )

        traces: List[ToolTraceRecord] = []
        recommendations: List[Dict[str, Any]] = []
        latest_cart: Optional[Dict[str, Any]] = None
        latest_preview: Optional[Dict[str, Any]] = None
        latest_order: Optional[Dict[str, Any]] = None
        effective_user = user
        pending_confirmation = dict(conversation.pending_confirmation) if conversation.pending_confirmation else None
        pending_clarification = dict(conversation.pending_clarification) if conversation.pending_clarification else None
        pending_mode_switch = dict(conversation.pending_mode_switch) if conversation.pending_mode_switch else None
        last_restaurant_id = conversation.last_restaurant_id
        last_restaurant_name = conversation.last_restaurant_name
        active_constraints = dict(conversation.active_constraints) if conversation.active_constraints else None
        assistant_chunks: List[str] = []
        total_usage = LLMUsage(provider=self._llm.provider_name, model=self._llm.model_name)
        stale_preview_notice: Optional[str] = None
        clarification_emitted = False
        clarification_meta: Dict[str, Any] = {}
        effective_message = message

        user_msg_doc = ConversationMessage(
            id=f"msg_{uuid.uuid4().hex[:12]}",
            role="user",
            content=message,
        )

        try:
            async with TwiggyMCPClient(
                mcp_url=self._mcp_url,
                bearer_token=bearer_token,
                transport=self._http_transport,
                timeout_seconds=self._settings.llm_timeout_seconds,
            ) as mcp_client:
                # 0. Food-mode lifecycle handling: confirmed switch reply, explicit mode switch, or polite conflict prompt
                mode_switch_short_circuit_reply: Optional[str] = None
                if pending_mode_switch and not pending_confirmation:
                    switch_decision = classify_mode_switch_reply(message)
                    if switch_decision is True:
                        target_mode = str(pending_mode_switch.get("target_mode") or "nonveg")
                        resume_msg = str(pending_mode_switch.get("resume_message") or "")
                        await submit_food_mode_update(
                            base_url=self._api_base_url,
                            bearer_token=bearer_token,
                            food_mode=target_mode,
                            transport=self._http_transport,
                        )
                        effective_user = effective_user.model_copy(
                            update={
                                "profile": effective_user.profile.model_copy(
                                    update={"active_food_mode": FoodMode(target_mode)}
                                )
                            }
                        )
                        pending_mode_switch = None
                        pending_confirmation = None
                        effective_message = resume_msg or f"order {target_mode} food"
                        yield _format_sse(
                            AgentEventType.FOOD_MODE_UPDATED,
                            conv_id,
                            {
                                "active_food_mode": target_mode,
                                "saved_default_diet": effective_user.profile.diet.value,
                            },
                        )
                    elif switch_decision is False:
                        pending_mode_switch = None
                        mode_switch_short_circuit_reply = (
                            f"Got it! Keeping your current {effective_user.profile.diet.value} food selection. "
                            "Tell me what dishes you'd like to explore."
                        )
                    else:
                        pending_mode_switch = None

                if mode_switch_short_circuit_reply is None:
                    explicit_mode = extract_explicit_food_mode_request(effective_message)
                    cur_mode_str = _effective_mode_str(effective_user)
                    if explicit_mode and explicit_mode != cur_mode_str:
                        await submit_food_mode_update(
                            base_url=self._api_base_url,
                            bearer_token=bearer_token,
                            food_mode=explicit_mode,
                            transport=self._http_transport,
                        )
                        effective_user = effective_user.model_copy(
                            update={
                                "profile": effective_user.profile.model_copy(
                                    update={"active_food_mode": FoodMode(explicit_mode)}
                                )
                            }
                        )
                        yield _format_sse(
                            AgentEventType.FOOD_MODE_UPDATED,
                            conv_id,
                            {
                                "active_food_mode": explicit_mode,
                                "saved_default_diet": effective_user.profile.diet.value,
                            },
                        )
                    elif not pending_confirmation:
                        allergen_blocker = _detect_allergen_blocker(effective_message, effective_user)
                        mode_conflict = (
                            None
                            if allergen_blocker
                            else _detect_mode_switch_conflict(effective_message, cur_mode_str)
                        )
                        if mode_conflict is not None:
                            target_mode, target_label = mode_conflict
                            pending_mode_switch = {
                                "target_mode": target_mode,
                                "resume_message": effective_message,
                            }
                            clarification_emitted = True
                            clarification_meta = {
                                "suggested_mode": target_mode,
                                "action_label": f"Switch to {target_label}",
                            }
                            mode_switch_short_circuit_reply = (
                                f"You're currently browsing Vegetarian dishes. Would you like to switch to {target_label} for this order?"
                                if target_mode == "nonveg"
                                else f"You're currently browsing Vegetarian dishes. Would you like to include {target_label} dishes for this order?"
                            )

                # Validate existing pending confirmation against expiry, cart version, and DB state
                raw_confirm_attempt = classify_confirmation_intent(
                    effective_message,
                    has_pending_confirmation=pending_confirmation is not None,
                    requires_high_value_approval=False,
                    high_value_prompt_count=0,
                )
                high_value_approved_ready = False
                if pending_confirmation:
                    exp = _ensure_utc(pending_confirmation.get("expires_at"))
                    conf_id = str(pending_confirmation.get("confirmation_id") or "")
                    conf_owner = pending_confirmation.get("user_id")
                    conf_conv = pending_confirmation.get("conversation_id")
                    if exp is None or exp <= now or conf_owner != effective_user.id or conf_conv != conv_id:
                        pending_confirmation = None
                        stale_preview_notice = "Your previous order preview expired."
                    else:
                        # Check live cart state through MCP to detect any cart modification
                        vc_check = await mcp_client.call_tool("view_cart", {})
                        if not vc_check.ok or not vc_check.data:
                            pending_confirmation = None
                        else:
                            latest_cart = vc_check.data
                            if (
                                not latest_cart.get("items")
                                or latest_cart.get("version") != pending_confirmation.get("cart_version")
                            ):
                                pending_confirmation = None
                                stale_preview_notice = (
                                    "Your cart changed since your last preview, so the previous confirmation was invalidated."
                                )
                            else:
                                conf_doc = self._conf_repo.get_by_hash(_hash_confirmation_id(conf_id))
                                if conf_doc is None or conf_doc.consumed or _ensure_utc(conf_doc.expires_at) <= now:
                                    pending_confirmation = None
                                    stale_preview_notice = "Your previous order summary expired."
                                else:
                                    high_value_approved_ready = bool(conf_doc.high_value_approved)
                                    pending_confirmation["high_value_approved"] = high_value_approved_ready

                # Deterministic confirmation & high-value approval classification on HTTP user input
                confirm_intent = classify_confirmation_intent(
                    effective_message,
                    has_pending_confirmation=pending_confirmation is not None,
                    requires_high_value_approval=bool(
                        pending_confirmation and pending_confirmation.get("requires_high_value_approval")
                    ),
                    high_value_prompt_count=int(
                        (pending_confirmation or {}).get("high_value_prompt_count", 0)
                    ),
                )

                user_confirmed_order = False
                user_rejected_order = False
                needs_high_value_reconfirm = False
                if pending_confirmation:
                    if confirm_intent.is_rejection_or_abort:
                        pending_confirmation = None
                        user_rejected_order = True
                    elif confirm_intent.is_explicit_confirm:
                        requires_hv = bool(pending_confirmation.get("requires_high_value_approval"))
                        if requires_hv and not high_value_approved_ready:
                            if confirm_intent.is_explicit_high_value_approval:
                                approved = await submit_high_value_approval(
                                    base_url=self._api_base_url,
                                    bearer_token=bearer_token,
                                    confirmation_id=pending_confirmation["confirmation_id"],
                                    transport=self._http_transport,
                                )
                                if approved:
                                    high_value_approved_ready = True
                                    pending_confirmation["high_value_approved"] = True
                                    user_confirmed_order = True
                            else:
                                pending_confirmation["high_value_prompt_count"] = (
                                    int(pending_confirmation.get("high_value_prompt_count", 0)) + 1
                                )
                                needs_high_value_reconfirm = True
                        else:
                            user_confirmed_order = True

                # Extract constraints for context continuity (used for "show another restaurant", etc.)
                constraints = extract_order_constraints(effective_message)
                remove_status_message: Optional[str] = None
                if constraints.intent_kind == "remove_item":
                    pending_confirmation = None
                    vc_res = await mcp_client.call_tool("view_cart", {})
                    if vc_res.ok and vc_res.data:
                        items = vc_res.data.get("items") or []
                        if not items:
                            remove_status_message = "Your cart is already empty."
                        else:
                            target_idx: Optional[int] = len(items) - 1
                            if constraints.dish_id:
                                found = next(
                                    (i for i, it in enumerate(items) if it["dish_id"] == constraints.dish_id),
                                    None,
                                )
                                if found is None:
                                    remove_status_message = f"Dish {constraints.dish_id} was not found in your cart."
                                    target_idx = None
                                else:
                                    target_idx = found
                            if target_idx is not None:
                                removed = items[target_idx]
                                keep = [it for i, it in enumerate(items) if i != target_idx]
                                if not keep:
                                    await self._delete_single_cart_item_via_rest(
                                        bearer_token=bearer_token,
                                        dish_id=removed["dish_id"],
                                    )
                                    vc_after = await mcp_client.call_tool("view_cart", {})
                                    if vc_after.ok and vc_after.data is not None:
                                        latest_cart = vc_after.data
                                        yield _format_sse(
                                            AgentEventType.CART_UPDATED,
                                            conv_id,
                                            {"cart": latest_cart},
                                        )
                                    remove_status_message = (
                                        f"Removed {removed['dish_name']} from your cart. Your cart is now empty."
                                    )
                                else:
                                    for idx, k_item in enumerate(keep):
                                        add_res = await mcp_client.call_tool(
                                            "add_to_cart",
                                            {
                                                "dish_id": k_item["dish_id"],
                                                "quantity": int(k_item["quantity"]),
                                                "clear_existing": idx == 0,
                                            },
                                        )
                                        if add_res.ok and add_res.data is not None:
                                            latest_cart = add_res.data
                                    if latest_cart is not None:
                                        yield _format_sse(
                                            AgentEventType.CART_UPDATED,
                                            conv_id,
                                            {"cart": latest_cart},
                                        )
                                    remove_status_message = (
                                        f"Removed {removed['dish_name']}. Remaining cart subtotal: ₹{latest_cart.get('subtotal', 0) if latest_cart else 0}."
                                    )

                if constraints.intent_kind == "order_request":
                    active_constraints = {
                        "city": constraints.city,
                        "cuisine": constraints.cuisine,
                        "dish_query": constraints.dish_query,
                        "max_total": constraints.max_total,
                        "max_eta_minutes": constraints.max_eta_minutes,
                        "min_spice": constraints.min_spice,
                        "max_spice": constraints.max_spice,
                        "quantity": constraints.quantity,
                    }

                usual_order, usual_summary = self._compute_usual_order(effective_user.id)
                system_prompt = build_system_prompt(
                    user=effective_user,
                    pending_confirmation=pending_confirmation,
                    pending_clarification=pending_clarification,
                    last_restaurant_id=last_restaurant_id,
                    last_restaurant_name=last_restaurant_name,
                    usual_summary=usual_summary,
                    user_confirmed_order=user_confirmed_order,
                    high_value_approved_ready=high_value_approved_ready,
                )

                llm_messages = self._build_llm_history(conversation, effective_message)
                if mode_switch_short_circuit_reply is not None:
                    assistant_chunks.append(mode_switch_short_circuit_reply)
                    yield _format_sse(
                        AgentEventType.MESSAGE_DELTA,
                        conv_id,
                        {"delta": mode_switch_short_circuit_reply},
                    )
                    if clarification_emitted:
                        yield _format_sse(
                            AgentEventType.CLARIFICATION_REQUIRED,
                            conv_id,
                            {"question": mode_switch_short_circuit_reply, **clarification_meta},
                        )
                elif stale_preview_notice and raw_confirm_attempt.is_explicit_confirm:
                    # Short-circuit stale confirmation safely before letting any placement happen
                    reply_text = f"{stale_preview_notice} Please preview your cart again before placing an order."
                    assistant_chunks.append(reply_text)
                    yield _format_sse(AgentEventType.MESSAGE_DELTA, conv_id, {"delta": reply_text})
                elif needs_high_value_reconfirm and pending_confirmation:
                    subtotal_val = pending_confirmation.get("subtotal", 0)
                    reply_text = (
                        f"Your order totals ₹{subtotal_val:,}, which exceeds ₹2,000 and requires an additional "
                        "explicit high-value approval before placement. Please reply 'Approve high-value order' "
                        "(or approve via the confirmation control) to place this order."
                    )
                    assistant_chunks.append(reply_text)
                    yield _format_sse(AgentEventType.MESSAGE_DELTA, conv_id, {"delta": reply_text})
                    yield _format_sse(
                        AgentEventType.CONFIRMATION_REQUIRED,
                        conv_id,
                        {
                            "confirmation_id": pending_confirmation["confirmation_id"],
                            "subtotal": subtotal_val,
                            "total": pending_confirmation.get("total", subtotal_val),
                            "requires_high_value_approval": True,
                            "high_value_approved": False,
                            "expires_at": pending_confirmation["expires_at"],
                        },
                    )
                else:
                    # Multi-step LLM + MCP tool loop
                    for _step in range(self.MAX_TOOL_STEPS):
                        if is_disconnected_fn and await is_disconnected_fn():
                            raise asyncio.CancelledError("Client disconnected.")

                        step_text: List[str] = []
                        step_tool_calls: List[LLMToolCall] = []

                        turn_context = {
                            "pending_confirmation": pending_confirmation,
                            "user_confirmed_order": user_confirmed_order,
                            "high_value_approved_ready": high_value_approved_ready,
                            "user_rejected_order": user_rejected_order,
                            "usual_order": usual_order,
                            "last_restaurant_id": last_restaurant_id,
                            "active_constraints": active_constraints,
                            "remove_status_message": remove_status_message,
                            "active_food_mode": _effective_mode_str(effective_user),
                        }

                        async for chunk in self._llm.stream_turn(
                            system_prompt=system_prompt,
                            messages=llm_messages,
                            tools=mcp_client.tools,
                            context=turn_context,
                        ):
                            if is_disconnected_fn and await is_disconnected_fn():
                                raise asyncio.CancelledError("Client disconnected.")
                            if chunk.text_delta:
                                step_text.append(chunk.text_delta)
                                assistant_chunks.append(chunk.text_delta)
                                yield _format_sse(
                                    AgentEventType.MESSAGE_DELTA,
                                    conv_id,
                                    {"delta": chunk.text_delta},
                                )
                            if chunk.tool_calls:
                                step_tool_calls.extend(chunk.tool_calls)
                            if chunk.usage:
                                total_usage.prompt_tokens += chunk.usage.prompt_tokens
                                total_usage.completion_tokens += chunk.usage.completion_tokens
                                total_usage.total_tokens += chunk.usage.total_tokens

                        if not step_tool_calls:
                            break

                        # Record assistant tool request turn in history (preserving Gemini thoughtSignature)
                        llm_messages.append(
                            {
                                "role": "assistant",
                                "content": "".join(step_text),
                                "tool_calls": [
                                    {
                                        "id": tc.id,
                                        "name": tc.name,
                                        "arguments": tc.arguments,
                                        "thought_signature": tc.thought_signature,
                                    }
                                    for tc in step_tool_calls
                                ],
                            }
                        )

                        for tc in step_tool_calls:
                            if is_disconnected_fn and await is_disconnected_fn():
                                raise asyncio.CancelledError("Client disconnected.")

                            redacted_args = redact_sensitive_data(tc.arguments or {})
                            trace_id = f"tr_{uuid.uuid4().hex[:10]}"
                            yield _format_sse(
                                AgentEventType.TOOL_CALL_STARTED,
                                conv_id,
                                {
                                    "trace_id": trace_id,
                                    "tool_name": tc.name,
                                    "arguments": redacted_args,
                                },
                            )

                            # Mandatory security gate blocking unauthorized `place_order`
                            if tc.name == "place_order":
                                gate_err = self._check_place_order_gate(
                                    tc=tc,
                                    pending_confirmation=pending_confirmation,
                                    user_confirmed_order=user_confirmed_order,
                                    high_value_approved_ready=high_value_approved_ready,
                                )
                                if gate_err:
                                    trace = ToolTraceRecord(
                                        id=trace_id,
                                        tool_name=tc.name,
                                        arguments=redacted_args,
                                        completed_at=datetime.now(timezone.utc),
                                        duration_ms=0,
                                        status="blocked",
                                        error=gate_err,
                                    )
                                    traces.append(trace)
                                    yield _format_sse(
                                        AgentEventType.TOOL_CALL_FAILED,
                                        conv_id,
                                        trace.model_dump(mode="json"),
                                    )
                                    llm_messages.append(
                                        {
                                            "role": "tool",
                                            "tool_call_id": tc.id,
                                            "name": tc.name,
                                            "content": {"error": gate_err},
                                        }
                                    )
                                    continue

                            res = await mcp_client.call_tool(tc.name, tc.arguments)
                            if not res.ok:
                                trace = ToolTraceRecord(
                                    id=trace_id,
                                    tool_name=tc.name,
                                    arguments=redacted_args,
                                    started_at=res.started_at,
                                    completed_at=res.completed_at,
                                    duration_ms=res.duration_ms,
                                    status="failed",
                                    result_summary=res.summary,
                                    error=res.error,
                                )
                                traces.append(trace)
                                yield _format_sse(
                                    AgentEventType.TOOL_CALL_FAILED,
                                    conv_id,
                                    trace.model_dump(mode="json"),
                                )
                                llm_messages.append(
                                    {
                                        "role": "tool",
                                        "tool_call_id": tc.id,
                                        "name": tc.name,
                                        "content": {"error": res.error or "MCP call failed"},
                                    }
                                )
                                continue

                            trace = ToolTraceRecord(
                                id=trace_id,
                                tool_name=tc.name,
                                arguments=redacted_args,
                                started_at=res.started_at,
                                completed_at=res.completed_at,
                                duration_ms=res.duration_ms,
                                status="completed",
                                result_summary=res.summary,
                            )
                            traces.append(trace)
                            yield _format_sse(
                                AgentEventType.TOOL_CALL_COMPLETED,
                                conv_id,
                                trace.model_dump(mode="json"),
                            )

                            data = res.data or {}
                            if tc.name == "get_menu":
                                rest = data.get("restaurant") or {}
                                if rest.get("id"):
                                    last_restaurant_id = rest["id"]
                                    last_restaurant_name = rest.get("name")
                                cards = _extract_recommendations_from_menu(data, limit=4)
                                if cards:
                                    recommendations = cards
                                    yield _format_sse(
                                        AgentEventType.RECOMMENDATIONS_CREATED,
                                        conv_id,
                                        {"recommendations": cards},
                                    )
                            elif tc.name == "add_to_cart":
                                pending_confirmation = None
                                latest_cart = data
                                if data.get("restaurant_id"):
                                    last_restaurant_id = data["restaurant_id"]
                                    last_restaurant_name = data.get("restaurant_name")
                                yield _format_sse(AgentEventType.CART_UPDATED, conv_id, {"cart": data})
                            elif tc.name == "view_cart":
                                latest_cart = data
                                if data.get("restaurant_id"):
                                    last_restaurant_id = data["restaurant_id"]
                                    last_restaurant_name = data.get("restaurant_name")
                                yield _format_sse(AgentEventType.CART_UPDATED, conv_id, {"cart": data})
                            elif tc.name == "preview_order":
                                latest_preview = data
                                req_hv = bool(data.get("requires_high_value_approval"))
                                hv_ok = bool(data.get("high_value_approved"))
                                high_value_approved_ready = hv_ok
                                pending_confirmation = {
                                    "confirmation_id": data["confirmation_id"],
                                    "user_id": user.id,
                                    "conversation_id": conv_id,
                                    "cart_version": data["cart_version"],
                                    "restaurant_id": data["restaurant_id"],
                                    "restaurant_name": data["restaurant_name"],
                                    "items": data.get("items") or [],
                                    "subtotal": data["subtotal"],
                                    "total": data["total"],
                                    "eta_minutes": (data.get("eta") or {}).get("eta_minutes", 0),
                                    "requires_high_value_approval": req_hv,
                                    "high_value_approved": hv_ok,
                                    "high_value_prompt_count": 0,
                                    "created_at": datetime.now(timezone.utc),
                                    "expires_at": data["expires_at"],
                                }
                                yield _format_sse(
                                    AgentEventType.ORDER_PREVIEW_CREATED,
                                    conv_id,
                                    {"preview": data},
                                )
                                yield _format_sse(
                                    AgentEventType.CONFIRMATION_REQUIRED,
                                    conv_id,
                                    {
                                        "confirmation_id": data["confirmation_id"],
                                        "subtotal": data["subtotal"],
                                        "total": data["total"],
                                        "requires_high_value_approval": req_hv,
                                        "high_value_approved": hv_ok,
                                        "expires_at": data["expires_at"],
                                    },
                                )
                            elif tc.name == "place_order":
                                pending_confirmation = None
                                latest_order = data
                                yield _format_sse(
                                    AgentEventType.ORDER_PLACED,
                                    conv_id,
                                    {"order": data},
                                )
                            elif tc.name in {"track_order", "cancel_order"}:
                                latest_order = data
                                yield _format_sse(
                                    AgentEventType.ORDER_STATUS_UPDATED,
                                    conv_id,
                                    {"order": data},
                                )

                            llm_messages.append(
                                {
                                    "role": "tool",
                                    "tool_call_id": tc.id,
                                    "name": tc.name,
                                    "content": wrap_untrusted_tool_result(tc.name, data),
                                }
                            )

                final_reply = "".join(assistant_chunks).strip()
                mutated_or_ordered = any(
                    t.tool_name in {"add_to_cart", "preview_order", "place_order", "track_order", "cancel_order"}
                    for t in traces
                )
                if mode_switch_short_circuit_reply is None and (
                    constraints.intent_kind == "clarify_vague"
                    or (
                        not mutated_or_ordered
                        and not latest_preview
                        and not latest_order
                        and "?" in final_reply
                        and not user_rejected_order
                    )
                ):
                    clarification_emitted = True
                    pending_clarification = {"question": final_reply, "asked_at": datetime.now(timezone.utc)}
                    yield _format_sse(
                        AgentEventType.CLARIFICATION_REQUIRED,
                        conv_id,
                        {"question": final_reply},
                    )
                elif mode_switch_short_circuit_reply is None:
                    pending_clarification = None

                assistant_msg_doc = ConversationMessage(
                    id=f"msg_{uuid.uuid4().hex[:12]}",
                    role="assistant",
                    content=final_reply,
                    tool_calls=[t.model_dump(mode="json") for t in traces],
                    recommendations=recommendations,
                )
                self._persist_conversation_state(
                    conv_id=conv_id,
                    user_id=effective_user.id,
                    new_messages=[user_msg_doc, assistant_msg_doc],
                    pending_confirmation=pending_confirmation,
                    pending_clarification=pending_clarification,
                    pending_mode_switch=pending_mode_switch,
                    last_restaurant_id=last_restaurant_id,
                    last_restaurant_name=last_restaurant_name,
                    active_constraints=active_constraints,
                )

                yield _format_sse(
                    AgentEventType.MESSAGE_COMPLETED,
                    conv_id,
                    {
                        "conversation_id": conv_id,
                        "reply": final_reply,
                        "tool_traces": [t.model_dump(mode="json") for t in traces],
                        "recommendations": recommendations,
                        "cart": latest_cart,
                        "preview": latest_preview,
                        "order": latest_order,
                        "active_food_mode": _effective_mode_str(effective_user),
                        "saved_default_diet": effective_user.profile.diet.value,
                        "clarification_required": clarification_emitted,
                        "pending_confirmation": pending_confirmation,
                        "pending_mode_switch": pending_mode_switch,
                        "usage": total_usage.model_dump(),
                        "status": "completed",
                    },
                )

        except asyncio.CancelledError:
            # Never auto-place orders on disconnect; record partial aborted user message if clean
            return
        except LLMProviderError as exc:
            err_msg = _humanize_customer_error(str(exc))
            yield _format_sse(
                AgentEventType.ERROR,
                conv_id,
                {"detail": err_msg, "code": "llm_provider_error"},
            )
            yield _format_sse(
                AgentEventType.MESSAGE_COMPLETED,
                conv_id,
                {
                    "conversation_id": conv_id,
                    "reply": "",
                    "tool_traces": [t.model_dump(mode="json") for t in traces],
                    "status": "error",
                    "error": err_msg,
                },
            )
        except Exception as exc:
            err_msg = _humanize_customer_error(str(exc))
            yield _format_sse(
                AgentEventType.ERROR,
                conv_id,
                {"detail": err_msg, "code": "agent_error"},
            )
            yield _format_sse(
                AgentEventType.MESSAGE_COMPLETED,
                conv_id,
                {
                    "conversation_id": conv_id,
                    "reply": "",
                    "tool_traces": [t.model_dump(mode="json") for t in traces],
                    "status": "error",
                    "error": err_msg,
                },
            )

    @staticmethod
    def _check_place_order_gate(
        *,
        tc: LLMToolCall,
        pending_confirmation: Optional[Dict[str, Any]],
        user_confirmed_order: bool,
        high_value_approved_ready: bool,
    ) -> Optional[str]:
        if pending_confirmation is None:
            return "Blocked: no active order preview exists; call preview_order and wait for user approval."
        if not user_confirmed_order:
            return "Blocked: explicit user confirmation is required after order preview."
        supplied_id = str((tc.arguments or {}).get("confirmation_id") or "").strip()
        if not supplied_id or supplied_id != str(pending_confirmation.get("confirmation_id") or ""):
            return "Blocked: confirmation_id does not match the active user-owned preview."
        if pending_confirmation.get("requires_high_value_approval") and not high_value_approved_ready:
            return "Blocked: orders above ₹2,000 require explicit additional high-value approval first."
        return None
