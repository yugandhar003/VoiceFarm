// VoiceFarm — Phase 6 Frontend Entry Point
// Connects i18n, Web Speech API + Gemini Audio/Photo Smart Listing Assistant,
// manual fallback, Farmers/Buyers profiles, Mandi Reference Prices, Listings CRUD,
// Demo Buyer Interests, Demo Transactions, discovery filters, and read-aloud.

import { createVoiceRecognizer, isSpeechSupported } from "/js/voiceController.js";
import { parseVoiceTranscript, SPEECH_LOCALES } from "/js/voiceParser.js";

const languageSelect = document.getElementById("language-select");
const checkHealthBtn = document.getElementById("check-health-btn");
const healthStatusEl = document.getElementById("health-status");
const listingFormSection = document.getElementById("listing-form-section");
const formHeadingEl = document.getElementById("form-heading");
const listingForm = document.getElementById("listing-form");
const saveListingBtn = document.getElementById("save-listing-btn");
const cancelEditBtn = document.getElementById("cancel-edit-btn");
const formFeedbackEl = document.getElementById("form-feedback");
const listingsContainer = document.getElementById("listings-container");
const addDemoBtn = document.getElementById("add-demo-btn");

const filterForm = document.getElementById("filter-form");
const filterSearchEl = document.getElementById("filter-search");
const filterLanguageEl = document.getElementById("filter-language");
const filterMaxPriceEl = document.getElementById("filter-max-price");
const filterInputModeEl = document.getElementById("filter-input-mode");
const clearFiltersBtn = document.getElementById("clear-filters-btn");
const resultsCountEl = document.getElementById("results-count");
const marketOrderToastEl = document.getElementById("market-order-toast");

const voiceBtn = document.getElementById("voice-btn");
const aiRecordBtn = document.getElementById("ai-record-btn");
const aiStatusBadge = document.getElementById("ai-status-badge");
const voiceStatusEl = document.getElementById("voice-status");
const voiceTranscriptEl = document.getElementById("voice-transcript");
const cropPhotoInput = document.getElementById("crop-photo-input");
const cropPhotoPreviewWrap = document.getElementById("crop-photo-preview-wrap");
const cropPhotoPreview = document.getElementById("crop-photo-preview");
const clearPhotoBtn = document.getElementById("clear-photo-btn");
const parseTextBtn = document.getElementById("parse-text-btn");
const voiceParseFeedbackEl = document.getElementById("voice-parse-feedback");

const cropInput = document.getElementById("crop-name");
const quantityInput = document.getElementById("quantity-kg");
const priceInput = document.getElementById("price-inr");
const sellerInput = document.getElementById("seller-label");
const locationInput = document.getElementById("location-label");
const farmerProfileSelect = document.getElementById("farmer-profile-select");

const tabButtons = document.querySelectorAll(".tab-btn");
const tabPanels = {
  market: document.getElementById("panel-market"),
  mandi: document.getElementById("panel-mandi"),
  profiles: document.getElementById("panel-profiles"),
  transactions: document.getElementById("panel-transactions"),
};

const mandiForm = document.getElementById("mandi-form");
const mandiSearchEl = document.getElementById("mandi-search");
const mandiFeedbackEl = document.getElementById("mandi-feedback");
const mandiContainer = document.getElementById("mandi-container");

const farmerForm = document.getElementById("farmer-form");
const farmerFeedbackEl = document.getElementById("farmer-feedback");
const farmersContainer = document.getElementById("farmers-container");

const buyerForm = document.getElementById("buyer-form");
const buyerFeedbackEl = document.getElementById("buyer-feedback");
const buyersContainer = document.getElementById("buyers-container");

const txStatusFilterEl = document.getElementById("tx-status-filter");
const txSummaryEl = document.getElementById("tx-summary");
const transactionsContainer = document.getElementById("transactions-container");

let currentLang = "en";
let currentTranslations = {};
let lastInputMode = "manual";
let hadVoiceError = false;
let editingListingId = null;
let farmersCache = [];
let buyersCache = [];
let mandiPricesCache = [];
let transactionsCache = [];

let aiStatus = {
  configured: false,
  sdk_installed: false,
  model: "gemini-4-hydrogen",
};
let isAnalyzing = false;
let mediaRecorder = null;
let recordedAudioChunks = [];
let recordedAudioStream = null;
let selectedPhotoFile = null;
let selectedPhotoObjectUrl = null;

function t(key, fallback) {
  return currentTranslations[key] || fallback;
}

/**
 * Uses the browser's built-in SpeechSynthesis API (free, no API key)
 * to read a listing card aloud for accessibility.
 */
function speakListing(item) {
  if (!("speechSynthesis" in window)) {
    return;
  }

  window.speechSynthesis.cancel();
  const template = t(
    "speech_listing_template",
    "{crop}, {qty} kg, {price} rupees per kg, {location}"
  );
  const text = template
    .replace("{crop}", item.crop_name)
    .replace("{qty}", String(item.quantity_kg))
    .replace("{price}", String(item.price_inr_per_kg))
    .replace("{location}", item.location_label);

  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = SPEECH_LOCALES[currentLang] || "en-IN";
  window.speechSynthesis.speak(utterance);
}

/**
 * Applies parsed values into the listing form so the user can review/edit before saving.
 */
function applyParsedTranscript(rawText, mode) {
  const parsed = parseVoiceTranscript(rawText);
  const updatedFields = [];

  if (parsed.crop_name) {
    cropInput.value = parsed.crop_name;
    updatedFields.push(t("label_crop", "Crop"));
  }
  if (parsed.quantity_kg !== null) {
    quantityInput.value = parsed.quantity_kg;
    updatedFields.push(t("label_quantity", "Quantity"));
  }
  if (parsed.price_inr_per_kg !== null) {
    priceInput.value = parsed.price_inr_per_kg;
    updatedFields.push(t("label_price", "Price"));
  }

  if (updatedFields.length > 0) {
    lastInputMode = mode;
    voiceParseFeedbackEl.textContent = `${t("voice_filled_prefix", "Filled from text:")} ${updatedFields.join(", ")}`;
  } else {
    voiceParseFeedbackEl.textContent = t(
      "voice_parse_none",
      "Could not detect crop, quantity, or price. Please enter fields manually below."
    );
  }
}

/**
 * Applies structured extraction returned by Gemini AI into the listing form.
 */
