"""
Database unit tests for VoiceFarm (uses Python's built-in unittest).

Tests SQLite table creation, [DEMO] placeholder seeding, and the
Phase 2 -> Phase 3 schema migration without touching the live database.
"""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend.app import database as db


class TestDatabaseSetup(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = db.DB_PATH

    def tearDown(self) -> None:
        db.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def test_init_db_creates_table_and_seeds_demo_once(self) -> None:
        db.DB_PATH = Path(self.temp_dir.name) / "fresh_test.db"

        db.init_db()
        with db.get_connection() as conn:
            rows = conn.execute("SELECT * FROM listings").fetchall()
            farmers = conn.execute("SELECT * FROM farmers").fetchall()
            buyers = conn.execute("SELECT * FROM buyers").fetchall()
            prices = conn.execute("SELECT * FROM mandi_prices").fetchall()

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["is_demo"], 1)
        self.assertEqual(rows[0]["input_mode"], "manual")
        self.assertEqual(len(farmers), 1)
        self.assertEqual(len(buyers), 1)
        self.assertEqual(len(prices), 1)

        # Calling init_db() again should not duplicate the demo placeholder
        db.init_db()
        with db.get_connection() as conn:
            rows_after = conn.execute("SELECT * FROM listings").fetchall()

        self.assertEqual(len(rows_after), 1)

    def test_init_db_migrates_phase2_table_safely(self) -> None:
        old_db_path = Path(self.temp_dir.name) / "phase2_test.db"
        conn = sqlite3.connect(old_db_path)
        conn.execute(
            """
            CREATE TABLE listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                crop_name TEXT NOT NULL,
                quantity_kg REAL NOT NULL,
                price_inr_per_kg REAL NOT NULL,
                seller_label TEXT NOT NULL,
                location_label TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'en',
                is_demo INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()
        conn.close()

        db.DB_PATH = old_db_path
        db.init_db()

        with db.get_connection() as check_conn:
            columns = {
                row["name"]
                for row in check_conn.execute("PRAGMA table_info(listings)").fetchall()
            }

        self.assertIn("input_mode", columns)

    def test_buyer_interests_cascade_delete(self) -> None:
        db.DB_PATH = Path(self.temp_dir.name) / "cascade_test.db"
        db.init_db()

        with db.get_connection() as conn:
            listing_id = conn.execute("SELECT id FROM listings LIMIT 1").fetchone()["id"]
            conn.execute(
                """
                INSERT INTO buyer_interests (
                    listing_id, buyer_label, offered_price_inr_per_kg, quantity_kg, note, is_demo
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (listing_id, "[DEMO] Test Buyer", 0, 5, "Demo note", 1),
            )
            conn.commit()

            count_before = conn.execute("SELECT COUNT(*) FROM buyer_interests").fetchone()[0]
            self.assertEqual(count_before, 1)

            conn.execute("DELETE FROM listings WHERE id = ?", (listing_id,))
            conn.commit()

            count_after = conn.execute("SELECT COUNT(*) FROM buyer_interests").fetchone()[0]
            self.assertEqual(count_after, 0)


if __name__ == "__main__":
    unittest.main()
