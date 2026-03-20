"""Screen capture using Quartz/CoreGraphics."""

import Quartz
from AppKit import NSEvent, NSScreen
from Foundation import NSPoint


def capture_screen(display_id=None):
    """
    Capture the screen and return (CGImage, width, height).

    Args:
        display_id: CGDirectDisplayID, defaults to active display.

    Returns:
        Tuple of (CGImage, pixel_width, pixel_height) or (None, 0, 0) on failure.
    """
    if display_id is None:
        display_id = get_active_display_id()

    # Capture the entire screen at native (Retina) resolution
    image = Quartz.CGDisplayCreateImage(display_id)
    if image is None:
        # Fallback: try CGWindowListCreateImage for the full display bounds
        rect = Quartz.CGRectInfinite
        image = Quartz.CGWindowListCreateImage(
            rect,
            Quartz.kCGWindowListOptionOnScreenOnly,
            Quartz.kCGNullWindowID,
            Quartz.kCGWindowImageDefault,
        )

    if image is None:
        return None, 0, 0

    width = Quartz.CGImageGetWidth(image)
    height = Quartz.CGImageGetHeight(image)
    return image, width, height


def get_display_ids():
    """Return list of active display IDs."""
    max_displays = 16
    (err, display_ids, count) = Quartz.CGGetActiveDisplayList(max_displays, None, None)
    if err != 0:
        return [Quartz.CGMainDisplayID()]
    return list(display_ids[:count])


def get_active_display_id():
    """Return the CGDirectDisplayID of the screen containing the mouse cursor."""
    mouse_loc = NSEvent.mouseLocation()
    for screen in NSScreen.screens():
        if Quartz.CGRectContainsPoint(screen.frame(), mouse_loc):
            device_desc = screen.deviceDescription()
            screen_number = device_desc.objectForKey_("NSScreenNumber")
            if screen_number is not None:
                return screen_number.intValue()
    return Quartz.CGMainDisplayID()


def get_main_display_size():
    """Return (width, height) of main display in points."""
    display_id = Quartz.CGMainDisplayID()
    w = Quartz.CGDisplayPixelsWide(display_id)
    h = Quartz.CGDisplayPixelsHigh(display_id)
    return w, h


def get_display_backing_scale(display_id=None):
    """Return the backing scale factor for a display (2.0 for Retina)."""
    if display_id is None:
        display_id = Quartz.CGMainDisplayID()
    mode = Quartz.CGDisplayCopyDisplayMode(display_id)
    if mode is None:
        return 2.0
    pw = Quartz.CGDisplayModeGetPixelWidth(mode)
    lw = Quartz.CGDisplayModeGetWidth(mode)
    if lw == 0:
        return 2.0
    return pw / lw
