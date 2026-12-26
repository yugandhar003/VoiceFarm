"""
VoiceFarm — Listings & Demo Buyer Interest Routes (Phase 6)

Provides Create, Read, Update (PUT), and Delete (CRUD) endpoints for
crop listings, plus Demo Buyer Interest endpoints linked via foreign key.
Uses parameterized SQL (`?`) throughout to prevent SQL injection.
"""

import sqlite3
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, status

from backend.app.database import get_connection, insert_demo_placeholder
from backend.app.schemas import (
    BuyerInterestCreate,
    BuyerInterestResponse,
    InputMode,
    ListingCreate,
    ListingResponse,
    ListingUpdate,
    SupportedLanguage,
)

router = APIRouter(prefix="/api/listings", tags=["Listings"])

LISTING_WITH_INTEREST_COUNT_SQL = """
    SELECT listings.*,
           (
               SELECT COUNT(*)
               FROM buyer_interests
               WHERE buyer_interests.listing_id = listings.id
           ) AS interest_count
    FROM listings
"""


def _row_to_listing(row: sqlite3.Row) -> ListingResponse:
    """Convert a SQLite Row object into a Pydantic ListingResponse."""
    return ListingResponse(
        id=row["id"],
        crop_name=row["crop_name"],
        quantity_kg=row["quantity_kg"],
        price_inr_per_kg=row["price_inr_per_kg"],
        seller_label=row["seller_label"],
        location_label=row["location_label"],
        language=row["language"],
        input_mode=row["input_mode"],
        farmer_id=row["farmer_id"] if "farmer_id" in row.keys() else None,
        is_demo=bool(row["is_demo"]),
        interest_count=row["interest_count"] if "interest_count" in row.keys() else 0,
        created_at=row["created_at"],
    )


def _row_to_interest(row: sqlite3.Row) -> BuyerInterestResponse:
    """Convert a SQLite Row object into a Pydantic BuyerInterestResponse."""
    return BuyerInterestResponse(
        id=row["id"],
        listing_id=row["listing_id"],
        buyer_id=row["buyer_id"] if "buyer_id" in row.keys() else None,
        buyer_label=row["buyer_label"],
        offered_price_inr_per_kg=row["offered_price_inr_per_kg"],
        quantity_kg=row["quantity_kg"],
        note=row["note"],
        status=row["status"] if "status" in row.keys() else "pending",
        is_demo=bool(row["is_demo"]),
        created_at=row["created_at"],
    )


def _fetch_listing_or_404(conn: sqlite3.Connection, listing_id: int) -> sqlite3.Row:
    """Fetch a listing row by ID or raise a standard HTTP 404 error."""
    row = conn.execute(
        f"{LISTING_WITH_INTEREST_COUNT_SQL} WHERE listings.id = ?",
        (listing_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found")
    return row


@router.get("", response_model=list[ListingResponse])
def list_listings(
    search: Optional[str] = Query(default=None, max_length=80, description="Filter by crop or location"),
    language: Optional[SupportedLanguage] = Query(default=None, description="Filter by language (en, hi, te)"),
    max_price: Optional[float] = Query(default=None, ge=0, description="Maximum price in INR per kg"),
    input_mode: Optional[InputMode] = Query(default=None, description="Filter by voice or manual"),
) -> list[ListingResponse]:
    """
    Return listings from SQLite with optional buyer discovery filters, newest first.
    Uses parameterized SQL (`?`) for every filter value to prevent SQL injection.
    """
    conditions: list[str] = []
    params: list[object] = []

    if search and search.strip():
        like_term = f"%{search.strip()}%"
        conditions.append("(crop_name LIKE ? OR location_label LIKE ?)")
        params.extend([like_term, like_term])

    if language is not None:
        conditions.append("language = ?")
        params.append(language)

    if max_price is not None:
        conditions.append("price_inr_per_kg <= ?")
        params.append(max_price)

    if input_mode is not None:
        conditions.append("input_mode = ?")
        params.append(input_mode)

    sql = LISTING_WITH_INTEREST_COUNT_SQL
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY listings.id DESC"

    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_listing(row) for row in rows]


@router.post("", response_model=ListingResponse, status_code=status.HTTP_201_CREATED)
def create_listing(payload: ListingCreate) -> ListingResponse:
    """Validate and save a new listing into SQLite."""
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO listings (
                crop_name, quantity_kg, price_inr_per_kg,
                seller_label, location_label, language, input_mode, farmer_id, is_demo
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.crop_name.strip(),
                payload.quantity_kg,
                payload.price_inr_per_kg,
                payload.seller_label.strip(),
                payload.location_label.strip(),
                payload.language,
                payload.input_mode,
                payload.farmer_id,
                1 if payload.is_demo else 0,
            ),
        )
        conn.commit()
        row = _fetch_listing_or_404(conn, cursor.lastrowid)

    return _row_to_listing(row)


