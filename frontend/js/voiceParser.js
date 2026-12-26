// VoiceFarm — Phase 3 Multilingual Voice Transcript Parser
// Extracts crop_name, quantity_kg, and price_inr_per_kg from spoken or typed text
// in English, Hindi, or Telugu without any paid APIs.

export const SPEECH_LOCALES = {
  en: "en-IN",
  hi: "hi-IN",
  te: "te-IN",
};

/**
 * Converts Hindi (Devanagari) and Telugu numerals into standard 0-9 digits.
 */
function normalizeDigits(text) {
  const devanagari = "०१२३४५६७८९";
  const telugu = "౦౧౨౩౪౫౬౭౮౯";

  return text
    .replace(/[०-९]/g, (ch) => String(devanagari.indexOf(ch)))
    .replace(/[౦-౯]/g, (ch) => String(telugu.indexOf(ch)));
}

/**
 * Parses a short spoken/typed listing phrase like:
 * - "Tomato 50 kg 20 rupees"
 * - "टमाटर 50 किलो 20 रुपये"
 * - "టమాటా 50 కిలోలు 20 రూపాయలు"
 *
 * Returns { crop_name, quantity_kg, price_inr_per_kg } with null for fields not detected.
 */
export function parseVoiceTranscript(rawText) {
  if (!rawText || !rawText.trim()) {
    return { crop_name: null, quantity_kg: null, price_inr_per_kg: null };
  }

  let working = normalizeDigits(rawText.trim());
  let quantityKg = null;
  let priceInr = null;

  // 1. Match quantity with kg/kilo units (English, Hindi, Telugu)
  // Uses `(?!\w)` instead of `\b` so Unicode scripts (Hindi/Telugu) match cleanly in one regex.
  const qtyPattern =
    /(\d+(?:\.\d+)?)\s*(?:kg|kgs|kilo|kilos|kilogram|kilograms|किलो|किग्रा|కిలో|కిలోలు|కేజీ)(?!\w)/i;

  const qtyMatch = working.match(qtyPattern);
  if (qtyMatch) {
    quantityKg = Number(qtyMatch[1]);
    working = working.replace(qtyMatch[0], " ");
  }

  // 2. Match price with rupee/₹ units (before or after the number)
  const priceBeforePattern = /(?:₹|rs\.?|inr)\s*(\d+(?:\.\d+)?)(?:\s*(?:\/|\bper\b)\s*(?:kg|kilo))?/i;
  const priceAfterPattern =
    /(\d+(?:\.\d+)?)\s*(?:₹|rs\.?|inr|rupees|rupee|rupaye|रुपये|रुपए|రూపాయలు)(?:\s*(?:\/|\bper\b)\s*(?:kg|kilo|किलो|కిలో))?/i;

  const priceMatch = working.match(priceBeforePattern) || working.match(priceAfterPattern);
  if (priceMatch) {
    priceInr = Number(priceMatch[1]);
    working = working.replace(priceMatch[0], " ");
  }

  // 3. Fallback: if numbers remain without unit keywords, assign in order (qty, then price)
  const remainingNumbers = working.match(/\d+(?:\.\d+)?/g) || [];
  for (const numStr of remainingNumbers) {
    const value = Number(numStr);
    if (quantityKg === null && value > 0) {
      quantityKg = value;
      working = working.replace(numStr, " ");
    } else if (priceInr === null) {
      priceInr = value;
      working = working.replace(numStr, " ");
    }
  }

  // 4. Clean filler/unit words to get the crop name
  const cleanedCrop = working
    .replace(/\b(?:at|for|per|rate|price|selling|sell|want|to|kg|kgs|rupees|rs)\b/gi, " ")
    .replace(/(?:\/kg|\/-\s*|₹|में|का|की|के|भाव|కు|కి|ధర)/g, " ")
    .replace(/[,.;:!?]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();

  return {
    crop_name: cleanedCrop || null,
    quantity_kg: quantityKg,
    price_inr_per_kg: priceInr,
  };
}
