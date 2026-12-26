"""
VoiceFarm — Phase 2 Backend Entry Point

Starts the FastAPI web server, initializes the SQLite database on startup,
registers modular API routers, and serves the mobile-first frontend.
"""

from contextlib import asynccontextmanager
import json
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.app.database import init_db
from backend.app.routes.ai import router as ai_router
from backend.app.routes.listings import router as listings_router
from backend.app.routes.marketplace import router as marketplace_router
from backend.app.services.gemini_assistant import get_gemini_status

# Build reliable file paths relative to this file (works across Windows/Mac/Linux)
BASE_DIR = Path(__file__).resolve().parent.parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
DEMO_DATA_FILE = BASE_DIR / "backend" / "data" / "demo_listings.json"

# Load local .env if present (kept out of version control by .gitignore)
load_dotenv(BASE_DIR / ".env")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Run startup setup (create SQLite tables) before serving requests."""
    init_db()
    yield


# Create the FastAPI application instance
app = FastAPI(
    title="VoiceFarm API (Phase 6)",
    description="Voice-first marketplace prototype with Farmers, Buyers, Mandi Reference Prices, Demo Transactions, Edit/CRUD & Gemini AI.",
    version="0.6.0",
    lifespan=lifespan,
)

# Register modular API routes
app.include_router(listings_router)
app.include_router(marketplace_router)
app.include_router(ai_router)


@app.get("/api/health")
def health_check() -> dict:
    """Simple endpoint to verify that the backend server is running."""
    gemini_status = get_gemini_status()
    return {
        "status": "ok",
        "project": "VoiceFarm",
        "phase": "Phase 6 - Farmers, Buyers, Mandi Prices & Transactions (Demo)",
        "supported_languages": ["en", "hi", "te"],
        "gemini_configured": gemini_status.configured,
    }


@app.get("/api/demo-preview")
def get_demo_preview() -> dict:
    """
    Returns clearly labeled DEMO placeholder data from a local JSON file.
    No real mandi prices, farmers, buyers, or transactions are used here.
    """
    if not DEMO_DATA_FILE.exists():
        return {
            "is_demo": True,
            "notice": "DEMO DATA file not found.",
            "items": [],
        }

    with DEMO_DATA_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


# Mount the frontend folder at "/" AFTER API routes so /api/* and /docs stay reachable.
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
