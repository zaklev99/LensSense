"""About window for LensSense."""

import objc
from AppKit import (
    NSWindow, NSView, NSColor, NSFont, NSTextField,
    NSWindowStyleMaskTitled, NSWindowStyleMaskClosable,
    NSBackingStoreBuffered, NSApplication,
    NSTextAlignmentCenter, NSLineBreakByWordWrapping,
    NSButton, NSBezelStyleRounded,
)
from Foundation import NSMakeRect, NSObject


class AboutWindow(NSWindow):
    """Simple About window."""

    _shared = None

    @classmethod
    def show(cls):
        """Show the About window (singleton)."""
        if cls._shared is None:
            cls._shared = cls.alloc().initAbout()
        cls._shared.center()
        cls._shared.makeKeyAndOrderFront_(None)
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)

    def initAbout(self):
        w, h = 320, 200
        self = objc.super(AboutWindow, self).initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, w, h),
            NSWindowStyleMaskTitled | NSWindowStyleMaskClosable,
            NSBackingStoreBuffered,
            False,
        )
        if self is None:
            return None

        self.setTitle_("About LensSense")
        self.setReleasedWhenClosed_(False)

        content = self.contentView()

        # App name
        name_label = self._make_label("LensSense", 0, 130, w, 36,
                                       NSFont.boldSystemFontOfSize_(24))
        content.addSubview_(name_label)

        # Version
        ver_label = self._make_label("version 0.7", 0, 100, w, 20,
                                      NSFont.systemFontOfSize_(14))
        ver_label.setTextColor_(NSColor.secondaryLabelColor())
        content.addSubview_(ver_label)

        # Author
        author_label = self._make_label("by Zaklev", 0, 70, w, 20,
                                         NSFont.systemFontOfSize_(13))
        author_label.setTextColor_(NSColor.tertiaryLabelColor())
        content.addSubview_(author_label)

        # Close button
        close_btn = NSButton.alloc().initWithFrame_(NSMakeRect((w - 80) / 2, 20, 80, 32))
        close_btn.setTitle_("Close")
        close_btn.setBezelStyle_(NSBezelStyleRounded)
        close_btn.setTarget_(self)
        close_btn.setAction_(objc.selector(self.closeWindow_, signature=b"v@:@"))
        content.addSubview_(close_btn)

        return self

    def closeWindow_(self, sender):
        self.orderOut_(None)

    @objc.python_method
    def _make_label(self, text, x, y, w, h, font):
        label = NSTextField.alloc().initWithFrame_(NSMakeRect(x, y, w, h))
        label.setStringValue_(text)
        label.setFont_(font)
        label.setAlignment_(NSTextAlignmentCenter)
        label.setBezeled_(False)
        label.setDrawsBackground_(False)
        label.setEditable_(False)
        label.setSelectable_(False)
        return label