function applyGeminiExtraction(data, mode) {
  if (data.transcript && !voiceTranscriptEl.value.trim()) {
    voiceTranscriptEl.value = data.transcript;
  } else if (mode === "voice" && data.transcript) {
    voiceTranscriptEl.value = data.transcript;
  }

  let hasAnyField = false;
  if (data.crop_name) {
    cropInput.value = data.crop_name;
    hasAnyField = true;
  }
  if (data.quantity_kg !== null && data.quantity_kg !== undefined) {
    quantityInput.value = data.quantity_kg;
    hasAnyField = true;
  }
  if (data.price_inr_per_kg !== null && data.price_inr_per_kg !== undefined) {
    priceInput.value = data.price_inr_per_kg;
    hasAnyField = true;
  }
  if (data.seller_label) {
    sellerInput.value = data.seller_label;
    hasAnyField = true;
  }
  if (data.location_label) {
    locationInput.value = data.location_label;
    hasAnyField = true;
  }

  if (hasAnyField) {
    lastInputMode = mode;
  }

  voiceParseFeedbackEl.textContent =
    data.assistant_note ||
    t("voice_parse_none", "Could not detect crop, quantity, or price. Please enter fields manually below.");
}

function isAudioCaptureSupported() {
  return Boolean(
    navigator.mediaDevices &&
      typeof navigator.mediaDevices.getUserMedia === "function" &&
      typeof MediaRecorder !== "undefined"
  );
}

function pickSupportedAudioMimeType() {
  if (typeof MediaRecorder === "undefined" || typeof MediaRecorder.isTypeSupported !== "function") {
    return "";
  }
  const candidates = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/ogg;codecs=opus",
    "audio/ogg",
    "audio/mp4",
  ];
  return candidates.find((type) => MediaRecorder.isTypeSupported(type)) || "";
}

function extensionForAudioMime(mimeType) {
  const base = (mimeType || "").split(";")[0].toLowerCase();
  if (base === "audio/ogg") return "ogg";
  if (base === "audio/mp4" || base === "audio/m4a") return "m4a";
  if (base === "audio/wav") return "wav";
  return "webm";
}

function updateAICapabilityUI() {
  if (aiStatus.configured) {
    aiStatusBadge.textContent = `${t("ai_status_ready", "Gemini AI Ready")} (${aiStatus.model})`;
    aiStatusBadge.classList.add("is-ready");
    aiStatusBadge.classList.remove("is-local");
  } else {
    aiStatusBadge.textContent = t("ai_status_local", "Local Parser Mode");
    aiStatusBadge.classList.add("is-local");
    aiStatusBadge.classList.remove("is-ready");
  }

  if (!isAudioCaptureSupported()) {
    aiRecordBtn.disabled = true;
    aiRecordBtn.textContent = t("ai_record_unsupported", "Audio recording unavailable in this browser");
    return;
  }

  if (!aiStatus.configured) {
    aiRecordBtn.disabled = true;
    aiRecordBtn.textContent = t("ai_record_needs_key", "Record Audio (Needs GEMINI_API_KEY)");
    return;
  }

  aiRecordBtn.disabled = isAnalyzing;
  const isRecording = Boolean(mediaRecorder && mediaRecorder.state === "recording");
  aiRecordBtn.classList.toggle("is-recording", isRecording);
  aiRecordBtn.textContent = isRecording
    ? t("btn_ai_stop_record", "Recording... Tap to Analyze")
    : t("btn_ai_record", "Record Audio (Gemini AI)");
}

async function loadAIStatus() {
  try {
    const response = await fetch("/api/ai/status");
    if (response.ok) {
      aiStatus = await response.json();
    }
  } catch (error) {
    console.warn("Could not check Gemini AI status:", error);
  } finally {
    updateAICapabilityUI();
  }
}

function clearSelectedPhoto() {
  selectedPhotoFile = null;
  cropPhotoInput.value = "";
  if (selectedPhotoObjectUrl) {
    URL.revokeObjectURL(selectedPhotoObjectUrl);
    selectedPhotoObjectUrl = null;
  }
  cropPhotoPreview.removeAttribute("src");
  cropPhotoPreviewWrap.hidden = true;
}

async function analyzeWithGemini({ text = "", audioBlob = null, audioFilename = "recording.webm", imageFile = null, inputMode = "manual" }) {
  if (isAnalyzing) {
    return;
  }

  isAnalyzing = true;
  parseTextBtn.disabled = true;
  updateAICapabilityUI();
  voiceParseFeedbackEl.textContent = t("ai_analyzing", "Analyzing with Gemini AI...");

  try {
    const formData = new FormData();
    formData.append("ui_language", currentLang);
    if (text && text.trim()) {
      formData.append("text", text.trim());
    }
    if (audioBlob) {
      formData.append("audio", audioBlob, audioFilename);
    }
    if (imageFile) {
      formData.append("image", imageFile, imageFile.name || "crop.jpg");
    }

    const response = await fetch("/api/ai/parse-listing", {
      method: "POST",
      body: formData,
    });

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    const data = await response.json();
    applyGeminiExtraction(data, inputMode);
  } catch (error) {
    console.warn("Gemini parsing failed, checking fallback:", error);
    if (text && text.trim()) {
      applyParsedTranscript(text, inputMode);
      voiceParseFeedbackEl.textContent = `${t("ai_fallback_used", "Gemini AI unavailable — used local text parser.")} ${voiceParseFeedbackEl.textContent}`;
    } else {
      voiceParseFeedbackEl.textContent = t(
        "voice_parse_none",
        "Could not detect crop, quantity, or price. Please enter fields manually below."
      );
    }
  } finally {
    isAnalyzing = false;
    parseTextBtn.disabled = false;
    updateAICapabilityUI();
  }
}

function stopMediaStreamTracks() {
  if (recordedAudioStream) {
    recordedAudioStream.getTracks().forEach((track) => track.stop());
    recordedAudioStream = null;
  }
}

async function toggleAudioRecording() {
  if (!isAudioCaptureSupported() || !aiStatus.configured) {
    return;
  }

  if (mediaRecorder && mediaRecorder.state === "recording") {
    mediaRecorder.stop();
    return;
  }

  voiceParseFeedbackEl.textContent = "";
  try {
    recordedAudioStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const chosenMime = pickSupportedAudioMimeType();
    mediaRecorder = chosenMime
      ? new MediaRecorder(recordedAudioStream, { mimeType: chosenMime })
      : new MediaRecorder(recordedAudioStream);
    recordedAudioChunks = [];

    mediaRecorder.ondataavailable = (event) => {
      if (event.data && event.data.size > 0) {
        recordedAudioChunks.push(event.data);
      }
    };

    mediaRecorder.onerror = () => {
      stopMediaStreamTracks();
      mediaRecorder = null;
      updateAICapabilityUI();
      voiceStatusEl.textContent = t(
        "ai_mic_error",
        "Could not access microphone for recording. Check permissions."
      );
    };

    mediaRecorder.onstop = async () => {
      const activeMime = mediaRecorder?.mimeType || chosenMime || "audio/webm";
      const audioBlob = new Blob(recordedAudioChunks, { type: activeMime });
      recordedAudioChunks = [];
      mediaRecorder = null;
      stopMediaStreamTracks();
      updateAICapabilityUI();

      if (audioBlob.size > 0) {
        await analyzeWithGemini({
          text: voiceTranscriptEl.value.trim(),
          audioBlob,
          audioFilename: `voice.${extensionForAudioMime(activeMime)}`,
          imageFile: selectedPhotoFile,
          inputMode: "voice",
        });
      }
    };

    mediaRecorder.start();
    updateAICapabilityUI();
  } catch (error) {
    console.error("Audio recording failed:", error);
    stopMediaStreamTracks();
    mediaRecorder = null;
    updateAICapabilityUI();
    voiceStatusEl.textContent = t(
      "ai_mic_error",
      "Could not access microphone for recording. Check permissions."
    );
  }
}

