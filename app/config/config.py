"""Configuration manager for LensSense.

Stores config in ~/Library/Application Support/LensSense/config.json.
Auto-creates directory and defaults if missing. Auto-saves on changes.
"""

import json
import os
import datetime

_APP_SUPPORT_DIR = os.path.join(
    os.path.expanduser("~"), "Library", "Application Support", "LensSense"
)
_CONFIG_PATH = os.path.join(_APP_SUPPORT_DIR, "config.json")

_DEFAULT_CONFIG = {
    "deepl_api_key": "",
    "target_language_primary": "RU",
    "target_language_auto_ru_en": True,
    "launch_at_login": False,
    "hotkey_capture": {
        "keycode": 49,       # Space
        "modifiers": 2048,   # Option
    },
    "overlay_dimming": 0.10,
    "overlay_border_enabled": True,
    "overlay_border_color": "#00C2FF",
    "overlay_glow_enabled": True,
    "overlay_glow_color": "#00C2FF",
    "stats_words_total": 0,
    "stats_words_monthly": {
        "month": "",
        "count": 0
    },
}

_config = None


def _ensure_dir():
    """Create app support directory if it doesn't exist."""
    os.makedirs(_APP_SUPPORT_DIR, exist_ok=True)


def load_config():
    """Load config from disk, creating defaults if needed. Returns dict."""
    global _config
    _ensure_dir()

    if os.path.exists(_CONFIG_PATH):
        try:
            with open(_CONFIG_PATH, "r") as f:
                stored = json.load(f)
            # Merge with defaults (stored values take precedence)
            _config = _deep_merge(_DEFAULT_CONFIG, stored)
        except (json.JSONDecodeError, IOError):
            _config = dict(_DEFAULT_CONFIG)
    else:
        _config = dict(_DEFAULT_CONFIG)

    # Migrate old config
    _migrate_old_config()

    # Write back to ensure all keys exist on disk
    _write_config()
    return _config


def _migrate_old_config():
    """Migrate API key from old project-root config.json if present."""
    global _config
    old_paths = [
        os.path.join(os.getcwd(), "config.json"),
    ]
    for old_path in old_paths:
        if os.path.exists(old_path):
            try:
                with open(old_path, "r") as f:
                    old = json.load(f)
                # Migrate deepl_api_key if current is empty
                if not _config.get("deepl_api_key") and old.get("deepl_api_key"):
                    _config["deepl_api_key"] = old["deepl_api_key"]
                # Migrate old target_language → target_language_primary
                if old.get("target_language") and not _config.get("target_language_primary"):
                    _config["target_language_primary"] = old["target_language"]
            except (json.JSONDecodeError, IOError):
                pass
            break

    # Remove deprecated keys
    _config.pop("target_language", None)
    _config.pop("hotkey_capture_translate", None)


def _deep_merge(defaults, overrides):
    """Recursively merge overrides into defaults."""
    result = dict(defaults)
    for key, value in overrides.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _write_config():
    """Write current config to disk."""
    _ensure_dir()
    try:
        with open(_CONFIG_PATH, "w") as f:
            json.dump(_config, f, indent=4, ensure_ascii=False)
    except IOError as e:
        print(f"[LensSense] Failed to write config: {e}")


def get_config():
    """Return current config, loading if needed."""
    global _config
    if _config is None:
        return load_config()
    return _config


def set_config_value(key, value):
    """Set a config value and auto-save. Supports dot notation for nested keys."""
    global _config
    if _config is None:
        load_config()

    keys = key.split(".")
    target = _config
    for k in keys[:-1]:
        if k not in target or not isinstance(target[k], dict):
            target[k] = {}
        target = target[k]
    target[keys[-1]] = value
    _write_config()


def get_config_path():
    """Return the path to the config file."""
    return _CONFIG_PATH


def add_translated_words(count):
    """Add translated words to total and monthly stats."""
    if count <= 0:
        return
    
    config = get_config()
    current_month = datetime.datetime.now().strftime("%Y-%m")
    
    # Total
    total = config.get("stats_words_total", 0)
    set_config_value("stats_words_total", total + count)
    
    # Monthly
    monthly = config.get("stats_words_monthly", {"month": current_month, "count": 0})
    if monthly.get("month") != current_month:
        monthly = {"month": current_month, "count": 0}
    
    monthly["count"] += count
    set_config_value("stats_words_monthly", monthly)


def get_translated_words():
    """Return (total_words, monthly_words)."""
    config = get_config()
    total = config.get("stats_words_total", 0)
    
    current_month = datetime.datetime.now().strftime("%Y-%m")
    monthly = config.get("stats_words_monthly", {"month": current_month, "count": 0})
    monthly_count = monthly.get("count", 0) if monthly.get("month") == current_month else 0
    
    return total, monthly_count


def reset_translated_words():
    """Reset all word counters to 0."""
    set_config_value("stats_words_total", 0)
    current_month = datetime.datetime.now().strftime("%Y-%m")
    set_config_value("stats_words_monthly", {"month": current_month, "count": 0})
