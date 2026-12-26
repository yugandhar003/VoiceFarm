"""
VoiceFarm — Phase 6 Marketplace Modules (Farmers, Buyers, Mandi Prices, Transactions)

All records are stored locally in SQLite in clear local learning/demo mode.
No real mandi feeds, payments, or external user accounts are fabricated.
"""

import sqlite3
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, status

from backend.app.database import get_connection
from backend.app.schemas import (
    DirectOrderCreate,
    MandiPriceCreate,
    MandiPriceResponse,
    ProfileCreate,
    ProfileResponse,
    TransactionResponse,
    TransactionStatusUpdate,
)

router = APIRouter(prefix="/api", tags=["Marketplace (Local Demo)"])

_PROFILE_TABLES = {"farmers": "Farmer", "buyers": "Buyer"}


def _row_to_profile(row: sqlite3.Row) -> ProfileResponse:
    return ProfileResponse(
        id=row["id"],
        name=row["name"],
        location_label=row["location_label"],
        preferred_language=row["preferred_language"],
        is_demo=bool(row["is_demo"]),
        created_at=row["created_at"],
    )


def _list_profiles(table: str) -> list[ProfileResponse]:
    with get_connection() as conn:
        rows = conn.execute(f"SELECT * FROM {table} ORDER BY id DESC").fetchall()
    return [_row_to_profile(row) for row in rows]


def _create_profile(table: str, payload: ProfileCreate) -> ProfileResponse:
    with get_connection() as conn:
        cursor = conn.execute(
            f"""
            INSERT INTO {table} (name, location_label, preferred_language, is_demo)
            VALUES (?, ?, ?, ?)
            """,
            (
                payload.name.strip(),
                payload.location_label.strip(),
                payload.preferred_language,
                1 if payload.is_demo else 0,
            ),
        )
        conn.commit()
        row = conn.execute(
            f"SELECT * FROM {table} WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return _row_to_profile(row)


def _delete_profile(table: str, profile_id: int) -> dict:
    label = _PROFILE_TABLES[table]
    with get_connection() as conn:
        cursor = conn.execute(f"DELETE FROM {table} WHERE id = ?", (profile_id,))
        conn.commit()
    if cursor.rowcount == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"{label} profile not found"
        )
    return {"deleted": True, "id": profile_id}


def _row_to_mandi_price(row: sqlite3.Row) -> MandiPriceResponse:
    return MandiPriceResponse(
        id=row["id"],
        crop_name=row["crop_name"],
        market_label=row["market_label"],
        min_price_inr_per_kg=row["min_price_inr_per_kg"],
        modal_price_inr_per_kg=row["modal_price_inr_per_kg"],
        max_price_inr_per_kg=row["max_price_inr_per_kg"],
        unit_note=row["unit_note"],
        is_demo=bool(row["is_demo"]),
        recorded_at=row["recorded_at"],
    )


def _row_to_transaction(row: sqlite3.Row) -> TransactionResponse:
    return TransactionResponse(
        id=row["id"],
        listing_id=row["listing_id"],
        interest_id=row["interest_id"],
        farmer_label=row["farmer_label"],
        buyer_label=row["buyer_label"],
        crop_name=row["crop_name"],
        quantity_kg=row["quantity_kg"],
        agreed_price_inr_per_kg=row["agreed_price_inr_per_kg"],
        total_inr=row["total_inr"],
        status=row["status"],
        is_demo=bool(row["is_demo"]),
        created_at=row["created_at"],
    )


@router.get("/farmers", response_model=list[ProfileResponse])
def list_farmers() -> list[ProfileResponse]:
    """List local/demo farmer profiles."""
    return _list_profiles("farmers")


@router.post("/farmers", response_model=ProfileResponse, status_code=status.HTTP_201_CREATED)
def create_farmer(payload: ProfileCreate) -> ProfileResponse:
    """Create a local/demo farmer profile."""
    return _create_profile("farmers", payload)


@router.delete("/farmers/{farmer_id}")
def delete_farmer(farmer_id: int) -> dict:
    """Delete a local/demo farmer profile."""
    return _delete_profile("farmers", farmer_id)


@router.get("/buyers", response_model=list[ProfileResponse])
def list_buyers() -> list[ProfileResponse]:
    """List local/demo buyer profiles."""
    return _list_profiles("buyers")


@router.post("/buyers", response_model=ProfileResponse, status_code=status.HTTP_201_CREATED)
def create_buyer(payload: ProfileCreate) -> ProfileResponse:
    """Create a local/demo buyer profile."""
    return _create_profile("buyers", payload)


@router.delete("/buyers/{buyer_id}")
def delete_buyer(buyer_id: int) -> dict:
    """Delete a local/demo buyer profile."""
    return _delete_profile("buyers", buyer_id)


@router.get("/mandi-prices", response_model=list[MandiPriceResponse])
def list_mandi_prices(
    search: Optional[str] = Query(default=None, max_length=80),
) -> list[MandiPriceResponse]:
    """List local/demo reference mandi prices, optionally filtered by crop or market."""
    sql = "SELECT * FROM mandi_prices"
    params: list[object] = []
    if search and search.strip():
        like = f"%{search.strip()}%"
        sql += " WHERE crop_name LIKE ? OR market_label LIKE ?"
        params.extend([like, like])
    sql += " ORDER BY id DESC"

    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_mandi_price(row) for row in rows]