const recognizer = createVoiceRecognizer({
  onStart(localeTag) {
    hadVoiceError = false;
    voiceBtn.classList.add("is-listening");
    voiceBtn.textContent = t("btn_stop_speaking", "Listening... Tap to Stop");
    voiceStatusEl.textContent = `${t("voice_listening", "Listening")} (${localeTag})`;
  },
  onResult(transcript, isFinal) {
    voiceTranscriptEl.value = transcript;
    if (isFinal) {
      if (aiStatus.configured) {
        analyzeWithGemini({
          text: transcript,
          imageFile: selectedPhotoFile,
          inputMode: "voice",
        });
      } else {
        applyParsedTranscript(transcript, "voice");
      }
    }
  },
  onError(errorCode) {
    hadVoiceError = true;
    voiceBtn.classList.remove("is-listening");
    voiceBtn.textContent = t("btn_tap_speak", "Tap to Speak");

    if (errorCode === "not-allowed" || errorCode === "service-not-allowed") {
      voiceStatusEl.textContent = t(
        "voice_err_permission",
        "Microphone permission blocked. Use the manual text fallback below."
      );
    } else if (errorCode === "no-speech") {
      voiceStatusEl.textContent = t(
        "voice_err_no_speech",
        "No speech detected. Try again or type in the manual fallback box."
      );
    } else {
      voiceStatusEl.textContent = t(
        "voice_err_generic",
        "Voice recognition unavailable right now. Use the manual fallback below."
      );
    }
  },
  onEnd() {
    voiceBtn.classList.remove("is-listening");
    voiceBtn.textContent = t("btn_tap_speak", "Tap to Speak");
    if (isSpeechSupported() && !hadVoiceError) {
      voiceStatusEl.textContent = t("voice_ready", "Ready — tap to speak in the selected language");
    }
  },
});

function updateVoiceCapabilityUI() {
  if (!isSpeechSupported()) {
    voiceBtn.disabled = true;
    voiceBtn.textContent = t("voice_unsupported_btn", "Mic Not Supported in This Browser");
    voiceStatusEl.textContent = t(
      "voice_unsupported_msg",
      "Speech recognition is not supported in this browser. Type your phrase below or fill the form directly."
    );
    return;
  }

  voiceBtn.disabled = false;
  voiceBtn.textContent = recognizer.listening
    ? t("btn_stop_speaking", "Listening... Tap to Stop")
    : t("btn_tap_speak", "Tap to Speak");
  voiceStatusEl.textContent = t("voice_ready", "Ready — tap to speak in the selected language");
}

async function loadLanguage(langCode) {
  try {
    const response = await fetch(`/locales/${langCode}.json`);
    if (!response.ok) {
      throw new Error(`Could not load locale: ${langCode}`);
    }

    currentLang = langCode;
    currentTranslations = await response.json();
    document.documentElement.lang = langCode;

    document.querySelectorAll("[data-i18n]").forEach((element) => {
      const key = element.getAttribute("data-i18n");
      if (currentTranslations[key]) {
        element.textContent = currentTranslations[key];
      }
    });

    document.querySelectorAll("[data-i18n-placeholder]").forEach((element) => {
      const key = element.getAttribute("data-i18n-placeholder");
      if (currentTranslations[key]) {
        element.setAttribute("placeholder", currentTranslations[key]);
      }
    });

    updateVoiceCapabilityUI();
    updateAICapabilityUI();
    syncEditModeText();
    await Promise.all([
      loadProfiles(),
      loadMandiPrices(),
      loadTransactions(),
    ]);
    await loadListings();
  } catch (error) {
    console.error("Language load failed:", error);
  }
}

function buildListingsUrl() {
  const params = new URLSearchParams();

  const search = filterSearchEl.value.trim();
  const lang = filterLanguageEl.value;
  const maxPrice = filterMaxPriceEl.value.trim();
  const inputMode = filterInputModeEl.value;

  if (search) {
    params.set("search", search);
  }
  if (lang) {
    params.set("language", lang);
  }
  if (maxPrice !== "") {
    params.set("max_price", maxPrice);
  }
  if (inputMode) {
    params.set("input_mode", inputMode);
  }

  const query = params.toString();
  return query ? `/api/listings?${query}` : "/api/listings";
}

