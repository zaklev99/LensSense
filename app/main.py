"""LensSense — macOS On-Screen OCR App — Entry Point."""

import os
import sys

# Ensure the project root (parent of app/) is on sys.path so that
# `from app.xxx import ...` works both in dev mode and inside .app bundle.
_this_dir = os.path.dirname(os.path.abspath(__file__))
_project_root = os.path.dirname(_this_dir)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

import objc
from AppKit import NSApplication, NSObject, NSApp, NSApplicationActivationPolicyAccessory
from Foundation import NSObject
from PyObjCTools import AppHelper

from app.config.config import load_config, get_config
from app.ui.menubar import MenuBarController
from app.ui.about_window import AboutWindow
from app.ui.settings_window import SettingsWindow
from app.overlay.overlay_window import OverlayWindow
from app.hotkeys.hotkey_manager import HotkeyManager, format_hotkey
from app.permissions import (
    check_accessibility_permission,
    request_accessibility_permission,
    open_accessibility_settings
)
from AppKit import NSEvent, NSScreen, NSAlert
import Quartz


class AppDelegate(NSObject):
    """Main application delegate."""

    def init(self):
        self = objc.super(AppDelegate, self).init()
        if self is None:
            return None
        self._menubar = None
        self._overlay = None
        self._hotkey_manager = None
        return self

    def applicationDidFinishLaunching_(self, notification):
        """Called when the app has finished launching."""
        config = load_config()

        # Accessory app (menu bar only, no Dock icon)
        NSApp.setActivationPolicy_(NSApplicationActivationPolicyAccessory)

        # Create overlay window
        self._overlay = OverlayWindow.alloc().initWithScreen_(None)

        # Set up menu bar
        self._menubar = MenuBarController.alloc().init()
        self._menubar.set_callbacks(
            capture=self._on_capture,
            settings=self._on_settings,
            about=self._on_about,
            quit=self._on_quit,
        )
        self._menubar.setup()

        # Register global hotkey (single: capture)
        self._hotkey_manager = HotkeyManager()

        hk_capture = config.get("hotkey_capture", {})
        result = self._hotkey_manager.register(
            "capture",
            hk_capture.get("keycode", 49),
            hk_capture.get("modifiers", 2048),
            self._on_capture,
        )
        if result is True:
            print(f"[LensSense] Capture hotkey: {format_hotkey(hk_capture.get('keycode', 49), hk_capture.get('modifiers', 2048))}")
        else:
            print(f"[LensSense] Failed to register capture hotkey: {result}")

        # Check accessibility permissions and show alert UI if missing
        if not check_accessibility_permission():
            print("[LensSense] Accessibility permission is missing. Hotkeys won't work!")
            AppHelper.callAfter(self._show_accessibility_warning)

        print("[LensSense] Ready. Use menu bar 🔍 or press your hotkey.")

    @objc.python_method
    def _show_accessibility_warning(self):
        # Trigger the system prompt (may do nothing if historically denied)
        request_accessibility_permission()
        
        alert = NSAlert.alloc().init()
        alert.setMessageText_("LensSense needs Accessibility permission")
        alert.setInformativeText_(
            "To use your global hotkey (e.g., Option+Space), LensSense needs Accessibility permission.\n\n"
            "Go to System Settings → Privacy & Security → Accessibility and enable the toggle for LensSense."
        )
        alert.addButtonWithTitle_("Open Settings")
        alert.addButtonWithTitle_("Cancel")
        alert.setAlertStyle_(1) # Warning
        
        response = alert.runModal()
        if response == 1000:
            open_accessibility_settings()

    @objc.python_method
    def _on_capture(self):
        """Handle capture request."""
        if self._overlay and self._overlay.isVisible():
            self._overlay.closeOverlay_(None)
        else:
            # Move overlay to active screen
            mouse_loc = NSEvent.mouseLocation()
            target_screen = NSScreen.mainScreen()
            for screen in NSScreen.screens():
                if Quartz.CGRectContainsPoint(screen.frame(), mouse_loc):
                    target_screen = screen
                    break
            
            if self._overlay:
                self._overlay.setFrame_display_(target_screen.frame(), True)
                self._overlay.contentView().setFrame_(target_screen.frame())
                
            self._overlay.showAndCapture()
            
    @objc.python_method
    def updateStats(self):
        """Update stats in MenuBar."""
        if self._menubar and hasattr(self._menubar, 'update_stats'):
            self._menubar.update_stats()

    @objc.python_method
    def _on_settings(self):
        """Open settings window."""
        SettingsWindow.show(
            hotkey_manager=self._hotkey_manager,
            hotkey_callbacks={
                "capture": self._on_capture,
            },
            overlay=self._overlay,
        )

    @objc.python_method
    def _on_about(self):
        """Open about window."""
        AboutWindow.show()

    @objc.python_method
    def _on_quit(self):
        """Clean up before quit."""
        if self._overlay is not None:
            self._overlay.closeOverlay_(None)
        if self._hotkey_manager is not None:
            self._hotkey_manager.unregister_all()
        if self._menubar is not None:
            self._menubar.cleanup()

    def applicationWillTerminate_(self, notification):
        self._on_quit()


def main():
    """Launch the LensSense application."""
    app = NSApplication.sharedApplication()
    delegate = AppDelegate.alloc().init()
    app.setDelegate_(delegate)
    AppHelper.runEventLoop()


if __name__ == "__main__":
    main()
