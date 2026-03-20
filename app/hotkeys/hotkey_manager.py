"""Global hotkey registration using Quartz CGEventTap.

Supports multiple named hotkeys with re-registration and conflict detection.
"""

import threading
import Quartz
from Foundation import NSObject
from PyObjCTools import AppHelper


# Virtual keycodes
kVK_Space = 49

# Modifier flag masks (from CGEvent)
kCGEventFlagMaskShift = 0x00020000
kCGEventFlagMaskControl = 0x00040000
kCGEventFlagMaskAlternate = 0x00080000   # Option/Alt
kCGEventFlagMaskCommand = 0x00100000

# Config modifier values → CGEvent masks
_MOD_MAP = {
    256: kCGEventFlagMaskShift,
    512: kCGEventFlagMaskControl,
    2048: kCGEventFlagMaskAlternate,
    4096: kCGEventFlagMaskCommand,
}

# Modifier symbols for display
MODIFIER_SYMBOLS = {
    kCGEventFlagMaskControl: "⌃",
    kCGEventFlagMaskAlternate: "⌥",
    kCGEventFlagMaskShift: "⇧",
    kCGEventFlagMaskCommand: "⌘",
}

# Keycode → display name
KEYCODE_NAMES = {
    49: "Space", 36: "Return", 48: "Tab", 51: "Delete", 53: "Escape",
    123: "←", 124: "→", 125: "↓", 126: "↑",
    0: "A", 1: "S", 2: "D", 3: "F", 4: "H", 5: "G", 6: "Z", 7: "X",
    8: "C", 9: "V", 11: "B", 12: "Q", 13: "W", 14: "E", 15: "R",
    16: "Y", 17: "T", 31: "O", 32: "U", 34: "I", 35: "P", 37: "L",
    38: "J", 40: "K", 45: "N", 46: "M",
    18: "1", 19: "2", 20: "3", 21: "4", 22: "6", 23: "5",
    24: "=", 25: "9", 26: "7", 27: "-", 28: "8", 29: "0",
}


def config_modifiers_to_cg_mask(modifiers):
    """Convert config modifier flags to CGEvent modifier mask."""
    mask = 0
    for config_val, cg_val in _MOD_MAP.items():
        if modifiers & config_val:
            mask |= cg_val
    return mask


def cg_mask_to_config_modifiers(cg_mask):
    """Convert CGEvent modifier mask to config modifier flags."""
    modifiers = 0
    for config_val, cg_val in _MOD_MAP.items():
        if cg_mask & cg_val:
            modifiers |= config_val
    return modifiers


def format_hotkey(keycode, config_modifiers):
    """Format a hotkey for display with macOS symbols. E.g. '⌥ Space'."""
    cg_mask = config_modifiers_to_cg_mask(config_modifiers)
    parts = []
    # Order: ⌃ ⌥ ⇧ ⌘
    for cg_val in [kCGEventFlagMaskControl, kCGEventFlagMaskAlternate,
                   kCGEventFlagMaskShift, kCGEventFlagMaskCommand]:
        if cg_mask & cg_val:
            parts.append(MODIFIER_SYMBOLS[cg_val])
    key_name = KEYCODE_NAMES.get(keycode, f"Key{keycode}")
    parts.append(key_name)
    return " ".join(parts)


