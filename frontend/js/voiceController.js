// VoiceFarm — Phase 3 Web Speech API Wrapper
// Uses the browser's built-in SpeechRecognition (free, no API keys)
// and reports unsupported browsers or mic errors cleanly for manual fallback.

import { SPEECH_LOCALES } from "/js/voiceParser.js";

function getSpeechRecognitionClass() {
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

export function isSpeechSupported() {
  return getSpeechRecognitionClass() !== null;
}

/**
 * Creates a reusable single-utterance speech recognizer.
 */
export function createVoiceRecognizer({ onStart, onResult, onError, onEnd }) {
  const SpeechRecognition = getSpeechRecognitionClass();
  let recognition = null;
  let isListening = false;

  function start(langCode) {
    if (!SpeechRecognition) {
      onError?.("unsupported");
      return;
    }

    if (isListening && recognition) {
      recognition.stop();
      return;
    }

    recognition = new SpeechRecognition();
    recognition.lang = SPEECH_LOCALES[langCode] || "en-IN";
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;

    recognition.onstart = () => {
      isListening = true;
      onStart?.(recognition.lang);
    };

    recognition.onresult = (event) => {
      let transcript = "";
      let isFinal = false;

      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        transcript += event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          isFinal = true;
        }
      }

      onResult?.(transcript.trim(), isFinal);
    };

    recognition.onerror = (event) => {
      isListening = false;
      onError?.(event.error || "unknown");
    };

    recognition.onend = () => {
      isListening = false;
      onEnd?.();
    };

    try {
      recognition.start();
    } catch (error) {
      isListening = false;
      onError?.("start-failed", error);
    }
  }

  function stop() {
    if (isListening && recognition) {
      recognition.stop();
    }
  }

  return {
    start,
    stop,
    get listening() {
      return isListening;
    },
  };
}
