"""Three-user isolation and authorization tests across carts, orders, confirmations, and conversations."""

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.main import create_app
from app.models import ConversationDocument, ConversationMessage
from app.repositories import ConversationRepository

TEST_JWT_SECRET = "test-user-isolation-secret-key-64-characters-1234567890abcd"


@pytest.fixture()
def client(seeded_mock_db):
    settings = Settings(jwt_secret_key=TEST_JWT_SECRET, jwt_algorithm="HS256")
    app = create_app(db=seeded_mock_db, settings=settings)
    with TestClient(app) as c:
        yield c


def _create_user(client: TestClient, idx: int):
    reg = client.post(
        "/api/auth/register",
        json={
            "name": f"User {idx}",
            "email": f"iso_user_{idx}@example.com",
            "password": "StrongPassword123!",
            "city": "Bengaluru",
            "address": f"Address {idx}",
            "diet": "nonveg",
        },
    )
    assert reg.status_code == 201
    return reg.json()["user"]["id"], {"Authorization": f"Bearer {reg.json()['token']}"}


def test_three_user_isolation_across_all_resources(client, seeded_mock_db):
    u1_id, h1 = _create_user(client, 1)
    u2_id, h2 = _create_user(client, 2)
    u3_id, h3 = _create_user(client, 3)

    # User 1 populates cart with high-value subtotal (> ₹2,000) and generates confirmation
    assert client.post("/api/cart/items", headers=h1, json={"dish_id": "D0001", "quantity": 7}).status_code == 200
    preview1 = client.post("/api/orders/preview", headers=h1).json()
    conf1 = preview1["confirmation_id"]

    # User 2 & User 3 cannot view, update, or delete User 1's cart
    assert client.get(f"/api/cart?user_id={u1_id}", headers=h2).status_code == 403
    assert client.get(f"/api/cart?user_id={u1_id}", headers=h3).status_code == 403
    assert client.post("/api/cart/items", headers=h2, json={"dish_id": "D0001", "quantity": 1, "user_id": u1_id}).status_code == 422
    assert client.patch("/api/cart/items/D0001", headers=h2, json={"quantity": 2}).status_code == 404
    assert client.delete("/api/cart/items/D0001", headers=h3).status_code == 404
    assert client.get("/api/cart", headers=h1).json()["items"][0]["quantity"] == 7

    # User 2 & User 3 cannot approve or consume User 1's confirmation ID
    assert client.post("/api/orders/confirmations/approve", headers=h2, json={"confirmation_id": conf1}).status_code == 403
    assert client.post("/api/orders", headers=h3, json={"confirmation_id": conf1}).status_code == 403

    # User 1 approves and places order
    assert client.post("/api/orders/confirmations/approve", headers=h1, json={"confirmation_id": conf1}).status_code == 200
    ord1 = client.post("/api/orders", headers=h1, json={"confirmation_id": conf1}).json()
    ord1_id = ord1["id"]

    # User 2 & User 3 cannot list via user_id param, track, or cancel User 1's order
    assert client.get(f"/api/orders?user_id={u1_id}", headers=h2).status_code == 403
    assert client.get("/api/orders", headers=h2).json()["orders"] == []
    assert client.get("/api/orders", headers=h3).json()["orders"] == []
    assert client.get(f"/api/orders/{ord1_id}", headers=h2).status_code == 403
    assert client.get(f"/api/orders/{ord1_id}", headers=h3).status_code == 403
    assert client.post(f"/api/orders/{ord1_id}/cancel", headers=h2).status_code == 403
    assert client.post(f"/api/orders/{ord1_id}/cancel", headers=h3).status_code == 403

    # User 1's order remains PLACED
    assert client.get(f"/api/orders/{ord1_id}", headers=h1).json()["status"] == "PLACED"

    # Cross-user conversation isolation via ConversationRepository
    conv_repo = ConversationRepository(seeded_mock_db)
    conv_repo.create(
        ConversationDocument(
            id="conv_u1",
            user_id=u1_id,
            title="Private Order Chat",
            messages=[ConversationMessage(id="m1", role="user", content="secret address")],
        )
    )
    assert conv_repo.get_by_id_for_user("conv_u1", u1_id) is not None
    assert conv_repo.get_by_id_for_user("conv_u1", u2_id) is None
    assert conv_repo.get_by_id_for_user("conv_u1", u3_id) is None
    assert conv_repo.list_for_user(u2_id) == []
    assert (
        conv_repo.append_messages(
            "conv_u1",
            u2_id,
            [ConversationMessage(id="m_hijack", role="user", content="tamper")],
        )
        is None
    )
    assert len(conv_repo.get_by_id_for_user("conv_u1", u1_id).messages) == 1
