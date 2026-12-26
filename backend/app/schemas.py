"""
VoiceFarm — Pydantic Schemas (Phase 6)

Pydantic models define the exact shape and validation rules for API
request bodies (input) and responses (output).
"""

from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator

SupportedLanguage = Literal["en", "hi", "te"]
InputMode = Literal["voice", "manual"]
TransactionStatus = Literal["accepted", "completed", "cancelled"]


class ListingBase(BaseModel):
    """Shared validation fields for creating or updating a crop listing."""

    crop_name: str = Field(..., min_length=1, max_length=80, description="Crop name")
    quantity_kg: float = Field(..., gt=0, description="Quantity in kilograms (must be > 0)")
    price_inr_per_kg: float = Field(
        ..., ge=0, description="Expected price in INR per kg (0 allowed for demo placeholders)"
    )
    seller_label: str = Field(..., min_length=1, max_length=80, description="Farmer or demo label")
    location_label: str = Field(..., min_length=1, max_length=80, description="Village or district label")
    language: SupportedLanguage = Field(default="en", description="Listing language code")
    input_mode: InputMode = Field(default="manual", description="Whether created via voice or manual input")
    farmer_id: Optional[int] = Field(default=None, description="Optional linked local farmer profile ID")
    is_demo: bool = Field(default=True, description="Marks whether this entry is demo/test data")


class ListingCreate(ListingBase):
    """Schema for creating a new crop listing (Demo / Test mode)."""


class ListingUpdate(ListingBase):
    """Schema for updating an existing crop listing via PUT."""


class ListingResponse(BaseModel):
    """Schema returned by the API when reading a listing from SQLite."""

    id: int
    crop_name: str
    quantity_kg: float
    price_inr_per_kg: float
    seller_label: str
    location_label: str
    language: str
    input_mode: str
    farmer_id: Optional[int] = None
    is_demo: bool
    interest_count: int = 0
    created_at: str


class BuyerInterestCreate(BaseModel):
    """Schema for submitting a clearly labeled DEMO buyer interest preview."""

    buyer_id: Optional[int] = Field(default=None, description="Optional linked local buyer profile ID")
    buyer_label: str = Field(..., min_length=1, max_length=80, description="Demo buyer label")
    offered_price_inr_per_kg: float = Field(..., ge=0, description="Demo offered price in INR per kg")
    quantity_kg: float = Field(..., gt=0, description="Requested quantity in kg (must be > 0)")
    note: str = Field(default="", max_length=200, description="Optional short note")
    is_demo: bool = Field(default=True, description="Marks whether this entry is demo/test data")


class BuyerInterestResponse(BaseModel):
    """Schema returned by the API for a demo buyer interest entry."""

    id: int
    listing_id: int
    buyer_id: Optional[int] = None
    buyer_label: str
    offered_price_inr_per_kg: float
    quantity_kg: float
    note: str
    status: str = "pending"
    is_demo: bool
    created_at: str


class ProfileCreate(BaseModel):
    """Schema for creating a local Farmer or Buyer profile (Demo / Test mode)."""

    name: str = Field(..., min_length=1, max_length=80)
    location_label: str = Field(..., min_length=1, max_length=80)
    preferred_language: SupportedLanguage = Field(default="en")
    is_demo: bool = Field(default=True)


class ProfileResponse(BaseModel):
    """Schema returned for a local Farmer or Buyer profile."""

    id: int
    name: str
    location_label: str
    preferred_language: str
    is_demo: bool
    created_at: str


class MandiPriceCreate(BaseModel):
    """Schema for adding a local/demo reference mandi price entry."""

    crop_name: str = Field(..., min_length=1, max_length=80)
    market_label: str = Field(..., min_length=1, max_length=80)
    min_price_inr_per_kg: float = Field(..., ge=0)
    modal_price_inr_per_kg: float = Field(..., ge=0)
    max_price_inr_per_kg: float = Field(..., ge=0)
    unit_note: str = Field(default="per kg (demo)", max_length=40)
    is_demo: bool = Field(default=True)

    @model_validator(mode="after")
    def validate_price_range(self) -> "MandiPriceCreate":
        if not (
            self.min_price_inr_per_kg
            <= self.modal_price_inr_per_kg
            <= self.max_price_inr_per_kg
        ):
            raise ValueError("Prices must satisfy min <= modal <= max.")
        return self


class MandiPriceResponse(BaseModel):
    """Schema returned for a local/demo reference mandi price entry."""

    id: int
    crop_name: str
    market_label: str
    min_price_inr_per_kg: float
    modal_price_inr_per_kg: float
    max_price_inr_per_kg: float
    unit_note: str
    is_demo: bool
    recorded_at: str


class TransactionStatusUpdate(BaseModel):
    """Schema for updating the status of a local demo transaction."""

    status: TransactionStatus


class DirectOrderCreate(BaseModel):
    """Schema for placing an instant demo order at the listing's posted price."""

    buyer_id: Optional[int] = Field(default=None, description="Optional linked local buyer profile ID")
    buyer_label: str = Field(..., min_length=1, max_length=80, description="Demo buyer label")
    quantity_kg: float = Field(..., gt=0, description="Quantity in kg (must be > 0)")
    is_demo: bool = Field(default=True, description="Marks whether this entry is demo/test data")


class TransactionResponse(BaseModel):
    """Schema returned for a local demo transaction record."""

    id: int
    listing_id: int
    interest_id: Optional[int] = None
    farmer_label: str
    buyer_label: str
    crop_name: str
    quantity_kg: float
    agreed_price_inr_per_kg: float
    total_inr: float
    status: str
    is_demo: bool
    created_at: str


class GeminiStatusResponse(BaseModel):
    """Status of the optional Gemini Smart Listing Assistant."""

    configured: bool
    sdk_installed: bool
    model: str


class ParsedListingExtraction(BaseModel):
    """Structured output schema used for Gemini Interactions API extraction."""

    crop_name: Optional[str] = None
    quantity_kg: Optional[float] = None
    price_inr_per_kg: Optional[float] = None
    seller_label: Optional[str] = None
    location_label: Optional[str] = None
    detected_language: Optional[SupportedLanguage] = None
    transcript: Optional[str] = None
    assistant_note: str = Field(default="Extracted listing details with Gemini AI.")


class AIParseListingResponse(ParsedListingExtraction):
    """API response returned by POST /api/ai/parse-listing."""

    source: str = "gemini"
    model: str