@router.post("/mandi-prices", response_model=MandiPriceResponse, status_code=status.HTTP_201_CREATED)
def create_mandi_price(payload: MandiPriceCreate) -> MandiPriceResponse:
    """Save a local/demo reference mandi price entry."""
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO mandi_prices (
                crop_name, market_label, min_price_inr_per_kg,
                modal_price_inr_per_kg, max_price_inr_per_kg, unit_note, is_demo
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.crop_name.strip(),
                payload.market_label.strip(),
                payload.min_price_inr_per_kg,
                payload.modal_price_inr_per_kg,
                payload.max_price_inr_per_kg,
                payload.unit_note.strip() or "per kg (demo)",
                1 if payload.is_demo else 0,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM mandi_prices WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return _row_to_mandi_price(row)


@router.delete("/mandi-prices/{price_id}")
def delete_mandi_price(price_id: int) -> dict:
    """Delete a local/demo reference mandi price entry."""
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM mandi_prices WHERE id = ?", (price_id,))
        conn.commit()
    if cursor.rowcount == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Reference price not found"
        )
    return {"deleted": True, "id": price_id}


@router.get("/transactions", response_model=list[TransactionResponse])
def list_transactions() -> list[TransactionResponse]:
    """List local demo transactions (accepted/completed/cancelled), newest first."""
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM transactions ORDER BY id DESC").fetchall()
    return [_row_to_transaction(row) for row in rows]


def _create_transaction_for_listing(
    conn: sqlite3.Connection,
    listing: sqlite3.Row,
    buyer_label: str,
    requested_qty: float,
    agreed_price: float,
    interest_id: Optional[int] = None,
) -> sqlite3.Row:
    """Validate available listing stock, deduct it, and record a demo transaction."""
    available_qty = float(listing["quantity_kg"])
    if requested_qty > available_qty:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Requested quantity exceeds remaining listing stock.",
        )

    total_inr = round(requested_qty * agreed_price, 2)
    remaining_qty = round(available_qty - requested_qty, 2)

    conn.execute(
        "UPDATE listings SET quantity_kg = ? WHERE id = ?",
        (remaining_qty, listing["id"]),
    )
    cursor = conn.execute(
        """
        INSERT INTO transactions (
            listing_id, interest_id, farmer_label, buyer_label,
            crop_name, quantity_kg, agreed_price_inr_per_kg, total_inr, status, is_demo
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'accepted', 1)
        """,
        (
            listing["id"],
            interest_id,
            listing["seller_label"],
            buyer_label.strip(),
            listing["crop_name"],
            requested_qty,
            agreed_price,
            total_inr,
        ),
    )
    return conn.execute(
        "SELECT * FROM transactions WHERE id = ?", (cursor.lastrowid,)
    ).fetchone()


@router.post(
    "/transactions/direct/{listing_id}",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_direct_order(
    listing_id: int, payload: DirectOrderCreate
) -> TransactionResponse:
    """Place an instant demo order at the listing's posted price."""
    with get_connection() as conn:
        listing = conn.execute(
            "SELECT * FROM listings WHERE id = ?", (listing_id,)
        ).fetchone()
        if listing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found"
            )

        tx_row = _create_transaction_for_listing(
            conn=conn,
            listing=listing,
            buyer_label=payload.buyer_label,
            requested_qty=float(payload.quantity_kg),
            agreed_price=float(listing["price_inr_per_kg"]),
            interest_id=None,
        )
        conn.commit()

    return _row_to_transaction(tx_row)


@router.post(
    "/transactions/from-interest/{interest_id}",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
def accept_interest_into_transaction(interest_id: int) -> TransactionResponse:
    """
    Accept a pending demo buyer interest, create a local demo transaction,
    and deduct requested quantity from the parent listing's remaining stock.
    """
    with get_connection() as conn:
        interest = conn.execute(
            "SELECT * FROM buyer_interests WHERE id = ?", (interest_id,)
        ).fetchone()
        if interest is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Demo interest not found"
            )
        if interest["status"] != "pending":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This demo interest has already been accepted.",
            )

        listing = conn.execute(
            "SELECT * FROM listings WHERE id = ?", (interest["listing_id"],)
        ).fetchone()
        if listing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Parent listing not found"
            )

        tx_row = _create_transaction_for_listing(
            conn=conn,
            listing=listing,
            buyer_label=interest["buyer_label"],
            requested_qty=float(interest["quantity_kg"]),
            agreed_price=float(interest["offered_price_inr_per_kg"]),
            interest_id=interest_id,
        )
        conn.execute(
            "UPDATE buyer_interests SET status = 'accepted' WHERE id = ?",
            (interest_id,),
        )
        conn.commit()

    return _row_to_transaction(tx_row)


@router.patch("/transactions/{transaction_id}", response_model=TransactionResponse)
def update_transaction_status(
    transaction_id: int, payload: TransactionStatusUpdate
) -> TransactionResponse:
    """Mark an accepted demo transaction as completed or cancelled."""
    with get_connection() as conn:
        tx = conn.execute(
            "SELECT * FROM transactions WHERE id = ?", (transaction_id,)
        ).fetchone()
        if tx is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Demo transaction not found"
            )

        previous_status = tx["status"]
        if previous_status == "cancelled" and payload.status != "cancelled":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cancelled demo transactions cannot be reopened.",
            )

        if previous_status == "accepted" and payload.status == "cancelled":
            conn.execute(
                "UPDATE listings SET quantity_kg = ROUND(quantity_kg + ?, 2) WHERE id = ?",
                (tx["quantity_kg"], tx["listing_id"]),
            )

        conn.execute(
            "UPDATE transactions SET status = ? WHERE id = ?",
            (payload.status, transaction_id),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM transactions WHERE id = ?", (transaction_id,)
        ).fetchone()

    return _row_to_transaction(updated)
