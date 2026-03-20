"""Screen Recording permission checks.

Uses CGPreflightScreenCaptureAccess with a robust fallback:
check if we can see windows owned by other processes.
"""

import os
import objc
from Quartz import (
    CGPreflightScreenCaptureAccess,
    CGRequestScreenCaptureAccess,
    CGWindowListCopyWindowInfo,
    kCGWindowListOptionOnScreenOnly,
    kCGNullWindowID,
)
from AppKit import NSWorkspace, NSURL
from ApplicationServices import AXIsProcessTrusted, AXIsProcessTrustedWithOptions
import CoreFoundation


def check_screen_recording_permission():
    """Return True if the app can capture the screen."""
    # 1. Official API (macOS 10.15+)
    try:
        if CGPreflightScreenCaptureAccess():
            return True
    except Exception:
        pass

    # 2. Fallback: list on-screen windows and check if we see other apps.
    #    Without Screen Recording permission the list only contains our own
    #    windows plus generic Window Server entries.
    try:
        my_pid = os.getpid()
        window_list = CGWindowListCopyWindowInfo(
            kCGWindowListOptionOnScreenOnly, kCGNullWindowID
        )
        if window_list:
            for w in window_list:
                pid = w.get("kCGWindowOwnerPID", 0)
                name = w.get("kCGWindowOwnerName", "")
                # Skip our own process and Window Server
                if pid != my_pid and name not in ("Window Server", ""):
                    return True
    except Exception:
        pass

    return False


def request_screen_recording_permission():
    """Trigger the system permission prompt (one-shot)."""
    try:
        return CGRequestScreenCaptureAccess()
    except Exception:
        return False


def open_screen_recording_settings():
    """Open System Settings → Privacy & Security → Screen Recording."""
    url = NSURL.URLWithString_(
        "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"
    )
    NSWorkspace.sharedWorkspace().openURL_(url)


def check_accessibility_permission():
    """Return True if the app has Accessibility permissions (required for hotkeys)."""
    return AXIsProcessTrusted()


def request_accessibility_permission():
    """Trigger the system permission prompt for Accessibility."""
    options = {CoreFoundation.CFSTR("AXTrustedCheckOptionPrompt"): True}
    return AXIsProcessTrustedWithOptions(options)


def open_accessibility_settings():
    """Open System Settings → Privacy & Security → Accessibility."""
    url = NSURL.URLWithString_(
        "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"
    )
    NSWorkspace.sharedWorkspace().openURL_(url)
