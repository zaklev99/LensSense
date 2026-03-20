"""Microsoft Translator API client."""

import json
import threading
import requests
from PyObjCTools import AppHelper


class TranslationDisabledError(Exception):
    """Raised when no API key is configured."""
    pass


class MicrosoftTranslator:
    """Translates text using Microsoft Translator v3 REST API."""

    ENDPOINT = "https://api.cognitive.microsofttranslator.com"
    API_VERSION = "3.0"

    def __init__(self, api_key="", region="global"):
        self._api_key = api_key
        self._region = region
        self._cancel_flag = threading.Event()

    @property
    def is_available(self):
        """Check if translator is configured with an API key."""
        return bool(self._api_key and self._api_key.strip())

    def translate(self, text, target_lang="ru", callback=None):
        """
        Translate text in a background thread.

        Args:
            text: Source text to translate.
            target_lang: Target language code (default: "ru" for Russian).
            callback: Called on main thread with (translated_text, error_msg).
        """
        if not self.is_available:
            if callback:
                AppHelper.callAfter(callback, None, "Translation not configured. Add API key to config.json.")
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
        """Background thread: call Microsoft Translator API."""
        try:
            url = f"{self.ENDPOINT}/translate"
            params = {
                "api-version": self.API_VERSION,
                "to": target_lang,
            }
            headers = {
                "Ocp-Apim-Subscription-Key": self._api_key,
                "Ocp-Apim-Subscription-Region": self._region,
                "Content-type": "application/json",
            }
            body = [{"text": text}]

            if self._cancel_flag.is_set():
                return

            response = requests.post(url, params=params, headers=headers, json=body, timeout=10)

            if self._cancel_flag.is_set():
                return

            if response.status_code != 200:
                error_msg = f"Translation API error: {response.status_code} {response.text[:200]}"
                if callback:
                    AppHelper.callAfter(callback, None, error_msg)
                return

            data = response.json()
            translated = data[0]["translations"][0]["text"]

            if callback and not self._cancel_flag.is_set():
                AppHelper.callAfter(callback, translated, None)

        except requests.exceptions.Timeout:
            if callback and not self._cancel_flag.is_set():
                AppHelper.callAfter(callback, None, "Translation request timed out.")
        except Exception as e:
            if callback and not self._cancel_flag.is_set():
                AppHelper.callAfter(callback, None, f"Translation error: {e}")