function renderListings(items) {
  listingsContainer.replaceChildren();
  const count = items ? items.length : 0;
  resultsCountEl.textContent = `${t("results_showing", "Showing")} ${count}`;

  if (!items || count === 0) {
    const emptyMsg = document.createElement("p");
    emptyMsg.className = "status-text";
    emptyMsg.textContent = t("listings_empty", "No matching listings found.");
    listingsContainer.appendChild(emptyMsg);
    return;
  }

  const canSpeak = "speechSynthesis" in window;

  items.forEach((item) => {
    const card = document.createElement("article");
    card.className = "listing-item";

    const topRow = document.createElement("div");
    topRow.className = "listing-top";

    const title = document.createElement("span");
    title.className = "listing-crop";
    title.textContent = item.crop_name;
    topRow.appendChild(title);

    const badges = document.createElement("div");
    badges.className = "listing-badges";

    const modeBadge = document.createElement("span");
    modeBadge.className = "mode-pill";
    modeBadge.textContent =
      item.input_mode === "voice"
        ? t("badge_voice", "VOICE")
        : t("badge_manual", "MANUAL");
    badges.appendChild(modeBadge);

    const langBadge = document.createElement("span");
    langBadge.className = "lang-pill";
    langBadge.textContent = (item.language || "en").toUpperCase();
    badges.appendChild(langBadge);

    if (Number(item.quantity_kg) <= 0) {
      const soldOutBadge = document.createElement("span");
      soldOutBadge.className = "sold-out-pill";
      soldOutBadge.textContent = t("badge_sold_out", "SOLD OUT");
      badges.appendChild(soldOutBadge);
    }

    if (item.is_demo) {
      const demoBadge = document.createElement("span");
      demoBadge.className = "demo-pill";
      demoBadge.textContent = t("badge_demo", "DEMO");
      badges.appendChild(demoBadge);
    }

    topRow.appendChild(badges);

    const qtyPrice = document.createElement("div");
    qtyPrice.className = "stat-chip-row";

    const qtyChip = document.createElement("span");
    qtyChip.className = "stat-chip";
    qtyChip.textContent = `${item.quantity_kg} kg`;

    const priceChip = document.createElement("span");
    priceChip.className = "stat-chip is-price";
    priceChip.textContent = `₹${item.price_inr_per_kg}/kg`;

    qtyPrice.appendChild(qtyChip);
    qtyPrice.appendChild(priceChip);

    const refMatch = mandiPricesCache.find(
      (m) => m.crop_name.trim().toLowerCase() === item.crop_name.trim().toLowerCase()
    );
    if (refMatch) {
      const diff = Number((item.price_inr_per_kg - refMatch.modal_price_inr_per_kg).toFixed(2));
      const diffText = diff > 0 ? `+₹${diff}` : diff < 0 ? `-₹${Math.abs(diff)}` : "=";
      const refChip = document.createElement("span");
      refChip.className = "stat-chip";
      refChip.textContent = `${t("mandi_ref_chip", "Ref Modal:")} ₹${refMatch.modal_price_inr_per_kg} (${diffText})`;
      qtyPrice.appendChild(refChip);
    }

    const sellerLocation = document.createElement("p");
    sellerLocation.className = "listing-meta";
    sellerLocation.textContent = `${item.seller_label} — ${item.location_label}`;

    const actions = document.createElement("div");
    actions.className = "listing-actions";

    if (canSpeak) {
      const listenBtn = document.createElement("button");
      listenBtn.type = "button";
      listenBtn.className = "btn-listen";
      listenBtn.textContent = t("btn_listen", "Listen");
      listenBtn.setAttribute("aria-label", `${t("btn_listen", "Listen")}: ${item.crop_name}`);
      listenBtn.addEventListener("click", () => speakListing(item));
      actions.appendChild(listenBtn);
    }

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "btn-edit";
    editBtn.textContent = t("btn_edit", "Edit");
    editBtn.setAttribute("aria-label", `${t("btn_edit", "Edit")}: ${item.crop_name}`);
    editBtn.addEventListener("click", () => startEditingListing(item));
    actions.appendChild(editBtn);

    let currentInterestCount = Number(item.interest_count || 0);
    const hasStock = Number(item.quantity_kg) > 0;

    let buyBtn = null;
    const buyDrawerEl = document.createElement("div");
    buyDrawerEl.className = "interest-drawer";
    buyDrawerEl.hidden = true;

    if (hasStock) {
      buyBtn = document.createElement("button");
      buyBtn.type = "button";
      buyBtn.className = "btn-accept";
      buyBtn.textContent = t("btn_buy_now", "Buy Now (Demo)");
      buyBtn.setAttribute("aria-expanded", "false");
      actions.appendChild(buyBtn);
    }

    const interestBtn = document.createElement("button");
    interestBtn.type = "button";
    interestBtn.className = "btn-interest";
    const syncInterestButtonLabel = (isOpen) => {
      interestBtn.textContent = isOpen
        ? t("btn_hide_interests", "Hide Interests")
        : `${t("btn_interests", "Demo Interests")} (${currentInterestCount})`;
    };
    syncInterestButtonLabel(false);
    interestBtn.setAttribute("aria-expanded", "false");
    actions.appendChild(interestBtn);

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.className = "btn-delete";
    deleteBtn.textContent = t("btn_delete", "Delete");
    deleteBtn.setAttribute("aria-label", `${t("btn_delete", "Delete")}: ${item.crop_name}`);
    deleteBtn.addEventListener("click", () => deleteListing(item.id));
    actions.appendChild(deleteBtn);

    const drawerEl = document.createElement("div");
    drawerEl.className = "interest-drawer";
    drawerEl.hidden = true;

    if (buyBtn) {
      buyBtn.addEventListener("click", () => {
        const opening = buyDrawerEl.hidden;
        if (opening && !drawerEl.hidden) {
          drawerEl.hidden = true;
          interestBtn.setAttribute("aria-expanded", "false");
          syncInterestButtonLabel(false);
        }
        buyDrawerEl.hidden = !opening;
        buyBtn.setAttribute("aria-expanded", String(opening));
        buyBtn.textContent = opening
          ? t("btn_hide_buy", "Hide Order Form")
          : t("btn_buy_now", "Buy Now (Demo)");
        if (opening) {
          renderDirectBuyDrawer(item, buyDrawerEl);
        }
      });
    }

    interestBtn.addEventListener("click", async () => {
      const opening = drawerEl.hidden;
      if (opening && !buyDrawerEl.hidden && buyBtn) {
        buyDrawerEl.hidden = true;
        buyBtn.setAttribute("aria-expanded", "false");
        buyBtn.textContent = t("btn_buy_now", "Buy Now (Demo)");
      }
      drawerEl.hidden = !opening;
      interestBtn.setAttribute("aria-expanded", String(opening));
      syncInterestButtonLabel(opening);
      if (opening) {
        await loadAndRenderInterests(item.id, drawerEl, (newCount) => {
          currentInterestCount = newCount;
        });
      }
    });

    card.appendChild(topRow);
    card.appendChild(qtyPrice);
    card.appendChild(sellerLocation);
    card.appendChild(actions);
    card.appendChild(buyDrawerEl);
    card.appendChild(drawerEl);

    listingsContainer.appendChild(card);
  });
}

function syncEditModeText() {
  if (editingListingId !== null) {
    formHeadingEl.textContent = t("form_heading_edit", "Edit Crop Listing (Demo)");
    saveListingBtn.textContent = t("btn_update_listing", "Update Demo Listing");
    cancelEditBtn.hidden = false;
  } else {
    formHeadingEl.textContent = t("form_heading", "Add Crop Listing (Demo)");
    saveListingBtn.textContent = t("btn_save_listing", "Save Demo Listing");
    cancelEditBtn.hidden = true;
  }
}

function startEditingListing(item) {
  editingListingId = item.id;
  farmerProfileSelect.value = item.farmer_id ? String(item.farmer_id) : "";
  cropInput.value = item.crop_name;
  quantityInput.value = item.quantity_kg;
  priceInput.value = item.price_inr_per_kg;
  sellerInput.value = item.seller_label;
  locationInput.value = item.location_label;
  lastInputMode = item.input_mode || "manual";
  formFeedbackEl.textContent = "";
  syncEditModeText();
  listingFormSection.scrollIntoView({ behavior: "smooth", block: "start" });
}

function exitEditMode() {
  editingListingId = null;
  listingForm.reset();
  farmerProfileSelect.value = "";
  voiceTranscriptEl.value = "";
  voiceParseFeedbackEl.textContent = "";
  clearSelectedPhoto();
  lastInputMode = "manual";
  syncEditModeText();
}

