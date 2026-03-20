"""DeepL Translator API client."""

import json
import threading
import requests
from PyObjCTools import AppHelper


class DeepLTranslator:
    """Translates text using DeepL REST API."""

    # Free API keys (ending with :fx) use api-free.deepl.com
    ENDPOINT_FREE = "https://api-free.deepl.com/v2/translate"
    ENDPOINT_PRO = "https://api.deepl.com/v2/translate"

    def __init__(self, api_key=""):
        self._api_key = api_key.strip() if api_key else ""
        self._cancel_flag = threading.Event()

        # Determine endpoint based on key suffix
        if self._api_key.endswith(":fx"):
            self._endpoint = self.ENDPOINT_FREE
        else:
            self._endpoint = self.ENDPOINT_PRO

    @property
    def is_available(self):
        """Check if translator is configured with an API key."""
        return bool(self._api_key)

    def translate(self, text, target_lang="RU", callback=None):
        """
        Translate text in a background thread.

        Args:
            text: Source text to translate.
            target_lang: Target language code (default: "RU").
            callback: Called on main thread with
                      (translated_text, detected_source_language, error_msg).
        """
        if not self.is_available:
            if callback:
                AppHelper.callAfter(
                    callback, None, None,
                    "Translation not configured. Add deepl_api_key to config.json."
                )
            return

        self._cancel_flag.clear()
        t = threading.Thread(
            target=self._do_translate,
            args=(text, target_lang, callback),
            daemon=True,
        )
        t.start()

    def cancel(self):
        """Cancel in-progress translation."""
        self._cancel_flag.set()

    def _do_translate(self, text, target_lang, callback):
        """Background thread: call DeepL API."""
        try:
            headers = {
                "Authorization": f"DeepL-Auth-Key {self._api_key}",
                "Content-Type": "application/json",
                "User-Agent": "LensSense/1.0",
            }
            body = {
                "text": [text],
                "target_lang": target_lang.upper(),
            }

            if self._cancel_flag.is_set():
                return

            response = requests.post(
                self._endpoint, headers=headers, json=body, timeout=10
            )

            if self._cancel_flag.is_set():
                return

            if response.status_code != 200:
                error_msg = f"DeepL API error: {response.status_code} {response.text[:200]}"
                if callback:
                    AppHelper.callAfter(callback, None, None, error_msg)
                return

            data = response.json()
            translation = data["translations"][0]
            translated = translation["text"]
            detected_lang = translation.get("detected_source_language", None)

            if callback and not self._cancel_flag.is_set():
                AppHelper.callAfter(callback, translated, detected_lang, None)

        except requests.exceptions.Timeout:
            if callback and not self._cancel_flag.is_set():
                AppHelper.callAfter(callback, None, None, "Translation request timed out.")
        except Exception as e:
            if callback and not self._cancel_flag.is_set():
                AppHelper.callAfter(callback, None, None, f"Translation error: {e}")
