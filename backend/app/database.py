"""
VoiceFarm — SQLite Database Helper (Phase 6)

Uses Python's built-in `sqlite3` module so no external database server
is required. Stores data locally in `backend/data/voicefarm.db`.
"""

from contextlib import contextmanager
import json
import sqlite3
from pathlib import Path
from typing import Iterator

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "backend" / "data"
DB_PATH = DATA_DIR / "voicefarm.db"
DEMO_DATA_FILE = DATA_DIR / "demo_listings.json"


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection by column name and always close it afterward."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    # Enable foreign-key enforcement so ON DELETE CASCADE works in SQLite
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
    finally:
        conn.close()


def _ensure_column(
    conn: sqlite3.Connection, table_name: str, column_name: str, column_def: str
) -> None:
    """Safely add a column to an existing SQLite table if missing."""
    existing = {
        row["name"]
        for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    }
    if column_name not in existing:
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_def}")


def insert_demo_placeholder(conn: sqlite3.Connection) -> None:
    """
    Insert the clearly labeled [DEMO] placeholder record from demo_listings.json.
    Never fabricates real mandi prices, farmers, buyers, or transactions.
    """
    if not DEMO_DATA_FILE.exists():
        return

    with DEMO_DATA_FILE.open("r", encoding="utf-8") as file:
        demo_payload = json.load(file)

    for item in demo_payload.get("items", []):
        conn.execute(
            """
            INSERT INTO listings (
                crop_name, quantity_kg, price_inr_per_kg,
                seller_label, location_label, language, is_demo
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item["crop_name"],
                item["quantity_kg"],
                item["price_inr_per_kg"],
                item["seller_label"],
                item["location_label"],
                item.get("language", "en"),
                1 if item.get("is_demo", True) else 0,
            ),
        )


def _seed_initial_demo_profiles_and_prices(conn: sqlite3.Connection) -> None:
    """
    Seed one clearly labeled [DEMO] placeholder each in farmers, buyers, and
    mandi_prices when those tables are empty, without fabricating real-world data.
    """
    if conn.execute("SELECT COUNT(*) FROM farmers").fetchone()[0] == 0:
        conn.execute(
            """
            INSERT INTO farmers (name, location_label, preferred_language, is_demo)
            VALUES (?, ?, ?, 1)
            """,
            ("[DEMO] Sample Farmer", "[DEMO] Sample Region", "en"),
        )

    if conn.execute("SELECT COUNT(*) FROM buyers").fetchone()[0] == 0:
        conn.execute(
            """
            INSERT INTO buyers (name, location_label, preferred_language, is_demo)
            VALUES (?, ?, ?, 1)
            """,
            ("[DEMO] Sample Buyer", "[DEMO] Sample Market", "en"),
        )

    if conn.execute("SELECT COUNT(*) FROM mandi_prices").fetchone()[0] == 0:
        conn.execute(
            """
            INSERT INTO mandi_prices (
                crop_name, market_label, min_price_inr_per_kg,
                modal_price_inr_per_kg, max_price_inr_per_kg, unit_note, is_demo
            )
            VALUES (?, ?, ?, ?, ?, ?, 1)
            """,
            ("[DEMO] Sample Crop", "[DEMO] Sample Mandi", 0, 0, 0, "per kg (demo)"),
        )


def init_db() -> None:
    """
    Create database tables on startup and run safe migrations for older DBs.
    """
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS farmers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                location_label TEXT NOT NULL,
                preferred_language TEXT NOT NULL DEFAULT 'en',
                is_demo INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS buyers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                location_label TEXT NOT NULL,
                preferred_language TEXT NOT NULL DEFAULT 'en',
                is_demo INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS mandi_prices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                crop_name TEXT NOT NULL,
                market_label TEXT NOT NULL,
                min_price_inr_per_kg REAL NOT NULL,
                modal_price_inr_per_kg REAL NOT NULL,
                max_price_inr_per_kg REAL NOT NULL,
                unit_note TEXT NOT NULL DEFAULT 'per kg',
                is_demo INTEGER NOT NULL DEFAULT 1,
                recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                crop_name TEXT NOT NULL,
                quantity_kg REAL NOT NULL,
                price_inr_per_kg REAL NOT NULL,
                seller_label TEXT NOT NULL,
                location_label TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'en',
                input_mode TEXT NOT NULL DEFAULT 'manual',
                farmer_id INTEGER,
                is_demo INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS buyer_interests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                listing_id INTEGER NOT NULL,
                buyer_id INTEGER,
                buyer_label TEXT NOT NULL,
                offered_price_inr_per_kg REAL NOT NULL,
                quantity_kg REAL NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                is_demo INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (listing_id) REFERENCES listings(id) ON DELETE CASCADE
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                listing_id INTEGER NOT NULL,
                interest_id INTEGER,
                farmer_label TEXT NOT NULL,
                buyer_label TEXT NOT NULL,
                crop_name TEXT NOT NULL,
                quantity_kg REAL NOT NULL,
                agreed_price_inr_per_kg REAL NOT NULL,
                total_inr REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'accepted',
                is_demo INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (listing_id) REFERENCES listings(id) ON DELETE CASCADE,
                FOREIGN KEY (interest_id) REFERENCES buyer_interests(id) ON DELETE SET NULL
            )
            """
        )

        # Safe migrations for databases created in earlier phases
        _ensure_column(conn, "listings", "input_mode", "TEXT NOT NULL DEFAULT 'manual'")
        _ensure_column(conn, "listings", "farmer_id", "INTEGER")
        _ensure_column(conn, "buyer_interests", "buyer_id", "INTEGER")
        _ensure_column(conn, "buyer_interests", "status", "TEXT NOT NULL DEFAULT 'pending'")

        # Seed demo placeholders once when tables are empty
        if conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0] == 0:
            insert_demo_placeholder(conn)
        _seed_initial_demo_profiles_and_prices(conn)

        conn.commit()