function buildBuyerSelectAndInput() {
  const buyerSelect = document.createElement("select");
  buyerSelect.setAttribute("aria-label", t("label_select_buyer", "Select Buyer Profile (Optional)"));
  const defaultBuyerOpt = document.createElement("option");
  defaultBuyerOpt.value = "";
  defaultBuyerOpt.textContent = t("label_select_buyer", "Select Buyer Profile (Optional)");
  buyerSelect.appendChild(defaultBuyerOpt);

  buyersCache.forEach((buyer) => {
    const opt = document.createElement("option");
    opt.value = String(buyer.id);
    opt.textContent = `${buyer.name} (${buyer.location_label})`;
    buyerSelect.appendChild(opt);
  });

  const buyerInput = document.createElement("input");
  buyerInput.type = "text";
  buyerInput.required = true;
  buyerInput.maxLength = 80;
  buyerInput.placeholder = t("interest_buyer_placeholder", "[DEMO] Sample Buyer");

  buyerSelect.addEventListener("change", () => {
    const chosen = buyersCache.find((b) => String(b.id) === buyerSelect.value);
    if (chosen) {
      buyerInput.value = chosen.name;
    }
  });

  return { buyerSelect, buyerInput };
}

function renderDirectBuyDrawer(item, drawerEl) {
  drawerEl.replaceChildren();

  const notice = document.createElement("p");
  notice.className = "interest-notice";
  notice.textContent = `${t("buy_demo_notice", "DEMO INSTANT ORDER — Uses the listed price (no real payment).")} (₹${item.price_inr_per_kg}/kg)`;
  drawerEl.appendChild(notice);

  const form = document.createElement("form");
  form.className = "interest-form";

  const { buyerSelect, buyerInput } = buildBuyerSelectAndInput();

  const qtyInput = document.createElement("input");
  qtyInput.type = "number";
  qtyInput.min = "0.1";
  qtyInput.max = String(item.quantity_kg);
  qtyInput.step = "0.1";
  qtyInput.required = true;
  qtyInput.value = String(item.quantity_kg);
  qtyInput.placeholder = t("interest_qty_placeholder", "Qty (kg)");

  const totalPreview = document.createElement("p");
  totalPreview.className = "results-count";
  const updatePreview = () => {
    const qty = Number(qtyInput.value || 0);
    const total = (qty * Number(item.price_inr_per_kg || 0)).toFixed(2);
    totalPreview.textContent = `${t("tx_total_value", "Total value:")} ₹${total}`;
  };
  updatePreview();
  qtyInput.addEventListener("input", updatePreview);

  const submitBtn = document.createElement("button");
  submitBtn.type = "submit";
  submitBtn.className = "btn btn-primary";
  submitBtn.textContent = t("btn_confirm_order", "Confirm Demo Order");

  const feedbackEl = document.createElement("p");
  feedbackEl.className = "status-text";

  form.appendChild(buyerSelect);
  form.appendChild(buyerInput);
  form.appendChild(qtyInput);
  form.appendChild(totalPreview);
  form.appendChild(submitBtn);
  form.appendChild(feedbackEl);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    feedbackEl.textContent = "";
    marketOrderToastEl.textContent = "";

    const payload = {
      buyer_id: buyerSelect.value ? Number(buyerSelect.value) : null,
      buyer_label: buyerInput.value.trim(),
      quantity_kg: Number(qtyInput.value),
      is_demo: true,
    };

    try {
      const res = await fetch(`/api/transactions/direct/${item.id}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }
      marketOrderToastEl.textContent = t(
        "buy_order_placed",
        "Demo order placed! View it on the Orders tab."
      );
      await Promise.all([loadListings(), loadTransactions()]);
    } catch (error) {
      console.error("Direct demo order failed:", error);
      feedbackEl.textContent = t(
        "buy_order_error",
        "Could not place order (check buyer name and stock)."
      );
    }
  });

  drawerEl.appendChild(form);
}

async function loadAndRenderInterests(listingId, drawerEl, onCountChange = null, statusMessage = "") {
  drawerEl.replaceChildren();

  const notice = document.createElement("p");
  notice.className = "interest-notice";
  notice.textContent = t(
    "interest_demo_notice",
    "DEMO INQUIRY PREVIEW — local test mode only, no real buyers or transactions."
  );
  drawerEl.appendChild(notice);

  const listWrap = document.createElement("div");
  listWrap.className = "interest-list";
  drawerEl.appendChild(listWrap);

  try {
    const response = await fetch(`/api/listings/${listingId}/interests`);
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    const interests = await response.json();
    onCountChange?.(interests.length);

    if (interests.length === 0) {
      const empty = document.createElement("p");
      empty.className = "status-text";
      empty.textContent = t("interest_empty", "No demo interests yet for this listing.");
      listWrap.appendChild(empty);
    } else {
      interests.forEach((interest) => {
        const row = document.createElement("div");
        row.className = "interest-row";

        const details = document.createElement("div");
        const headline = document.createElement("strong");
        headline.textContent = `${interest.buyer_label} — ₹${interest.offered_price_inr_per_kg}/kg (${interest.quantity_kg} kg)`;
        details.appendChild(headline);

        if (interest.status === "accepted") {
          const acceptedBadge = document.createElement("span");
          acceptedBadge.className = "tx-status-pill tx-status-accepted";
          acceptedBadge.style.marginLeft = "6px";
          acceptedBadge.textContent = t("interest_status_accepted", "ACCEPTED");
          details.appendChild(acceptedBadge);
        }

        if (interest.note) {
          const noteEl = document.createElement("p");
          noteEl.className = "listing-meta";
          noteEl.textContent = interest.note;
          details.appendChild(noteEl);
        }

        const rowActions = document.createElement("div");
        rowActions.className = "interest-row-actions";

        if (interest.status === "pending") {
          const acceptBtn = document.createElement("button");
          acceptBtn.type = "button";
          acceptBtn.className = "btn-accept";
          acceptBtn.textContent = t("btn_accept_interest", "Accept → Order");
          acceptBtn.addEventListener("click", async () => {
            const txRes = await fetch(`/api/transactions/from-interest/${interest.id}`, {
              method: "POST",
            });
            if (txRes.ok) {
              await loadListings();
              await loadTransactions();
            } else {
              await loadAndRenderInterests(
                listingId,
                drawerEl,
                onCountChange,
                t("tx_accept_error", "Could not accept interest (check remaining stock).")
              );
            }
          });
          rowActions.appendChild(acceptBtn);
        }

        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "btn-delete";
        delBtn.textContent = t("btn_delete", "Delete");
        delBtn.setAttribute("aria-label", `${t("btn_delete", "Delete")}: ${interest.buyer_label}`);
        delBtn.addEventListener("click", async () => {
          const delRes = await fetch(`/api/listings/interests/${interest.id}`, {
            method: "DELETE",
          });
          if (delRes.ok) {
            await loadAndRenderInterests(listingId, drawerEl, onCountChange);
          }
        });
        rowActions.appendChild(delBtn);

        row.appendChild(details);
        row.appendChild(rowActions);
        listWrap.appendChild(row);
      });
    }
  } catch (error) {
    console.error("Failed to load demo interests:", error);
  }

  const form = document.createElement("form");
  form.className = "interest-form";

  const { buyerSelect, buyerInput } = buildBuyerSelectAndInput();

  const rowInputs = document.createElement("div");
  rowInputs.className = "field-row";

  const offerInput = document.createElement("input");
  offerInput.type = "number";
  offerInput.min = "0";
  offerInput.step = "0.5";
  offerInput.required = true;
  offerInput.placeholder = t("interest_offer_placeholder", "Offer ₹/kg");

  const qtyInput = document.createElement("input");
  qtyInput.type = "number";
  qtyInput.min = "0.1";
  qtyInput.step = "0.1";
  qtyInput.required = true;
  qtyInput.placeholder = t("interest_qty_placeholder", "Qty (kg)");

  rowInputs.appendChild(offerInput);
  rowInputs.appendChild(qtyInput);

  const noteInput = document.createElement("input");
  noteInput.type = "text";
  noteInput.maxLength = 200;
  noteInput.placeholder = t("interest_note_placeholder", "Optional note (demo)");

  const submitBtn = document.createElement("button");
  submitBtn.type = "submit";
  submitBtn.className = "btn btn-secondary";
  submitBtn.textContent = t("btn_send_interest", "Send Demo Interest");

  const feedbackEl = document.createElement("p");
  feedbackEl.className = "status-text";
  feedbackEl.textContent = statusMessage;

  form.appendChild(buyerSelect);
  form.appendChild(buyerInput);
  form.appendChild(rowInputs);
  form.appendChild(noteInput);
  form.appendChild(submitBtn);
  form.appendChild(feedbackEl);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    feedbackEl.textContent = "";

    const payload = {
      buyer_id: buyerSelect.value ? Number(buyerSelect.value) : null,
      buyer_label: buyerInput.value.trim(),
      offered_price_inr_per_kg: Number(offerInput.value),
      quantity_kg: Number(qtyInput.value),
      note: noteInput.value.trim(),
      is_demo: true,
    };

    try {
      const res = await fetch(`/api/listings/${listingId}/interests`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }
      await loadAndRenderInterests(
        listingId,
        drawerEl,
        onCountChange,
        t("interest_saved", "Demo interest saved!")
      );
    } catch (error) {
      console.error("Failed to save demo interest:", error);
      feedbackEl.textContent = t("interest_error", "Could not save demo interest.");
    }
  });

  drawerEl.appendChild(form);
}

async function loadListings() {
  try {
    const response = await fetch(buildListingsUrl());
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    const items = await response.json();
    renderListings(items);
  } catch (error) {
    console.error("Failed to load listings:", error);
    listingsContainer.replaceChildren();
    const errEl = document.createElement("p");
    errEl.className = "status-text";
    errEl.textContent = t("listings_error", "Could not load listings from backend.");
    listingsContainer.appendChild(errEl);
  }
}

async function handleSaveListing(event) {
  event.preventDefault();
  formFeedbackEl.textContent = "";

  const payload = {
    crop_name: cropInput.value.trim(),
    quantity_kg: Number(quantityInput.value),
    price_inr_per_kg: Number(priceInput.value),
    seller_label: sellerInput.value.trim(),
    location_label: locationInput.value.trim(),
    language: currentLang,
    input_mode: lastInputMode,
    farmer_id: farmerProfileSelect.value ? Number(farmerProfileSelect.value) : null,
    is_demo: true,
  };

  const isEditing = editingListingId !== null;
  const url = isEditing ? `/api/listings/${editingListingId}` : "/api/listings";
  const method = isEditing ? "PUT" : "POST";

  try {
    const response = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    exitEditMode();
    formFeedbackEl.textContent = isEditing
      ? t("form_updated", "Demo listing updated in SQLite!")
      : t("form_saved", "Demo listing saved to SQLite!");
    await loadListings();
  } catch (error) {
    console.error("Failed to save listing:", error);
    formFeedbackEl.textContent = t("form_error", "Could not save listing. Check your inputs.");
  }
}

async function deleteListing(listingId) {
  try {
    const response = await fetch(`/api/listings/${listingId}`, {
      method: "DELETE",
    });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    if (editingListingId === listingId) {
      exitEditMode();
    }
    await loadListings();
  } catch (error) {
    console.error("Failed to delete listing:", error);
  }
}

async function handleAddDemoSample() {
  try {
    const response = await fetch("/api/listings/demo-sample", { method: "POST" });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    await loadListings();
  } catch (error) {
    console.error("Failed to add demo sample:", error);
  }
}

// --- Phase 6: Tabs, Farmer/Buyer Profiles, Mandi Reference Prices & Demo Transactions ---
function switchTab(tabName) {
  tabButtons.forEach((btn) => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  Object.entries(tabPanels).forEach(([name, panel]) => {
    panel.hidden = name !== tabName;
  });
}

function populateFarmerDropdown() {
  const prevValue = farmerProfileSelect.value;
  farmerProfileSelect.replaceChildren();
  const manualOpt = document.createElement("option");
  manualOpt.value = "";
  manualOpt.textContent = t("option_manual_entry", "-- Enter Manually --");
  farmerProfileSelect.appendChild(manualOpt);

  farmersCache.forEach((farmer) => {
    const opt = document.createElement("option");
    opt.value = String(farmer.id);
    opt.textContent = `${farmer.name} (${farmer.location_label})`;
    farmerProfileSelect.appendChild(opt);
  });
  farmerProfileSelect.value = prevValue;
}

function renderProfilesList(items, containerEl, endpointPrefix) {
  containerEl.replaceChildren();
  if (!items || items.length === 0) {
    const empty = document.createElement("p");
    empty.className = "status-text";
    empty.textContent = t("profiles_empty", "No profiles saved yet.");
    containerEl.appendChild(empty);
    return;
  }

  items.forEach((profile) => {
    const card = document.createElement("article");
    card.className = "listing-item";

    const top = document.createElement("div");
    top.className = "listing-top";

    const headerLeft = document.createElement("div");
    headerLeft.className = "profile-header-left";

    const avatar = document.createElement("span");
    avatar.className = "avatar-dot";
    avatar.setAttribute("aria-hidden", "true");
    const cleanLetter = profile.name.replace(/^\[[^\]]+\]\s*/, "").trim()[0] || "V";
    avatar.textContent = cleanLetter.toUpperCase();

    const nameEl = document.createElement("span");
    nameEl.className = "listing-crop";
    nameEl.textContent = profile.name;

    headerLeft.appendChild(avatar);
    headerLeft.appendChild(nameEl);

    const badges = document.createElement("div");
    badges.className = "listing-badges";
    const langPill = document.createElement("span");
    langPill.className = "lang-pill";
    langPill.textContent = profile.preferred_language.toUpperCase();
    badges.appendChild(langPill);

    if (profile.is_demo) {
      const demoPill = document.createElement("span");
      demoPill.className = "demo-pill";
      demoPill.textContent = t("badge_demo", "DEMO");
      badges.appendChild(demoPill);
    }

    top.appendChild(headerLeft);
    top.appendChild(badges);

    const loc = document.createElement("p");
    loc.className = "listing-meta";
    loc.textContent = profile.location_label;

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn-delete";
    delBtn.textContent = t("btn_delete", "Delete");
    delBtn.addEventListener("click", async () => {
      const res = await fetch(`${endpointPrefix}/${profile.id}`, { method: "DELETE" });
      if (res.ok) {
        await loadProfiles();
      }
    });

    card.appendChild(top);
    card.appendChild(loc);
    card.appendChild(delBtn);
    containerEl.appendChild(card);
  });
}

async function loadProfiles() {
  try {
    const [farmersRes, buyersRes] = await Promise.all([
      fetch("/api/farmers"),
      fetch("/api/buyers"),
    ]);
    if (farmersRes.ok) {
      farmersCache = await farmersRes.json();
      populateFarmerDropdown();
      renderProfilesList(farmersCache, farmersContainer, "/api/farmers");
    }
    if (buyersRes.ok) {
      buyersCache = await buyersRes.json();
      renderProfilesList(buyersCache, buyersContainer, "/api/buyers");
    }
  } catch (error) {
    console.error("Failed to load profiles:", error);
  }
}

async function handleCreateProfile(event, endpoint, nameId, locId, langId, feedbackEl, formEl) {
  event.preventDefault();
  feedbackEl.textContent = "";
  const payload = {
    name: document.getElementById(nameId).value.trim(),
    location_label: document.getElementById(locId).value.trim(),
    preferred_language: document.getElementById(langId).value,
    is_demo: true,
  };
  try {
    const res = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    formEl.reset();
    feedbackEl.textContent = t("profile_saved", "Demo profile saved!");
    await loadProfiles();
  } catch (error) {
    console.error("Profile creation failed:", error);
    feedbackEl.textContent = t("profile_error", "Could not save profile.");
  }
}

function renderMandiPrices(items) {
  mandiContainer.replaceChildren();
  if (!items || items.length === 0) {
    const empty = document.createElement("p");
    empty.className = "status-text";
    empty.textContent = t("mandi_empty", "No reference prices found.");
    mandiContainer.appendChild(empty);
    return;
  }

  items.forEach((entry) => {
    const card = document.createElement("article");
    card.className = "listing-item";

    const top = document.createElement("div");
    top.className = "listing-top";
    const title = document.createElement("span");
    title.className = "listing-crop";
    title.textContent = entry.crop_name;
    const demoPill = document.createElement("span");
    demoPill.className = "demo-pill";
    demoPill.textContent = t("badge_demo", "DEMO");
    top.appendChild(title);
    top.appendChild(demoPill);

    const market = document.createElement("p");
    market.className = "listing-meta";
    market.textContent = entry.market_label;

    const range = document.createElement("div");
    range.className = "mandi-range-grid";

    [
      [t("label_mandi_min", "Min ₹/kg"), `₹${entry.min_price_inr_per_kg}`],
      [t("label_mandi_modal", "Modal ₹/kg"), `₹${entry.modal_price_inr_per_kg}`],
      [t("label_mandi_max", "Max ₹/kg"), `₹${entry.max_price_inr_per_kg}`],
    ].forEach(([labelText, valueText]) => {
      const box = document.createElement("div");
      box.className = "mandi-box";
      const lbl = document.createElement("span");
      lbl.className = "mandi-box-label";
      lbl.textContent = labelText;
      const val = document.createElement("span");
      val.className = "mandi-box-value";
      val.textContent = valueText;
      box.appendChild(lbl);
      box.appendChild(val);
      range.appendChild(box);
    });

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn-delete";
    delBtn.textContent = t("btn_delete", "Delete");
    delBtn.addEventListener("click", async () => {
      const res = await fetch(`/api/mandi-prices/${entry.id}`, { method: "DELETE" });
      if (res.ok) {
        await loadMandiPrices();
        await loadListings();
      }
    });

    card.appendChild(top);
    card.appendChild(market);
    card.appendChild(range);
    card.appendChild(delBtn);
    mandiContainer.appendChild(card);
  });
}

async function loadMandiPrices() {
  try {
    const q = mandiSearchEl.value.trim();
    const url = q ? `/api/mandi-prices?search=${encodeURIComponent(q)}` : "/api/mandi-prices";
    const res = await fetch(url);
    if (res.ok) {
      const data = await res.json();
      if (!q) {
        mandiPricesCache = data;
      }
      renderMandiPrices(data);
    }
  } catch (error) {
    console.error("Failed to load mandi prices:", error);
  }
}

async function handleCreateMandiPrice(event) {
  event.preventDefault();
  mandiFeedbackEl.textContent = "";
  const payload = {
    crop_name: document.getElementById("mandi-crop").value.trim(),
    market_label: document.getElementById("mandi-market").value.trim(),
    min_price_inr_per_kg: Number(document.getElementById("mandi-min").value),
    modal_price_inr_per_kg: Number(document.getElementById("mandi-modal").value),
    max_price_inr_per_kg: Number(document.getElementById("mandi-max").value),
    unit_note: "per kg (demo)",
    is_demo: true,
  };
  try {
    const res = await fetch("/api/mandi-prices", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    mandiForm.reset();
    mandiFeedbackEl.textContent = t("mandi_saved", "Demo reference price saved!");
    await loadMandiPrices();
    await loadListings();
  } catch (error) {
    console.error("Failed to save mandi price:", error);
    mandiFeedbackEl.textContent = t("mandi_error", "Check prices: Min <= Modal <= Max.");
  }
}

function renderTransactions(items) {
  transactionsContainer.replaceChildren();
  const statusFilter = txStatusFilterEl.value;
  const filtered = statusFilter
    ? (items || []).filter((tx) => tx.status === statusFilter)
    : items || [];
  const count = filtered.length;
  const totalValue = filtered
    .filter((tx) => tx.status !== "cancelled")
    .reduce((acc, tx) => acc + Number(tx.total_inr || 0), 0);

  txSummaryEl.textContent = `${t("tx_summary_prefix", "Total demo orders:")} ${count} • ${t("tx_total_value", "Total value:")} ₹${totalValue.toFixed(2)}`;

  if (count === 0) {
    const empty = document.createElement("p");
    empty.className = "status-text";
    empty.textContent = t("tx_empty", "No demo transactions yet. Accept a buyer interest on the Market tab.");
    transactionsContainer.appendChild(empty);
    return;
  }

  const statusLabels = {
    accepted: t("tx_status_accepted", "Accepted"),
    completed: t("tx_status_completed", "Completed"),
    cancelled: t("tx_status_cancelled", "Cancelled"),
  };

  filtered.forEach((tx) => {
    const card = document.createElement("article");
    card.className = "listing-item";

    const top = document.createElement("div");
    top.className = "listing-top";

    const title = document.createElement("span");
    title.className = "listing-crop";
    title.textContent = tx.crop_name;

    const badges = document.createElement("div");
    badges.className = "listing-badges";
    const statusPill = document.createElement("span");
    statusPill.className = `tx-status-pill tx-status-${tx.status}`;
    statusPill.textContent = statusLabels[tx.status] || tx.status;
    badges.appendChild(statusPill);

    const demoPill = document.createElement("span");
    demoPill.className = "demo-pill";
    demoPill.textContent = t("badge_demo", "DEMO");
    badges.appendChild(demoPill);

    top.appendChild(title);
    top.appendChild(badges);

    const parties = document.createElement("p");
    parties.className = "listing-meta";
    parties.textContent = `${tx.farmer_label} → ${tx.buyer_label}`;

    const totals = document.createElement("div");
    totals.className = "stat-chip-row";

    const qtyRateChip = document.createElement("span");
    qtyRateChip.className = "stat-chip";
    qtyRateChip.textContent = `${tx.quantity_kg} kg × ₹${tx.agreed_price_inr_per_kg}/kg`;

    const totalChip = document.createElement("span");
    totalChip.className = "stat-chip is-price";
    totalChip.textContent = `₹${tx.total_inr}`;

    totals.appendChild(qtyRateChip);
    totals.appendChild(totalChip);

    card.appendChild(top);
    card.appendChild(parties);
    card.appendChild(totals);

    if (tx.status === "accepted") {
      const actions = document.createElement("div");
      actions.className = "listing-actions";

      const completeBtn = document.createElement("button");
      completeBtn.type = "button";
      completeBtn.className = "btn-accept";
      completeBtn.textContent = t("btn_tx_complete", "Mark Completed");
      completeBtn.addEventListener("click", () => updateTransactionStatus(tx.id, "completed"));

      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "btn-delete";
      cancelBtn.textContent = t("btn_tx_cancel", "Cancel Order");
      cancelBtn.addEventListener("click", () => updateTransactionStatus(tx.id, "cancelled"));

      actions.appendChild(completeBtn);
      actions.appendChild(cancelBtn);
      card.appendChild(actions);
    }

    transactionsContainer.appendChild(card);
  });
}

async function loadTransactions() {
  try {
    const res = await fetch("/api/transactions");
    if (res.ok) {
      transactionsCache = await res.json();
      renderTransactions(transactionsCache);
    }
  } catch (error) {
    console.error("Failed to load transactions:", error);
  }
}

async function updateTransactionStatus(txId, status) {
  try {
    const res = await fetch(`/api/transactions/${txId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    });
    if (res.ok) {
      await Promise.all([loadTransactions(), loadListings()]);
    }
  } catch (error) {
    console.error("Failed to update transaction status:", error);
  }
}

