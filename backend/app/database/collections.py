"""Canonical MongoDB collection names for Twiggy Genie."""

from enum import Enum


class CollectionName(str, Enum):
    """All eight required MongoDB collections."""

    USERS = "users"
    RESTAURANTS = "restaurants"
    DISHES = "dishes"
    CARTS = "carts"
    ORDERS = "orders"
    ORDER_CONFIRMATIONS = "order_confirmations"
    CONVERSATIONS = "conversations"
    TOKEN_REVOCATIONS = "token_revocations"


REQUIRED_COLLECTIONS = tuple(c.value for c in CollectionName)
