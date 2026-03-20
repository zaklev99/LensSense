"""Settings window for LensSense with NSTabView."""

import objc
from AppKit import (
    NSWindow, NSView, NSColor, NSFont, NSTextField, NSSecureTextField,
    NSButton, NSPopUpButton, NSTabView, NSTabViewItem, NSSlider,
    NSColorWell, NSColorPanel,
    NSWindowStyleMaskTitled, NSWindowStyleMaskClosable,
    NSBackingStoreBuffered, NSApplication,
    NSTextAlignmentLeft, NSTextAlignmentCenter,
    NSBezelStyleRounded, NSControlStateValueOn, NSControlStateValueOff,
    NSSwitchButton, NSOnState, NSOffState,
    NSWorkspace,
)
from Foundation import NSMakeRect, NSObject, NSURL

from app.config.config import get_config, set_config_value
from app.hotkeys.hotkey_manager import (
    format_hotkey, config_modifiers_to_cg_mask, cg_mask_to_config_modifiers,
    kCGEventFlagMaskShift, kCGEventFlagMaskControl,
    kCGEventFlagMaskAlternate, kCGEventFlagMaskCommand,
    MODIFIER_SYMBOLS, KEYCODE_NAMES,
)

# Tag value for capture hotkey button
_TAG_CAPTURE = 100


def _hex_to_nscolor(hex_str):
    """Convert '#RRGGBB' hex string to NSColor."""
    hex_str = hex_str.lstrip('#')
    if len(hex_str) != 6:
        hex_str = "00C2FF"
    r = int(hex_str[0:2], 16) / 255.0
    g = int(hex_str[2:4], 16) / 255.0
    b = int(hex_str[4:6], 16) / 255.0
    return NSColor.colorWithCalibratedRed_green_blue_alpha_(r, g, b, 1.0)


def _nscolor_to_hex(color):
    """Convert NSColor to '#RRGGBB' hex string."""
    try:
        color = color.colorUsingColorSpaceName_("NSCalibratedRGBColorSpace")
        if color is None:
            return "#00C2FF"
        r = int(color.redComponent() * 255)
        g = int(color.greenComponent() * 255)
        b = int(color.blueComponent() * 255)
        return f"#{r:02X}{g:02X}{b:02X}"
    except Exception:
        return "#00C2FF"