@router.post("/demo-sample", response_model=list[ListingResponse], status_code=status.HTTP_201_CREATED)
def add_demo_sample() -> list[ListingResponse]:
    """Insert the clearly labeled [DEMO] placeholder record for testing."""
    with get_connection() as conn:
        insert_demo_placeholder(conn)
        conn.commit()
        rows = conn.execute(
            f"{LISTING_WITH_INTEREST_COUNT_SQL} ORDER BY listings.id DESC"
        ).fetchall()
    return [_row_to_listing(row) for row in rows]


@router.delete("/interests/{interest_id}")
def delete_buyer_interest(interest_id: int) -> dict:
    """Delete a single demo buyer interest entry by its ID."""
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM buyer_interests WHERE id = ?", (interest_id,))
        conn.commit()

    if cursor.rowcount == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demo interest not found")

    return {"deleted": True, "id": interest_id}


@router.get("/{listing_id}", response_model=ListingResponse)
def get_listing(listing_id: int) -> ListingResponse:
    """Fetch a single listing by its numeric ID."""
    with get_connection() as conn:
        row = _fetch_listing_or_404(conn, listing_id)
    return _row_to_listing(row)


@router.put("/{listing_id}", response_model=ListingResponse)
def update_listing(listing_id: int, payload: ListingUpdate) -> ListingResponse:
    """Update an existing crop listing by its numeric ID."""
    with get_connection() as conn:
        _fetch_listing_or_404(conn, listing_id)
        conn.execute(
            """
            UPDATE listings
            SET crop_name = ?,
                quantity_kg = ?,
                price_inr_per_kg = ?,
                seller_label = ?,
                location_label = ?,
                language = ?,
                input_mode = ?,
                farmer_id = ?,
                is_demo = ?
            WHERE id = ?
            """,
            (
                payload.crop_name.strip(),
                payload.quantity_kg,
                payload.price_inr_per_kg,
                payload.seller_label.strip(),
                payload.location_label.strip(),
                payload.language,
                payload.input_mode,
                payload.farmer_id,
                1 if payload.is_demo else 0,
                listing_id,
            ),
        )
        conn.commit()
        updated_row = _fetch_listing_or_404(conn, listing_id)

    return _row_to_listing(updated_row)


@router.delete("/{listing_id}")
def delete_listing(listing_id: int) -> dict:
    """Delete a listing by its numeric ID (cascades to related demo interests)."""
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM listings WHERE id = ?", (listing_id,))
        conn.commit()

    if cursor.rowcount == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found")

    return {"deleted": True, "id": listing_id}


@router.get("/{listing_id}/interests", response_model=list[BuyerInterestResponse])
def list_buyer_interests(listing_id: int) -> list[BuyerInterestResponse]:
    """List clearly labeled demo buyer interests for a given listing."""
    with get_connection() as conn:
        _fetch_listing_or_404(conn, listing_id)
        rows = conn.execute(
            "SELECT * FROM buyer_interests WHERE listing_id = ? ORDER BY id DESC",
            (listing_id,),
        ).fetchall()
    return [_row_to_interest(row) for row in rows]


@router.post(
    "/{listing_id}/interests",
    response_model=BuyerInterestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_buyer_interest(
    listing_id: int, payload: BuyerInterestCreate
) -> BuyerInterestResponse:
    """Save a clearly labeled demo buyer interest inquiry for a listing."""
    with get_connection() as conn:
        _fetch_listing_or_404(conn, listing_id)
        cursor = conn.execute(
            """
            INSERT INTO buyer_interests (
                listing_id, buyer_id, buyer_label, offered_price_inr_per_kg,
                quantity_kg, note, status, is_demo
            )
            VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
            """,
            (
                listing_id,
                payload.buyer_id,
                payload.buyer_label.strip(),
                payload.offered_price_inr_per_kg,
                payload.quantity_kg,
                payload.note.strip(),
                1 if payload.is_demo else 0,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM buyer_interests WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()

    return _row_to_interest(row)
