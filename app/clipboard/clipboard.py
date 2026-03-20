"""Clipboard operations using NSPasteboard."""

from AppKit import NSPasteboard, NSPasteboardTypeString


def copy_to_clipboard(text):
    """Copy text string to system clipboard."""
    pasteboard = NSPasteboard.generalPasteboard()
    pasteboard.clearContents()
    pasteboard.setString_forType_(text, NSPasteboardTypeString)
