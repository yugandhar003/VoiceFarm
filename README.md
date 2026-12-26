# VoiceFarm

**VoiceFarm** is a voice-first, mobile-first marketplace prototype designed for Indian farmers, with planned support for **Telugu**, **Hindi**, and **English**.

> **Project Stage:** Phase 6 — Farmers, Buyers, Mandi Reference Prices & Demo Transactions (with Gemini AI Assistant)  
> Local demo/test mode continues to work completely free with no API key required. To enable **Gemini AI Smart Voice, Audio & Crop Photo Capture**, add a `GEMINI_API_KEY` from Google AI Studio to `.env` (see `.env.example`).

---

## Why VoiceFarm?

Many agricultural marketplaces assume users can comfortably type complex forms on desktop screens. VoiceFarm explores a simpler approach:
- **Mobile-first interface:** Large touch targets and lightweight pages suited for smartphones.
- **Multilingual foundation:** Separate translation files (`en`, `hi`, `te`) for English, Hindi, and Telugu.
- **Voice-ready + Gemini AI design:** Uses browser Web Speech API + local parser by default, and upgrades seamlessly with the **Gemini Interactions API (`gemini-4-hydrogen`)** for natural multilingual speech/audio capture, Indian unit conversion (e.g., quintals to kg), and crop photo recognition.

---

## Tech Stack