async function checkBackendHealth() {
  try {
    const response = await fetch("/api/health");
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    const data = await response.json();
    const label = t("status_connected", "Backend connected");
    healthStatusEl.textContent = `${label} (${data.phase})`;
  } catch (error) {
    console.error("Health check failed:", error);
    healthStatusEl.textContent = t("status_error", "Could not connect to backend");
  }
}

// Event listeners
languageSelect.addEventListener("change", (event) => {
  recognizer.stop();
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  loadLanguage(event.target.value);
});

voiceBtn.addEventListener("click", () => {
  voiceParseFeedbackEl.textContent = "";
  recognizer.start(currentLang);
});

aiRecordBtn.addEventListener("click", () => {
  toggleAudioRecording();
});

cropPhotoInput.addEventListener("change", (event) => {
  const file = event.target.files?.[0] || null;
  if (!file) {
    clearSelectedPhoto();
    return;
  }

  if (selectedPhotoObjectUrl) {
    URL.revokeObjectURL(selectedPhotoObjectUrl);
  }
  selectedPhotoFile = file;
  selectedPhotoObjectUrl = URL.createObjectURL(file);
  cropPhotoPreview.src = selectedPhotoObjectUrl;
  cropPhotoPreviewWrap.hidden = false;
});

clearPhotoBtn.addEventListener("click", () => {
  clearSelectedPhoto();
});