class SettingsWindow(NSWindow):
    """Settings window with tabs: General, Hotkeys, Translator, Overlay, App Language."""

    _shared_instance = None
    _hotkey_manager_ref = None
    _hotkey_callbacks = None
    _overlay_ref = None  # reference to OverlayWindow for live refresh

    @classmethod
    def show(cls, hotkey_manager=None, hotkey_callbacks=None, overlay=None):
        """Show the Settings window (singleton)."""
        cls._hotkey_manager_ref = hotkey_manager
        cls._hotkey_callbacks = hotkey_callbacks or {}
        if overlay is not None:
            cls._overlay_ref = overlay
        if cls._shared_instance is None:
            cls._shared_instance = cls.alloc().initSettings()
        else:
            cls._shared_instance._refresh_values()
        cls._shared_instance.center()
        cls._shared_instance.makeKeyAndOrderFront_(None)
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)

    def initSettings(self):
        w, h = 480, 420
        self = objc.super(SettingsWindow, self).initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, w, h),
            NSWindowStyleMaskTitled | NSWindowStyleMaskClosable,
            NSBackingStoreBuffered,
            False,
        )
        if self is None:
            return None

        self.setTitle_("LensSense Settings")
        self.setReleasedWhenClosed_(False)

        # Recording state
        self._recording_tag = 0
        self._hk_capture_btn = None
        self._hk_status = None
        self._login_toggle = None
        self._api_key_field = None
        self._lang_popup = None
        self._auto_toggle = None
        self._provider_popup = None

        # Overlay tab controls
        self._dimming_slider = None
        self._dimming_label = None
        self._border_toggle = None
        self._border_color_well = None
        self._glow_toggle = None
        self._glow_color_well = None

        # Tab view
        self._tab_view = NSTabView.alloc().initWithFrame_(
            NSMakeRect(10, 10, w - 20, h - 30)
        )

        self._build_general_tab()
        self._build_hotkeys_tab()
        self._build_translator_tab()
        self._build_overlay_tab()
        self._build_language_tab()

        self.contentView().addSubview_(self._tab_view)
        return self

    # ---- General Tab ----

    @objc.python_method
    def _build_general_tab(self):
        item = NSTabViewItem.alloc().initWithIdentifier_("general")
        item.setLabel_("General")
        view = item.view()

        config = get_config()

        self._login_toggle = NSButton.alloc().initWithFrame_(
            NSMakeRect(20, 280, 250, 22)
        )
        self._login_toggle.setButtonType_(NSSwitchButton)
        self._login_toggle.setTitle_("Launch at login")
        self._login_toggle.setFont_(NSFont.systemFontOfSize_(13))
        state = NSOnState if config.get("launch_at_login", False) else NSOffState
        self._login_toggle.setState_(state)
        self._login_toggle.setTarget_(self)
        self._login_toggle.setAction_(objc.selector(self.loginToggleChanged_, signature=b"v@:@"))
        view.addSubview_(self._login_toggle)

        open_btn = NSButton.alloc().initWithFrame_(NSMakeRect(20, 240, 200, 28))
        open_btn.setTitle_("Open Login Items…")
        open_btn.setBezelStyle_(NSBezelStyleRounded)
        open_btn.setFont_(NSFont.systemFontOfSize_(12))
        open_btn.setTarget_(self)
        open_btn.setAction_(objc.selector(self.openLoginItems_, signature=b"v@:@"))
        view.addSubview_(open_btn)

        note = self._make_label(
            "Add LensSense to Login Items in System Settings to auto-start.",
            20, 210, 400, 20, NSFont.systemFontOfSize_(11)
        )
        note.setTextColor_(NSColor.secondaryLabelColor())
        view.addSubview_(note)

        self._tab_view.addTabViewItem_(item)

    def loginToggleChanged_(self, sender):
        val = sender.state() == NSOnState
        set_config_value("launch_at_login", val)

    def openLoginItems_(self, sender):
        url = NSURL.URLWithString_(
            "x-apple.systempreferences:com.apple.LoginItems-Settings.extension"
        )
        NSWorkspace.sharedWorkspace().openURL_(url)

    # ---- Hotkeys Tab ----

    @objc.python_method
    def _build_hotkeys_tab(self):
        item = NSTabViewItem.alloc().initWithIdentifier_("hotkeys")
        item.setLabel_("Hotkeys")
        view = item.view()

        config = get_config()

        label1 = self._make_label("Capture screen:", 20, 280, 180, 20,
                                   NSFont.systemFontOfSize_(13))
        view.addSubview_(label1)

        hk1 = config.get("hotkey_capture", {})
        self._hk_capture_btn = NSButton.alloc().initWithFrame_(
            NSMakeRect(200, 277, 200, 26)
        )
        self._hk_capture_btn.setTitle_(
            format_hotkey(hk1.get("keycode", 49), hk1.get("modifiers", 2048))
        )
        self._hk_capture_btn.setBezelStyle_(NSBezelStyleRounded)
        self._hk_capture_btn.setFont_(NSFont.monospacedSystemFontOfSize_weight_(12, 0.0))
        self._hk_capture_btn.setTag_(_TAG_CAPTURE)
        self._hk_capture_btn.setTarget_(self)
        self._hk_capture_btn.setAction_(objc.selector(self.hotkeyButtonClicked_, signature=b"v@:@"))
        view.addSubview_(self._hk_capture_btn)

        self._hk_status = self._make_label("", 20, 245, 400, 20,
                                            NSFont.systemFontOfSize_(11))
        self._hk_status.setTextColor_(NSColor.systemRedColor())
        view.addSubview_(self._hk_status)

        self._tab_view.addTabViewItem_(item)

    def hotkeyButtonClicked_(self, sender):
        """Start recording a new hotkey combo."""
        sender.setTitle_("Press shortcut…")
        self._recording_tag = sender.tag()
        self._hk_status.setStringValue_("")
        self.makeFirstResponder_(self.contentView())

    def keyDown_(self, event):
        """Capture key combo when recording a hotkey."""
        if self._recording_tag == 0:
            objc.super(SettingsWindow, self).keyDown_(event)
            return

        keycode = event.keyCode()

        # Ignore pure modifier keys
        if keycode in (54, 55, 56, 57, 58, 59, 60, 61, 62, 63):
            return

        # ESC cancels recording
        if keycode == 53:
            self._cancel_recording()
            return

        flags = event.modifierFlags()
        cg_mask = flags & (
            kCGEventFlagMaskShift | kCGEventFlagMaskControl |
            kCGEventFlagMaskAlternate | kCGEventFlagMaskCommand
        )

        if cg_mask == 0:
            self._hk_status.setStringValue_("Must use at least one modifier (⌘ ⌥ ⇧ ⌃)")
            return

        config_mods = cg_mask_to_config_modifiers(cg_mask)
        hid = "capture"
        config_key = "hotkey_capture"
        btn = self._hk_capture_btn

        # Try to re-register
        mgr = SettingsWindow._hotkey_manager_ref
        if mgr is not None:
            callbacks = SettingsWindow._hotkey_callbacks or {}
            cb = callbacks.get(hid)
            result = mgr.re_register(hid, keycode, config_mods, cb)
            if result is not True:
                self._hk_status.setStringValue_(str(result))
                self._cancel_recording()
                return

        # Save to config
        set_config_value(f"{config_key}.keycode", keycode)
        set_config_value(f"{config_key}.modifiers", config_mods)

        # Update button
        display = format_hotkey(keycode, config_mods)
        btn.setTitle_(display)
        self._recording_tag = 0
        self._hk_status.setStringValue_("")

    @objc.python_method
    def _cancel_recording(self):
        if self._recording_tag == 0:
            return
        config = get_config()
        hk = config.get("hotkey_capture", {})
        self._hk_capture_btn.setTitle_(
            format_hotkey(hk.get("keycode", 49), hk.get("modifiers", 2048))
        )
        self._recording_tag = 0

    # ---- Translator Tab ----

    @objc.python_method
    def _build_translator_tab(self):
        item = NSTabViewItem.alloc().initWithIdentifier_("translator")
        item.setLabel_("Translator")
        view = item.view()

        config = get_config()

        # Provider dropdown
        provider_label = self._make_label("Provider:", 20, 300, 140, 20,
                                           NSFont.systemFontOfSize_(13))
        view.addSubview_(provider_label)

        self._provider_popup = NSPopUpButton.alloc().initWithFrame_pullsDown_(
            NSMakeRect(160, 297, 200, 26), False
        )
        self._provider_popup.addItemWithTitle_("DeepL")
        self._provider_popup.addItemWithTitle_("Google (Coming soon)")
        self._provider_popup.addItemWithTitle_("OpenAI (Coming soon)")
        self._provider_popup.itemAtIndex_(1).setEnabled_(False)
        self._provider_popup.itemAtIndex_(2).setEnabled_(False)
        self._provider_popup.selectItemAtIndex_(0)
        view.addSubview_(self._provider_popup)

        # API Key
        key_label = self._make_label("API Key:", 20, 265, 140, 20,
                                      NSFont.systemFontOfSize_(13))
        view.addSubview_(key_label)

        self._api_key_field = NSTextField.alloc().initWithFrame_(
            NSMakeRect(160, 263, 260, 24)
        )
        self._api_key_field.setFont_(NSFont.monospacedSystemFontOfSize_weight_(11, 0.0))
        self._api_key_field.setStringValue_(config.get("deepl_api_key", ""))
        self._api_key_field.setPlaceholderString_("Enter DeepL API key")
        self._api_key_field.setTarget_(self)
        self._api_key_field.setAction_(objc.selector(self.apiKeyChanged_, signature=b"v@:@"))
        view.addSubview_(self._api_key_field)

        # Primary target language
        lang_label = self._make_label("Primary target:", 20, 228, 140, 20,
                                       NSFont.systemFontOfSize_(13))
        view.addSubview_(lang_label)

        self._lang_popup = NSPopUpButton.alloc().initWithFrame_pullsDown_(
            NSMakeRect(160, 225, 100, 26), False
        )
        self._lang_popup.addItemWithTitle_("RU")
        self._lang_popup.addItemWithTitle_("EN")
        current_lang = config.get("target_language_primary", "RU")
        if current_lang == "EN":
            self._lang_popup.selectItemAtIndex_(1)
        else:
            self._lang_popup.selectItemAtIndex_(0)
        self._lang_popup.setTarget_(self)
        self._lang_popup.setAction_(objc.selector(self.primaryLangChanged_, signature=b"v@:@"))
        view.addSubview_(self._lang_popup)

        # Auto RU↔EN toggle
        self._auto_toggle = NSButton.alloc().initWithFrame_(
            NSMakeRect(20, 190, 350, 22)
        )
        self._auto_toggle.setButtonType_(NSSwitchButton)
        self._auto_toggle.setTitle_("Auto RU↔EN (detect source language)")
        self._auto_toggle.setFont_(NSFont.systemFontOfSize_(13))
        auto_on = config.get("target_language_auto_ru_en", True)
        self._auto_toggle.setState_(NSOnState if auto_on else NSOffState)
        self._auto_toggle.setTarget_(self)
        self._auto_toggle.setAction_(objc.selector(self.autoLangToggled_, signature=b"v@:@"))
        view.addSubview_(self._auto_toggle)

        # Auto RU↔EN explanation
        auto_note = self._make_label(
            "When on: RU text → EN, EN text → RU, other → Primary target",
            20, 165, 400, 18, NSFont.systemFontOfSize_(11)
        )
        auto_note.setTextColor_(NSColor.secondaryLabelColor())
        view.addSubview_(auto_note)

        self._tab_view.addTabViewItem_(item)

    def apiKeyChanged_(self, sender):
        key = str(sender.stringValue())
        set_config_value("deepl_api_key", key)

    def primaryLangChanged_(self, sender):
        lang = str(sender.titleOfSelectedItem())
        set_config_value("target_language_primary", lang)

    def autoLangToggled_(self, sender):
        val = sender.state() == NSOnState
        set_config_value("target_language_auto_ru_en", val)

    # ---- Overlay Tab ----

    @objc.python_method
    def _build_overlay_tab(self):
        item = NSTabViewItem.alloc().initWithIdentifier_("overlay")
        item.setLabel_("Overlay")
        view = item.view()

        config = get_config()
        y = 300  # start from top

        # --- Dimming ---
        dim_label = self._make_label("Dimming:", 20, y, 100, 20,
                                      NSFont.systemFontOfSize_(13))
        view.addSubview_(dim_label)

        dimming_val = config.get("overlay_dimming", 0.10)
        self._dimming_slider = NSSlider.alloc().initWithFrame_(
            NSMakeRect(120, y - 2, 200, 22)
        )
        self._dimming_slider.setMinValue_(0.0)
        self._dimming_slider.setMaxValue_(0.30)
        self._dimming_slider.setFloatValue_(dimming_val)
        self._dimming_slider.setContinuous_(True)
        self._dimming_slider.setTarget_(self)
        self._dimming_slider.setAction_(objc.selector(self.dimmingChanged_, signature=b"v@:@"))
        view.addSubview_(self._dimming_slider)

        pct = int(dimming_val * 100)
        self._dimming_label = self._make_label(f"{pct}%", 330, y, 50, 20,
                                                NSFont.monospacedSystemFontOfSize_weight_(12, 0.0))
        view.addSubview_(self._dimming_label)

        y -= 40

        # --- Border ---
        self._border_toggle = NSButton.alloc().initWithFrame_(
            NSMakeRect(20, y, 150, 22)
        )
        self._border_toggle.setButtonType_(NSSwitchButton)
        self._border_toggle.setTitle_("Show border")
        self._border_toggle.setFont_(NSFont.systemFontOfSize_(13))
        border_on = config.get("overlay_border_enabled", True)
        self._border_toggle.setState_(NSOnState if border_on else NSOffState)
        self._border_toggle.setTarget_(self)
        self._border_toggle.setAction_(objc.selector(self.borderToggled_, signature=b"v@:@"))
        view.addSubview_(self._border_toggle)

        border_color_label = self._make_label("Color:", 180, y, 50, 20,
                                               NSFont.systemFontOfSize_(12))
        view.addSubview_(border_color_label)

        border_hex = config.get("overlay_border_color", "#00C2FF")
        self._border_color_well = NSColorWell.alloc().initWithFrame_(
            NSMakeRect(230, y - 2, 44, 26)
        )
        self._border_color_well.setColor_(_hex_to_nscolor(border_hex))
        self._border_color_well.setTarget_(self)
        self._border_color_well.setAction_(objc.selector(self.borderColorChanged_, signature=b"v@:@"))
        self._border_color_well.setEnabled_(border_on)
        view.addSubview_(self._border_color_well)

        y -= 40

        # --- Glow ---
        self._glow_toggle = NSButton.alloc().initWithFrame_(
            NSMakeRect(20, y, 150, 22)
        )
        self._glow_toggle.setButtonType_(NSSwitchButton)
        self._glow_toggle.setTitle_("Glow")
        self._glow_toggle.setFont_(NSFont.systemFontOfSize_(13))
        glow_on = config.get("overlay_glow_enabled", True)
        self._glow_toggle.setState_(NSOnState if glow_on else NSOffState)
        self._glow_toggle.setTarget_(self)
        self._glow_toggle.setAction_(objc.selector(self.glowToggled_, signature=b"v@:@"))
        self._glow_toggle.setEnabled_(border_on)
        view.addSubview_(self._glow_toggle)

        glow_color_label = self._make_label("Color:", 180, y, 50, 20,
                                             NSFont.systemFontOfSize_(12))
        view.addSubview_(glow_color_label)

        glow_hex = config.get("overlay_glow_color", "#00C2FF")
        self._glow_color_well = NSColorWell.alloc().initWithFrame_(
            NSMakeRect(230, y - 2, 44, 26)
        )
        self._glow_color_well.setColor_(_hex_to_nscolor(glow_hex))
        self._glow_color_well.setTarget_(self)
        self._glow_color_well.setAction_(objc.selector(self.glowColorChanged_, signature=b"v@:@"))
        self._glow_color_well.setEnabled_(border_on and glow_on)
        view.addSubview_(self._glow_color_well)

        y -= 30

        # Note
        overlay_note = self._make_label(
            "Changes apply immediately to the active overlay.",
            20, y, 400, 18, NSFont.systemFontOfSize_(11)
        )
        overlay_note.setTextColor_(NSColor.secondaryLabelColor())
        view.addSubview_(overlay_note)

        self._tab_view.addTabViewItem_(item)

    def dimmingChanged_(self, sender):
        val = sender.floatValue()
        # Clamp to 0.00..0.30
        val = max(0.0, min(0.30, val))
        set_config_value("overlay_dimming", round(val, 2))
        pct = int(val * 100)
        if self._dimming_label:
            self._dimming_label.setStringValue_(f"{pct}%")
        self._refresh_overlay()

    def borderToggled_(self, sender):
        val = sender.state() == NSOnState
        set_config_value("overlay_border_enabled", val)
        # Enable/disable dependent controls
        if self._border_color_well:
            self._border_color_well.setEnabled_(val)
        if self._glow_toggle:
            self._glow_toggle.setEnabled_(val)
        glow_on = val and (self._glow_toggle.state() == NSOnState if self._glow_toggle else False)
        if self._glow_color_well:
            self._glow_color_well.setEnabled_(glow_on)
        self._refresh_overlay()

    def borderColorChanged_(self, sender):
        hex_str = _nscolor_to_hex(sender.color())
        set_config_value("overlay_border_color", hex_str)
        self._refresh_overlay()

    def glowToggled_(self, sender):
        val = sender.state() == NSOnState
        set_config_value("overlay_glow_enabled", val)
        if self._glow_color_well:
            self._glow_color_well.setEnabled_(val)
        self._refresh_overlay()

    def glowColorChanged_(self, sender):
        hex_str = _nscolor_to_hex(sender.color())
        set_config_value("overlay_glow_color", hex_str)
        self._refresh_overlay()

    @objc.python_method
    def _refresh_overlay(self):
        """Live-refresh overlay visuals when Settings change."""
        overlay = SettingsWindow._overlay_ref
        if overlay is not None and hasattr(overlay, 'refreshOverlayStyle'):
            overlay.refreshOverlayStyle()

    # ---- App Language Tab ----

    @objc.python_method
    def _build_language_tab(self):
        item = NSTabViewItem.alloc().initWithIdentifier_("language")
        item.setLabel_("App Language")
        view = item.view()

        label = self._make_label("Coming soon", 0, 160, 440, 30,
                                  NSFont.systemFontOfSize_(16))
        label.setAlignment_(NSTextAlignmentCenter)
        label.setTextColor_(NSColor.secondaryLabelColor())
        view.addSubview_(label)

        self._tab_view.addTabViewItem_(item)

    # ---- Helpers ----

    @objc.python_method
    def _make_label(self, text, x, y, w, h, font):
        label = NSTextField.alloc().initWithFrame_(NSMakeRect(x, y, w, h))
        label.setStringValue_(text)
        label.setFont_(font)
        label.setAlignment_(NSTextAlignmentLeft)
        label.setBezeled_(False)
        label.setDrawsBackground_(False)
        label.setEditable_(False)
        label.setSelectable_(False)
        return label

    @objc.python_method
    def _refresh_values(self):
        """Refresh UI from current config."""
        config = get_config()
        if self._api_key_field:
            self._api_key_field.setStringValue_(config.get("deepl_api_key", ""))
        if self._lang_popup:
            lang = config.get("target_language_primary", "RU")
            self._lang_popup.selectItemAtIndex_(1 if lang == "EN" else 0)
        if self._auto_toggle:
            auto = config.get("target_language_auto_ru_en", True)
            self._auto_toggle.setState_(NSOnState if auto else NSOffState)
        if self._login_toggle:
            login = config.get("launch_at_login", False)
            self._login_toggle.setState_(NSOnState if login else NSOffState)
        if self._hk_capture_btn:
            hk1 = config.get("hotkey_capture", {})
            self._hk_capture_btn.setTitle_(
                format_hotkey(hk1.get("keycode", 49), hk1.get("modifiers", 2048))
            )
        # Overlay tab
        if self._dimming_slider:
            dim = config.get("overlay_dimming", 0.10)
            self._dimming_slider.setFloatValue_(dim)
            if self._dimming_label:
                self._dimming_label.setStringValue_(f"{int(dim * 100)}%")
        if self._border_toggle:
            border_on = config.get("overlay_border_enabled", True)
            self._border_toggle.setState_(NSOnState if border_on else NSOffState)
            if self._border_color_well:
                self._border_color_well.setEnabled_(border_on)
                self._border_color_well.setColor_(
                    _hex_to_nscolor(config.get("overlay_border_color", "#00C2FF"))
                )
            if self._glow_toggle:
                glow_on = config.get("overlay_glow_enabled", True)
                self._glow_toggle.setEnabled_(border_on)
                self._glow_toggle.setState_(NSOnState if glow_on else NSOffState)
                if self._glow_color_well:
                    self._glow_color_well.setEnabled_(border_on and glow_on)
                    self._glow_color_well.setColor_(
                        _hex_to_nscolor(config.get("overlay_glow_color", "#00C2FF"))
                    )