class HotkeyManager:
    """Manages multiple global hotkeys using Quartz CGEventTap."""

    def __init__(self):
        self._tap = None
        self._run_loop_source = None
        self._run_loop = None
        self._hotkeys = {}  # hotkey_id → {"keycode", "mask", "callback"}
        self._thread = None
        self._started = False

    def register(self, hotkey_id, keycode, config_modifiers, callback):
        """Register a named hotkey.

        Args:
            hotkey_id: String identifier (e.g. "capture", "capture_translate").
            keycode: Virtual keycode.
            config_modifiers: Config-style modifier flags (256/512/2048/4096).
            callback: Called on main thread when hotkey is pressed.

        Returns:
            True on success, error string on failure.
        """
        cg_mask = config_modifiers_to_cg_mask(config_modifiers)

        # Check for conflicts with other registered hotkeys
        for hid, hk in self._hotkeys.items():
            if hid != hotkey_id and hk["keycode"] == keycode and hk["mask"] == cg_mask:
                return f"Conflict with hotkey '{hid}'"

        self._hotkeys[hotkey_id] = {
            "keycode": keycode,
            "mask": cg_mask,
            "callback": callback,
        }

        # Start the event tap thread if not already running
        if not self._started:
            self._started = True
            self._thread = threading.Thread(target=self._start_tap, daemon=True)
            self._thread.start()

        return True

    def unregister(self, hotkey_id=None):
        """Unregister a specific hotkey, or all if hotkey_id is None."""
        if hotkey_id is None:
            self._hotkeys.clear()
        elif hotkey_id in self._hotkeys:
            del self._hotkeys[hotkey_id]

    def unregister_all(self):
        """Unregister all hotkeys and stop the event tap."""
        self._hotkeys.clear()
        if self._tap is not None:
            Quartz.CGEventTapEnable(self._tap, False)
            if self._run_loop is not None:
                Quartz.CFRunLoopStop(self._run_loop)
            self._tap = None
            self._run_loop_source = None
            self._run_loop = None
            self._started = False

    def re_register(self, hotkey_id, keycode, config_modifiers, callback):
        """Re-register an existing hotkey with new settings.

        Returns True on success, error string on failure.
        """
        # Temporarily remove to avoid self-conflict
        old = self._hotkeys.pop(hotkey_id, None)
        result = self.register(hotkey_id, keycode, config_modifiers, callback)
        if result is not True and old is not None:
            # Restore old registration on failure
            self._hotkeys[hotkey_id] = old
        return result

    def get_registered_combo(self, hotkey_id):
        """Return (keycode, cg_mask) for a registered hotkey, or None."""
        hk = self._hotkeys.get(hotkey_id)
        if hk:
            return (hk["keycode"], hk["mask"])
        return None

    def _start_tap(self):
        """Create and start the CGEventTap on a background thread."""
        event_mask = (1 << Quartz.kCGEventKeyDown)

        self._tap = Quartz.CGEventTapCreate(
            Quartz.kCGSessionEventTap,
            Quartz.kCGHeadInsertEventTap,
            Quartz.kCGEventTapOptionDefault,
            event_mask,
            self._tap_callback,
            None,
        )

        if self._tap is None:
            print("[LensSense] ⚠ Failed to create event tap.")
            print("[LensSense] Grant Accessibility permission in System Settings → Privacy & Security → Accessibility")
            self._started = False
            return

        self._run_loop_source = Quartz.CFMachPortCreateRunLoopSource(
            None, self._tap, 0
        )

        self._run_loop = Quartz.CFRunLoopGetCurrent()
        Quartz.CFRunLoopAddSource(
            self._run_loop,
            self._run_loop_source,
            Quartz.kCFRunLoopDefaultMode,
        )

        Quartz.CGEventTapEnable(self._tap, True)
        Quartz.CFRunLoopRun()

    def _tap_callback(self, proxy, event_type, event, refcon):
        """CGEventTap callback — check registered hotkeys."""
        if event_type == Quartz.kCGEventKeyDown:
            keycode = Quartz.CGEventGetIntegerValueField(
                event, Quartz.kCGKeyboardEventKeycode
            )
            flags = Quartz.CGEventGetFlags(event)

            relevant_flags = flags & (
                kCGEventFlagMaskShift |
                kCGEventFlagMaskControl |
                kCGEventFlagMaskAlternate |
                kCGEventFlagMaskCommand
            )

            for hk in self._hotkeys.values():
                if keycode == hk["keycode"] and relevant_flags == hk["mask"]:
                    if hk["callback"]:
                        AppHelper.callAfter(hk["callback"])
                    return None  # Suppress event

        return event