- **Backend:** Python + [FastAPI](https://fastapi.tiangolo.com/) + Uvicorn + Pydantic + `google-genai` (Interactions API)
- **Frontend:** HTML5, CSS3 (mobile-first), Vanilla JavaScript (ES Modules)
- **Voice Input (Phase 3 + Gemini AI):** Browser [Web Speech API](https://developer.mozilla.org/en-US/docs/Web/API/Web_Speech_API) (`en-IN`, `hi-IN`, `te-IN`), browser `MediaRecorder` audio capture + optional crop photo upload parsed by `gemini-4-hydrogen` (`/api/ai/parse-listing`), with automatic local text/form fallback
- **Database (Phase 2+):** Built-in Python `sqlite3` (`backend/data/voicefarm.db`) + clearly labeled demo placeholder (`backend/data/demo_listings.json`)

---

## Folder Structure

```text
VioceFarm/
├── README.md                  # Project documentation and roadmap
├── requirements.txt           # Backend Python dependencies
├── Procfile                   # Start command for PaaS cloud hosts
├── render.yaml                # Render Blueprint config for 1-click public deployment
├── .env.example               # Template for optional GEMINI_API_KEY
├── .gitignore                 # Files/folders ignored by Git (venv, .env, *.db, etc.)
├── backend/
│   ├── app/
│   │   ├── __init__.py        # Makes backend/app a Python package
│   │   ├── database.py        # SQLite connection, listings & buyer_interests tables, migrations
│   │   ├── schemas.py         # Pydantic CRUD, buyer interest & AI extraction models
│   │   ├── main.py            # FastAPI entry point, .env loading & lifespan DB init
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   └── gemini_assistant.py  # Gemini Interactions API structured extractor
│   │   └── routes/
│   │       ├── __init__.py    # Makes routes a Python package
│   │       ├── listings.py    # CRUD, filter, PUT & demo interest API endpoints
│   │       ├── marketplace.py # Farmers, Buyers, Mandi Reference Prices & Transactions
│   │       └── ai.py          # Gemini AI endpoints (/api/ai/status, /api/ai/parse-listing)
│   └── data/
│       └── demo_listings.json # Clearly labeled demo placeholder data
└── frontend/
    ├── index.html             # Mobile-first starter webpage + listing form
    ├── css/
    │   └── styles.css         # Mobile-first responsive styles
    ├── js/
    │   ├── app.js             # Frontend entry point (i18n, voice + fallback, CRUD)
    │   ├── voiceController.js # Web Speech API wrapper (en-IN, hi-IN, te-IN)
    │   └── voiceParser.js     # Extracts crop, quantity, and price from spoken/typed text
    └── locales/
        ├── en.json            # English UI labels
        ├── hi.json            # Hindi UI labels
        └── te.json            # Telugu UI labels
└── tests/
    ├── __init__.py            # Marks tests as a Python package
    ├── test_database.py       # SQLite initialization & migration unit tests
    ├── test_api.py            # FastAPI CRUD, filter, and validation tests
    └── test_ai.py             # Gemini Smart Listing Assistant unit & API tests
```

---

## Setup Instructions (Windows PowerShell)

1. **Create a Python virtual environment** (keeps project packages isolated):
   ```powershell
   python -m venv venv
   ```

2. **Activate the virtual environment**:
   ```powershell
   .\venv\Scripts\Activate.ps1
   ```

3. **Install backend and testing dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```

4. **Optional — Enable Gemini AI Smart Listing Assistant**:
   Copy `.env.example` to `.env` and set your key from [Google AI Studio](https://aistudio.google.com/apikey):
   ```powershell
   Copy-Item .env.example .env
   ```
   Without a key, VoiceFarm automatically uses the built-in local text parser (`voiceParser.js`).

5. **Run automated tests**:
   ```powershell
   pytest
   ```

6. **Start the local development server**:
   ```powershell
   uvicorn backend.app.main:app --reload
   ```

7. **Open the app in your browser**:
   - Mobile-first starter UI: `http://127.0.0.1:8000`
   - Automatic FastAPI docs: `http://127.0.0.1:8000/docs`

---

## Deploy to a Public 24/7 URL (Free on Render)

Because `http://127.0.0.1:8000` only works on your own computer, deploy to **Render** to get a public `https://<your-app>.onrender.com` link you can open from any phone or browser:

1. **Install Git** (if not installed) and push this folder to a **GitHub** repository:
   ```powershell
   winget install Git.Git
   git init
   git add .
   git commit -m "Initial VoiceFarm Phase 6"
   ```
   *(Create a new repo on https://github.com/new and follow its `git remote add origin ...` + `git push -u origin main` commands.)*

2. **Deploy on Render** (https://render.com):
   - Sign in with GitHub → click **New +** → **Blueprint** (or **Web Service**).
   - Select your `VoiceFarm` GitHub repo — Render automatically reads `render.yaml` (`pip install -r requirements.txt` and `uvicorn backend.app.main:app --host 0.0.0.0 --port $PORT`).
   - *(Optional)* Set `GEMINI_API_KEY` in Render's **Environment** tab if you want Gemini AI enabled online; leave blank to use local parser mode.
   - Wait ~2 minutes for the build to finish and open your live `https://voicefarm-xxxx.onrender.com` link on any phone or browser!

> **Note on SQLite on Render's Free Tier:** Render's free web service restarts after inactivity, which resets the local `voicefarm.db` file back to the initial demo placeholders. For permanent cloud data storage later, attach a persistent disk or migrate to PostgreSQL.

---

## API Endpoints Overview

- `GET /api/health` — Backend status, active phase, supported languages, and Gemini configuration check
- `GET /api/listings` — List & filter crop listings (`search`, `language`, `max_price`, `input_mode`) with `interest_count`
- `POST /api/listings` — Create a new demo listing
- `PUT /api/listings/{listing_id}` — Edit an existing demo listing
- `DELETE /api/listings/{listing_id}` — Delete a listing (cascades to related `buyer_interests`)
- `GET /api/listings/{listing_id}/interests` & `POST /api/listings/{listing_id}/interests` — View and add demo buyer interests
- `DELETE /api/listings/interests/{interest_id}` — Delete a demo buyer interest entry
- `GET/POST/DELETE /api/farmers` & `/api/buyers` — Manage local/demo farmer and buyer profiles
- `GET/POST/DELETE /api/mandi-prices` — Local/demo reference mandi price board (user-entered test benchmarks)
- `GET /api/transactions`, `POST /api/transactions/direct/{listing_id}`, `POST /api/transactions/from-interest/{interest_id}`, `PATCH /api/transactions/{transaction_id}` — Demo order workflow (instant Buy Now or interest acceptance) with stock deduction & cancellation restore
- `GET /api/ai/status` & `POST /api/ai/parse-listing` — Optional Gemini AI multimodal parsing

---

## Development Roadmap

- **Phase 1 (Done):** Project requirements, beginner-friendly architecture, folder structure, starter backend health endpoint, mobile-first HTML/CSS/JS shell, and i18n skeleton (`en`, `hi`, `te`).
- **Phase 2 (Done):** Database setup (SQLite), Pydantic schemas, and basic CRUD API routes + mobile UI for farmer listings (in clear demo/test mode).
- **Phase 3 (Done):** Browser-based voice input prototype (Web Speech API for English, Hindi, and Telugu), transcript-to-form parsing, and manual text/form fallback.
- **Phase 4 (Done):** Buyer discovery filters (search, language, max price), accessibility enhancements (skip link, focus rings, Read-Aloud via SpeechSynthesis), and automated tests (`unittest` + `pytest`).
- **Gemini AI Integration (Done):** Multimodal **Smart Listing Assistant** (`google-genai` Interactions API + `gemini-4-hydrogen` structured outputs) supporting natural multilingual speech/audio clips, Indian unit conversion (quintals/tonnes to kg), and optional crop photo analysis with automatic local fallback.
- **Phase 5 (Done):** Edit existing listings (`PUT /api/listings/{id}`), relational `buyer_interests` SQLite table with `ON DELETE CASCADE`, and expandable Demo Buyer Interest inquiry drawers in the mobile UI.
- **Phase 6 (Done):** Sunlit Harvest mobile-first UI with sticky 4-tab navigation (`Market`, `Mandi Prices`, `Profiles`, `Orders`), Local Farmers & Buyers profiles, Mandi Reference Price board with live listing price comparison (`Ref Modal`), instant **Buy Now (Demo)** & interest-acceptance order workflows (`accepted` → `completed` / `cancelled`) with SQLite stock tracking (`SOLD OUT`), and cloud deployment configs (`Procfile`, `render.yaml`).
