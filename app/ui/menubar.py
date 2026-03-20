"""Menu bar (NSStatusBar) for LensSense."""

import objc
from AppKit import (
    NSStatusBar, NSMenu, NSMenuItem, NSApplication,
    NSVariableStatusItemLength, NSImage, NSObject,
    NSFont, NSColor, NSAttributedString, NSDictionary,
    NSForegroundColorAttributeName, NSFontAttributeName
)
from Foundation import NSObject
from app.config.config import get_translated_words, reset_translated_words


class MenuBarController(NSObject):
    """Creates and manages the menu bar status item."""

    def init(self):
        self = objc.super(MenuBarController, self).init()
        if self is None:
            return None
        self._capture_cb = None
        self._settings_cb = None
        self._about_cb = None
        self._quit_cb = None
        self._status_item = None
        
        self._total_item = None
        self._month_item = None
        
        return self

    @objc.python_method
    def set_callbacks(self, capture=None, settings=None, about=None, quit=None):
        """Set callbacks after init (pure Python method)."""
        self._capture_cb = capture
        self._settings_cb = settings
        self._about_cb = about
        self._quit_cb = quit

    def setup(self):
        """Create the status bar item and menu."""
        status_bar = NSStatusBar.systemStatusBar()
        self._status_item = status_bar.statusItemWithLength_(
            NSVariableStatusItemLength
        )

        button = self._status_item.button()
        button.setTitle_("🔍")
        button.setFont_(button.font().fontWithSize_(16))

        menu = NSMenu.alloc().init()

        # Capture Full Screen
        capture_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "Capture Full Screen", "captureScreen:", ""
        )
        capture_item.setTarget_(self)
        menu.addItem_(capture_item)

        menu.addItem_(NSMenuItem.separatorItem())

        # Settings…
        settings_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "Settings…", "openSettings:", ","
        )
        settings_item.setTarget_(self)
        menu.addItem_(settings_item)

        menu.addItem_(NSMenuItem.separatorItem())

        # Stats
        self._total_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("", None, "")
        self._total_item.setEnabled_(False)
        menu.addItem_(self._total_item)
        
        self._month_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("", None, "")
        self._month_item.setEnabled_(False)
        menu.addItem_(self._month_item)

        reset_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Reset Word Counters", "resetCounters:", "")
        reset_item.setTarget_(self)
        menu.addItem_(reset_item)

        menu.addItem_(NSMenuItem.separatorItem())

        # About LensSense
        about_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "About LensSense", "openAbout:", ""
        )
        about_item.setTarget_(self)
        menu.addItem_(about_item)

        menu.addItem_(NSMenuItem.separatorItem())

        # Quit LensSense
        quit_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "Quit LensSense", "quitApp:", "q"
        )
        quit_item.setTarget_(self)
        menu.addItem_(quit_item)

        self._status_item.setMenu_(menu)
        self.update_stats()

    @objc.python_method
    def update_stats(self):
        """Update the word count items in the menu bar."""
        if not self._total_item or not self._month_item:
            return
            
        total, month = get_translated_words()
        
        self._total_item.setTitle_(f"Total Words (All Time): {total}")
        self._month_item.setTitle_(f"Total Words (This Month): {month}")

    @objc.IBAction
    def captureScreen_(self, sender):
        if self._capture_cb:
            self._capture_cb()

    @objc.IBAction
    def openSettings_(self, sender):
        if self._settings_cb:
            self._settings_cb()

    @objc.IBAction
    def openAbout_(self, sender):
        if self._about_cb:
            self._about_cb()

    @objc.IBAction
    def quitApp_(self, sender):
        if self._quit_cb:
            self._quit_cb()
        NSApplication.sharedApplication().terminate_(None)

    @objc.IBAction
    def resetCounters_(self, sender):
        """Reset the word counters."""
        reset_translated_words()
        self.update_stats()

    def cleanup(self):
        """Remove status item."""
        if self._status_item:
            NSStatusBar.systemStatusBar().removeStatusItem_(self._status_item)
            self._status_item = None
