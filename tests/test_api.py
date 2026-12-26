"""
API integration tests for VoiceFarm using FastAPI TestClient and pytest.

Uses a temporary SQLite database per test so real/local dev data is untouched.
"""

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from backend.app import database as db
from backend.app.main import app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Create a FastAPI TestClient backed by an isolated temporary SQLite DB."""
    test_db = tmp_path / "api_test.db"
    monkeypatch.setattr(db, "DB_PATH", test_db)
    with TestClient(app) as test_client:
        yield test_client


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["supported_languages"] == ["en", "hi", "te"]


def test_create_filter_and_delete_demo_listings(client: TestClient) -> None:
    # Create a Telugu voice-mode demo listing
    te_payload = {
        "crop_name": "[DEMO] Sample Crop Telugu",
        "quantity_kg": 15,
        "price_inr_per_kg": 0,
        "seller_label": "[DEMO] Test Seller",
        "location_label": "[DEMO] Test District A",
        "language": "te",
        "input_mode": "voice",
        "is_demo": True,
    }
    create_res = client.post("/api/listings", json=te_payload)
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["input_mode"] == "voice"
    assert created["language"] == "te"

    # Filter by language=te
    te_list = client.get("/api/listings", params={"language": "te"}).json()
    assert len(te_list) == 1
    assert te_list[0]["id"] == created["id"]

    # Filter by search text matching location_label
    search_list = client.get("/api/listings", params={"search": "District A"}).json()
    assert len(search_list) == 1

    # Filter by max_price=0
    price_list = client.get("/api/listings", params={"max_price": 0}).json()
    assert any(item["id"] == created["id"] for item in price_list)

    # Delete the listing and confirm 404 afterward
    del_res = client.delete(f"/api/listings/{created['id']}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True

    missing_res = client.get(f"/api/listings/{created['id']}")
    assert missing_res.status_code == 404


def test_update_listing_and_demo_buyer_interests(client: TestClient) -> None:
    create_res = client.post(
        "/api/listings",
        json={
            "crop_name": "[DEMO] Original Crop",
            "quantity_kg": 20,
            "price_inr_per_kg": 0,
            "seller_label": "[DEMO] Test Seller",
            "location_label": "[DEMO] Village One",
            "language": "en",
            "input_mode": "manual",
            "is_demo": True,
        },
    )
    assert create_res.status_code == 201
    listing_id = create_res.json()["id"]

    # Update via PUT
    put_res = client.put(
        f"/api/listings/{listing_id}",
        json={
            "crop_name": "[DEMO] Updated Crop",
            "quantity_kg": 25,
            "price_inr_per_kg": 0,
            "seller_label": "[DEMO] Test Seller",
            "location_label": "[DEMO] Village Two",
            "language": "hi",
            "input_mode": "voice",
            "is_demo": True,
        },
    )
    assert put_res.status_code == 200
    updated = put_res.json()
    assert updated["crop_name"] == "[DEMO] Updated Crop"
    assert updated["quantity_kg"] == 25
    assert updated["language"] == "hi"

    # Missing ID returns 404 on PUT
    assert (
        client.put(
            "/api/listings/99999",
            json={
                "crop_name": "[DEMO] Missing",
                "quantity_kg": 10,
                "price_inr_per_kg": 0,
                "seller_label": "[DEMO] Seller",
                "location_label": "[DEMO] Village",
                "language": "en",
                "input_mode": "manual",
                "is_demo": True,
            },
        ).status_code
        == 404
    )

    # Create and list demo buyer interests
    interest_res = client.post(
        f"/api/listings/{listing_id}/interests",
        json={
            "buyer_label": "[DEMO] Sample Buyer",
            "offered_price_inr_per_kg": 0,
            "quantity_kg": 10,
            "note": "Demo test inquiry",
            "is_demo": True,
        },
    )
    assert interest_res.status_code == 201
    interest = interest_res.json()
    assert interest["listing_id"] == listing_id
    assert interest["buyer_label"] == "[DEMO] Sample Buyer"

    list_interests = client.get(f"/api/listings/{listing_id}/interests")
    assert list_interests.status_code == 200
    assert len(list_interests.json()) == 1

    # Listing response reflects updated interest_count
    fetched_after_add = client.get(f"/api/listings/{listing_id}").json()
    assert fetched_after_add["interest_count"] == 1

    # Delete interest entry
    del_interest = client.delete(f"/api/listings/interests/{interest['id']}")
    assert del_interest.status_code == 200
    assert client.get(f"/api/listings/{listing_id}/interests").json() == []
    assert client.get(f"/api/listings/{listing_id}").json()["interest_count"] == 0

    # Creating interest for nonexistent listing returns 404
    missing_interest = client.post(
        "/api/listings/99999/interests",
        json={
            "buyer_label": "[DEMO] Buyer",
            "offered_price_inr_per_kg": 0,
            "quantity_kg": 5,
            "note": "",
            "is_demo": True,
        },
    )
    assert missing_interest.status_code == 404


def test_create_listing_rejects_invalid_quantity(client: TestClient) -> None:
    bad_payload = {
        "crop_name": "[DEMO] Invalid Crop",
        "quantity_kg": -5,
        "price_inr_per_kg": 0,
        "seller_label": "[DEMO] Test Seller",
        "location_label": "[DEMO] Test Village",
        "language": "en",
        "input_mode": "manual",
        "is_demo": True,
    }
    response = client.post("/api/listings", json=bad_payload)
    assert response.status_code == 422


def test_farmers_buyers_and_mandi_reference_prices(client: TestClient) -> None:
    # Farmers CRUD
    farmer_res = client.post(
        "/api/farmers",
        json={
            "name": "[DEMO] Farmer One",
            "location_label": "[DEMO] Region A",
            "preferred_language": "te",
            "is_demo": True,
        },
    )
    assert farmer_res.status_code == 201
    farmer_id = farmer_res.json()["id"]
    assert any(f["id"] == farmer_id for f in client.get("/api/farmers").json())
    assert client.delete(f"/api/farmers/{farmer_id}").status_code == 200

    # Buyers CRUD
    buyer_res = client.post(
        "/api/buyers",
        json={
            "name": "[DEMO] Buyer One",
            "location_label": "[DEMO] Market B",
            "preferred_language": "hi",
            "is_demo": True,
        },
    )
    assert buyer_res.status_code == 201
    buyer_id = buyer_res.json()["id"]
    assert any(b["id"] == buyer_id for b in client.get("/api/buyers").json())
    assert client.delete(f"/api/buyers/{buyer_id}").status_code == 200

    # Mandi Reference Prices validation + CRUD
    bad_mandi = client.post(
        "/api/mandi-prices",
        json={
            "crop_name": "[DEMO] Crop",
            "market_label": "[DEMO] Market",
            "min_price_inr_per_kg": 30,
            "modal_price_inr_per_kg": 20,
            "max_price_inr_per_kg": 40,
            "is_demo": True,
        },
    )
    assert bad_mandi.status_code == 422

    mandi_res = client.post(
        "/api/mandi-prices",
        json={
            "crop_name": "[DEMO] Test Crop",
            "market_label": "[DEMO] Test Mandi",
            "min_price_inr_per_kg": 10,
            "modal_price_inr_per_kg": 15,
            "max_price_inr_per_kg": 20,
            "is_demo": True,
        },
    )
    assert mandi_res.status_code == 201
    mandi_id = mandi_res.json()["id"]
    assert len(client.get("/api/mandi-prices", params={"search": "Test Mandi"}).json()) == 1
    assert client.delete(f"/api/mandi-prices/{mandi_id}").status_code == 200


def test_accept_interest_into_transaction_and_cancel_restores_stock(client: TestClient) -> None:
    listing_res = client.post(
        "/api/listings",
        json={
            "crop_name": "[DEMO] Stock Crop",
            "quantity_kg": 50,
            "price_inr_per_kg": 0,
            "seller_label": "[DEMO] Seller",
            "location_label": "[DEMO] Village",
            "language": "en",
            "input_mode": "manual",
            "is_demo": True,
        },
    )
    listing_id = listing_res.json()["id"]

    # Over-requesting fails when accepting
    too_much_interest = client.post(
        f"/api/listings/{listing_id}/interests",
        json={
            "buyer_label": "[DEMO] Big Buyer",
            "offered_price_inr_per_kg": 10,
            "quantity_kg": 80,
            "note": "",
            "is_demo": True,
        },
    ).json()
    assert client.post(f"/api/transactions/from-interest/{too_much_interest['id']}").status_code == 400

    # Valid interest converts to transaction and deducts stock
    valid_interest = client.post(
        f"/api/listings/{listing_id}/interests",
        json={
            "buyer_label": "[DEMO] Buyer Two",
            "offered_price_inr_per_kg": 12,
            "quantity_kg": 20,
            "note": "Demo test",
            "is_demo": True,
        },
    ).json()
    tx_res = client.post(f"/api/transactions/from-interest/{valid_interest['id']}")
    assert tx_res.status_code == 201
    tx = tx_res.json()
    assert tx["total_inr"] == 240.0
    assert tx["status"] == "accepted"
    assert client.get(f"/api/listings/{listing_id}").json()["quantity_kg"] == 30.0

    # Cancelling restores stock back to 50.0 kg
    cancel_res = client.patch(f"/api/transactions/{tx['id']}", json={"status": "cancelled"})
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"
    assert client.get(f"/api/listings/{listing_id}").json()["quantity_kg"] == 50.0

    # Double-accepting the same interest returns 409 and reopening cancelled tx returns 400
    assert client.post(f"/api/transactions/from-interest/{valid_interest['id']}").status_code == 409
    assert client.patch(f"/api/transactions/{tx['id']}", json={"status": "completed"}).status_code == 400


def test_profile_links_and_complete_transaction(client: TestClient) -> None:
    farmer = client.post(
        "/api/farmers",
        json={
            "name": "[DEMO] Linked Farmer",
            "location_label": "[DEMO] Village Z",
            "preferred_language": "te",
            "is_demo": True,
        },
    ).json()
    buyer = client.post(
        "/api/buyers",
        json={
            "name": "[DEMO] Linked Buyer",
            "location_label": "[DEMO] Market Z",
            "preferred_language": "en",
            "is_demo": True,
        },
    ).json()

    listing = client.post(
        "/api/listings",
        json={
            "crop_name": "[DEMO] Linked Crop",
            "quantity_kg": 10,
            "price_inr_per_kg": 15,
            "seller_label": farmer["name"],
            "location_label": farmer["location_label"],
            "language": "te",
            "input_mode": "manual",
            "farmer_id": farmer["id"],
            "is_demo": True,
        },
    ).json()
    assert listing["farmer_id"] == farmer["id"]

    interest = client.post(
        f"/api/listings/{listing['id']}/interests",
        json={
            "buyer_id": buyer["id"],
            "buyer_label": buyer["name"],
            "offered_price_inr_per_kg": 15,
            "quantity_kg": 10,
            "note": "Full lot",
            "is_demo": True,
        },
    ).json()
    assert interest["buyer_id"] == buyer["id"]

    tx = client.post(f"/api/transactions/from-interest/{interest['id']}").json()
    assert client.get(f"/api/listings/{listing['id']}").json()["quantity_kg"] == 0.0

    done = client.patch(f"/api/transactions/{tx['id']}", json={"status": "completed"})
    assert done.status_code == 200
    assert done.json()["status"] == "completed"


def test_direct_buy_now_order(client: TestClient) -> None:
    listing = client.post(
        "/api/listings",
        json={
            "crop_name": "[DEMO] Instant Buy Crop",
            "quantity_kg": 30,
            "price_inr_per_kg": 22,
            "seller_label": "[DEMO] Farmer A",
            "location_label": "[DEMO] Village A",
            "language": "en",
            "input_mode": "manual",
            "is_demo": True,
        },
    ).json()

    # Over-ordering fails with 400
    too_much = client.post(
        f"/api/transactions/direct/{listing['id']}",
        json={"buyer_label": "[DEMO] Buyer X", "quantity_kg": 50, "is_demo": True},
    )
    assert too_much.status_code == 400

    # Valid direct order deducts stock and calculates total_inr from listed price
    order_res = client.post(
        f"/api/transactions/direct/{listing['id']}",
        json={"buyer_label": "[DEMO] Buyer X", "quantity_kg": 12, "is_demo": True},
    )
    assert order_res.status_code == 201
    order = order_res.json()
    assert order["agreed_price_inr_per_kg"] == 22.0
    assert order["total_inr"] == 264.0
    assert order["interest_id"] is None
    assert client.get(f"/api/listings/{listing['id']}").json()["quantity_kg"] == 18.0

    # Missing listing returns 404
    missing = client.post(
        "/api/transactions/direct/99999",
        json={"buyer_label": "[DEMO] Buyer X", "quantity_kg": 5, "is_demo": True},
    )
    assert missing.status_code == 404