parseTextBtn.addEventListener("click", async () => {
  const rawText = voiceTranscriptEl.value.trim();
  if (!rawText && !selectedPhotoFile) {
    voiceParseFeedbackEl.textContent = t(
      "ai_needs_input",
      "Speak, type a phrase, or attach a crop photo first."
    );
    return;
  }

  if (aiStatus.configured) {
    await analyzeWithGemini({
      text: rawText,
      imageFile: selectedPhotoFile,
      inputMode: "manual",
    });
    return;
  }

  if (rawText) {
    applyParsedTranscript(rawText, "manual");
  } else {
    voiceParseFeedbackEl.textContent = t(
      "ai_photo_needs_key",
      "Crop photo analysis requires GEMINI_API_KEY in .env."
    );
  }
});

[cropInput, quantityInput, priceInput].forEach((input) => {
  input.addEventListener("input", () => {
    lastInputMode = "manual";
  });
});

filterForm.addEventListener("submit", (event) => {
  event.preventDefault();
  loadListings();
});

filterInputModeEl.addEventListener("change", () => {
  loadListings();
});

clearFiltersBtn.addEventListener("click", () => {
  filterForm.reset();
  loadListings();
});

listingForm.addEventListener("submit", handleSaveListing);
cancelEditBtn.addEventListener("click", () => {
  exitEditMode();
  formFeedbackEl.textContent = "";
});
addDemoBtn.addEventListener("click", handleAddDemoSample);
checkHealthBtn.addEventListener("click", checkBackendHealth);

tabButtons.forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

farmerProfileSelect.addEventListener("change", () => {
  const chosen = farmersCache.find((f) => String(f.id) === farmerProfileSelect.value);
  if (chosen) {
    sellerInput.value = chosen.name;
    locationInput.value = chosen.location_label;
  }
});

mandiForm.addEventListener("submit", handleCreateMandiPrice);
mandiSearchEl.addEventListener("input", loadMandiPrices);
txStatusFilterEl.addEventListener("change", () => renderTransactions(transactionsCache));
farmerForm.addEventListener("submit", (e) =>
  handleCreateProfile(
    e,
    "/api/farmers",
    "farmer-name",
    "farmer-location",
    "farmer-lang",
    farmerFeedbackEl,
    farmerForm
  )
);
buyerForm.addEventListener("submit", (e) =>
  handleCreateProfile(
    e,
    "/api/buyers",
    "buyer-name",
    "buyer-location",
    "buyer-lang",
    buyerFeedbackEl,
    buyerForm
  )
);

// Initial load
loadAIStatus();
loadLanguage("en");
