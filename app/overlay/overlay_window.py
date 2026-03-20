"""Fullscreen overlay window for displaying OCR results.

Features:
- Screenshot display with configurable dimming, border, and glow
- Word-level bounding boxes from OCR
- Double-click on word: select + translate
- Triple-click: select paragraph + translate
- Drag selection: rectangle to select lines (Shift adds, Cmd removes)
- Click on tooltip: copy translation + visual feedback
- Cmd+C: copy selected text
- Single click outside text/tooltip: close overlay
- ESC: close overlay
"""

import re
import objc
from AppKit import (
    NSWindow, NSView, NSColor, NSFont, NSMutableParagraphStyle,
    NSBezierPath, NSImage, NSBitmapImageRep, NSTextField,
    NSWindowStyleMaskBorderless, NSBackingStoreBuffered,
    NSFloatingWindowLevel, NSCompositingOperationSourceOver,
    NSTextAlignmentLeft, NSTextAlignmentCenter,
    NSLineBreakByWordWrapping,
    NSTrackingMouseMoved, NSTrackingActiveAlways, NSTrackingInVisibleRect,
    NSViewWidthSizable, NSViewHeightSizable,
    NSScreen, NSGraphicsContext, NSApplication,
)
from AppKit import (
    NSForegroundColorAttributeName, NSFontAttributeName,
    NSParagraphStyleAttributeName, NSEvent,
    NSCommandKeyMask, NSShiftKeyMask,
)
import Quartz
from Foundation import (
    NSMakeRect, NSMakePoint, NSMakeSize, NSObject, NSString,
    NSDictionary, NSAttributedString, NSTimer,
)

from app.capture.screen_capture import capture_screen, get_display_backing_scale
from app.ocr.text_recognizer import TextRecognizer
from app.translate.deepl_translator import DeepLTranslator
from app.clipboard.clipboard import copy_to_clipboard
from app.config.config import get_config, add_translated_words
from app.permissions import (
    check_screen_recording_permission,
    request_screen_recording_permission,
    open_screen_recording_settings,
)
from AppKit import NSAlert, NSAlertFirstButtonReturn


# --- Constants ---
PARAGRAPH_GAP_THRESHOLD = 1.5
LEFT_INDENT_THRESHOLD = 0.15
DRAG_THRESHOLD = 4.0  # px — minimum movement to count as drag
COPIED_FEEDBACK_DURATION = 1.2  # seconds

# Regex for detecting Cyrillic text
_CYRILLIC = re.compile(r'[А-Яа-яЁё]')
_LATIN = re.compile(r'[A-Za-z]')


def _hex_to_nscolor(hex_str, alpha=1.0):
    """Convert '#RRGGBB' hex string to NSColor."""
    hex_str = hex_str.lstrip('#')
    if len(hex_str) != 6:
        hex_str = "00C2FF"  # fallback neon
    r = int(hex_str[0:2], 16) / 255.0
    g = int(hex_str[2:4], 16) / 255.0
    b = int(hex_str[4:6], 16) / 255.0
    return NSColor.colorWithCalibratedRed_green_blue_alpha_(r, g, b, alpha)


class OverlayView(NSView):
    """Custom NSView that draws screenshot + dimming + border + glow + OCR boxes + tooltip."""

    def initWithFrame_(self, frame):
        self = objc.super(OverlayView, self).initWithFrame_(frame)
        if self is None:
            return None

        self._screenshot_image = None
        self._words = []
        self._lines = []
        self._paragraph_map = {}
        self._selected_indices = []  # indices into _words
        self._scale_x = 1.0
        self._scale_y = 1.0
        self._image_width = 0
        self._image_height = 0

        # Drag selection state
        self._is_dragging = False
        self._drag_start = None   # (x, y) in view coords
        self._drag_current = None
        self._drag_modifiers = 0

        # Tooltip state
        self._tooltip_text = None
        self._tooltip_rect = None  # anchor rect (selection area)
        self._tooltip_drawn_rect = None  # actual drawn tooltip NSRect
        self._tooltip_original_text = None  # for restoring after "Copied" feedback
        self._copied_timer = None

        return self

    def setScreenshot_width_height_(self, cg_image, width, height):
        self._image_width = width
        self._image_height = height
        ns_image = NSImage.alloc().initWithCGImage_size_(
            cg_image, NSMakeSize(width, height)
        )
        self._screenshot_image = ns_image
        frame = self.frame()
        if frame.size.width > 0 and frame.size.height > 0:
            self._scale_x = frame.size.width / width
            self._scale_y = frame.size.height / height
        self.setNeedsDisplay_(True)

    def setOCRResults_(self, results):
        self._words = results.get("words", [])
        self._lines = results.get("lines", [])
        self._paragraph_map = self._build_paragraph_map(self._lines)
        self.setNeedsDisplay_(True)

    @objc.python_method
    def _build_paragraph_map(self, lines):
        """Group lines into paragraphs by vertical proximity and left indent."""
        if not lines:
            return {}

        sorted_lines = sorted(lines, key=lambda ln: ln["bbox"][1])

        paragraph_id = 0
        para_map = {sorted_lines[0]["line_id"]: paragraph_id}

        for i in range(1, len(sorted_lines)):
            prev = sorted_lines[i - 1]
            curr = sorted_lines[i]

            prev_bottom = prev["bbox"][1] + prev["bbox"][3]
            curr_top = curr["bbox"][1]
            gap = curr_top - prev_bottom
            avg_height = (prev["bbox"][3] + curr["bbox"][3]) / 2.0

            left_diff = abs(prev["bbox"][0] - curr["bbox"][0])
            indent_threshold = self._image_width * LEFT_INDENT_THRESHOLD if self._image_width > 0 else 50

            prev_x_end = prev["bbox"][0] + prev["bbox"][2]
            curr_x_end = curr["bbox"][0] + curr["bbox"][2]
            x_overlap = min(prev_x_end, curr_x_end) - max(prev["bbox"][0], curr["bbox"][0])
            min_width = min(prev["bbox"][2], curr["bbox"][2])
            x_overlap_ratio = x_overlap / min_width if min_width > 0 else 0

            is_close = gap < avg_height * PARAGRAPH_GAP_THRESHOLD
            is_aligned = left_diff < indent_threshold and x_overlap_ratio > 0.2

            if is_close and is_aligned:
                para_map[curr["line_id"]] = paragraph_id
            else:
                paragraph_id += 1
                para_map[curr["line_id"]] = paragraph_id

        return para_map

    def setSelectedIndices_(self, indices):
        self._selected_indices = indices
        self.setNeedsDisplay_(True)

    def setTooltip_rect_(self, text, rect):
        self._tooltip_text = text
        self._tooltip_rect = rect
        self._tooltip_original_text = text
        self._tooltip_drawn_rect = None  # will be computed in drawRect_
        self.setNeedsDisplay_(True)

    def clearTooltip(self):
        self._tooltip_text = None
        self._tooltip_rect = None
        self._tooltip_drawn_rect = None
        self._tooltip_original_text = None
        if self._copied_timer is not None:
            self._copied_timer.invalidate()
            self._copied_timer = None
        self.setNeedsDisplay_(True)

    def isFlipped(self):
        return True

    # ---- Drawing ----

    def drawRect_(self, rect):
        context = NSGraphicsContext.currentContext()
        if context is None:
            return

        frame = self.frame()
        config = get_config()

        # 1. Black background
        NSColor.blackColor().set()
        NSBezierPath.fillRect_(frame)

        # 2. Screenshot
        if self._screenshot_image is not None:
            context.saveGraphicsState()
            transform = Quartz.CGAffineTransformMakeTranslation(0, frame.size.height)
            transform = Quartz.CGAffineTransformScale(transform, 1.0, -1.0)
            cg_ctx = context.CGContext()
            Quartz.CGContextConcatCTM(cg_ctx, transform)
            self._screenshot_image.drawInRect_fromRect_operation_fraction_(
                frame,
                NSMakeRect(0, 0, self._image_width, self._image_height),
                NSCompositingOperationSourceOver,
                1.0,
            )
            context.restoreGraphicsState()

        # 3. Dimming layer
        dimming = config.get("overlay_dimming", 0.10)
        if dimming > 0:
            NSColor.colorWithCalibratedRed_green_blue_alpha_(0.0, 0.0, 0.0, dimming).set()
            NSBezierPath.fillRect_(frame)

        # 4. Glow effect (under border, multiple soft layers)
        border_enabled = config.get("overlay_border_enabled", True)
        glow_enabled = config.get("overlay_glow_enabled", True)

        if border_enabled and glow_enabled:
            glow_hex = config.get("overlay_glow_color", "#00C2FF")
            glow_layers = [
                (12.0, 0.06),
                (8.0, 0.10),
                (5.0, 0.15),
                (3.0, 0.22),
            ]
            for width, alpha in glow_layers:
                glow_color = _hex_to_nscolor(glow_hex, alpha)
                glow_color.set()
                inset = width * 0.5
                glow_rect = NSMakeRect(inset, inset,
                                       frame.size.width - width,
                                       frame.size.height - width)
                glow_path = NSBezierPath.bezierPathWithRect_(glow_rect)
                glow_path.setLineWidth_(width)
                glow_path.stroke()

        # 5. Border
        if border_enabled:
            border_hex = config.get("overlay_border_color", "#00C2FF")
            border_color = _hex_to_nscolor(border_hex, 0.9)
            border_color.set()
            border_path = NSBezierPath.bezierPathWithRect_(frame)
            border_path.setLineWidth_(4.0)
            border_path.stroke()

        # 6. Selected word bounding boxes
        selected_set = set(self._selected_indices)
        for i, word in enumerate(self._words):
            if i not in selected_set:
                continue
            bbox = word["bbox"]
            x = bbox[0] * self._scale_x
            y = bbox[1] * self._scale_y
            w = bbox[2] * self._scale_x
            h = bbox[3] * self._scale_y
            box_rect = NSMakeRect(x, y, w, h)

            NSColor.colorWithCalibratedRed_green_blue_alpha_(0.0, 0.8, 1.0, 0.35).set()
            NSBezierPath.fillRect_(box_rect)
            NSColor.colorWithCalibratedRed_green_blue_alpha_(0.0, 0.8, 1.0, 0.9).set()
            path = NSBezierPath.bezierPathWithRect_(box_rect)
            path.setLineWidth_(2.0)
            path.stroke()

        # 7. Drag selection rectangle
        if self._is_dragging and self._drag_start and self._drag_current:
            dr = self._drag_rect()
            NSColor.colorWithCalibratedRed_green_blue_alpha_(0.2, 0.6, 1.0, 0.15).set()
            NSBezierPath.fillRect_(dr)
            NSColor.colorWithCalibratedRed_green_blue_alpha_(0.2, 0.6, 1.0, 0.7).set()
            dp = NSBezierPath.bezierPathWithRect_(dr)
            dp.setLineWidth_(1.5)
            dp.stroke()

        # 8. Tooltip
        if self._tooltip_text and self._tooltip_rect:
            self._draw_tooltip(context, frame)

    @objc.python_method
    def _drag_rect(self):
        s = self._drag_start
        c = self._drag_current
        x = min(s[0], c[0])
        y = min(s[1], c[1])
        w = abs(c[0] - s[0])
        h = abs(c[1] - s[1])
        return NSMakeRect(x, y, w, h)

    @objc.python_method
    def _draw_tooltip(self, context, frame):
        tr = self._tooltip_rect
        text = self._tooltip_text

        font = NSFont.systemFontOfSize_(14)
        para = NSMutableParagraphStyle.alloc().init()
        para.setLineBreakMode_(NSLineBreakByWordWrapping)
        para.setAlignment_(NSTextAlignmentLeft)

        attrs = NSDictionary.dictionaryWithObjects_forKeys_(
            [NSColor.whiteColor(), font, para],
            [NSForegroundColorAttributeName, NSFontAttributeName, NSParagraphStyleAttributeName],
        )
        ns_str = NSAttributedString.alloc().initWithString_attributes_(text, attrs)

        max_width = min(400, frame.size.width * 0.4)
        text_size = ns_str.boundingRectWithSize_options_(
            NSMakeSize(max_width, 1000), 1 << 0 | 1 << 1,
        ).size

        padding = 10
        tooltip_w = text_size.width + padding * 2
        tooltip_h = text_size.height + padding * 2

        tooltip_x = tr[0]
        tooltip_y = tr[1] + tr[3] + 6
        if tooltip_x + tooltip_w > frame.size.width:
            tooltip_x = frame.size.width - tooltip_w - 10
        if tooltip_x < 10:
            tooltip_x = 10
        if tooltip_y + tooltip_h > frame.size.height:
            tooltip_y = tr[1] - tooltip_h - 6

        tooltip_rect = NSMakeRect(tooltip_x, tooltip_y, tooltip_w, tooltip_h)

        # Store drawn rect for hit-testing
        self._tooltip_drawn_rect = (tooltip_x, tooltip_y, tooltip_w, tooltip_h)

        NSColor.colorWithCalibratedRed_green_blue_alpha_(0.08, 0.08, 0.12, 0.94).set()
        bg_path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            tooltip_rect, 8.0, 8.0
        )
        bg_path.fill()
        NSColor.colorWithCalibratedRed_green_blue_alpha_(0.3, 0.6, 1.0, 0.5).set()
        bg_path.setLineWidth_(1.0)
        bg_path.stroke()

        text_rect = NSMakeRect(
            tooltip_x + padding, tooltip_y + padding,
            text_size.width, text_size.height,
        )
        ns_str.drawInRect_(text_rect)

    # ---- Hit testing ----

    @objc.python_method
    def _hit_test_word(self, x, y):
        """Return index of word at (x, y) or -1."""
        for i, word in enumerate(self._words):
            bbox = word["bbox"]
            wx = bbox[0] * self._scale_x
            wy = bbox[1] * self._scale_y
            ww = bbox[2] * self._scale_x
            wh = bbox[3] * self._scale_y
            if wx <= x <= wx + ww and wy <= y <= wy + wh:
                return i
        return -1

    @objc.python_method
    def _hit_test_tooltip(self, x, y):
        """Return True if (x, y) is inside the actually drawn tooltip rect."""
        if self._tooltip_drawn_rect is not None:
            tr = self._tooltip_drawn_rect
            return tr[0] <= x <= tr[0] + tr[2] and tr[1] <= y <= tr[1] + tr[3]
        return False

    # ---- Mouse handlers ----

    def mouseDown_(self, event):
        location = self.convertPoint_fromView_(event.locationInWindow(), None)
        click_count = event.clickCount()
        modifiers = event.modifierFlags()

        # Check tooltip hit first — absorb the event so no drag/close starts
        if self._hit_test_tooltip(location.x, location.y):
            self._on_tooltip_clicked()
            return

        if click_count == 2:
            self._handle_double_click(location)
            return

        if click_count >= 3:
            self._handle_triple_click(location)
            return

        # Single click: start potential drag
        self._drag_start = (location.x, location.y)
        self._drag_current = (location.x, location.y)
        self._drag_modifiers = modifiers
        self._is_dragging = False

    def mouseDragged_(self, event):
        if self._drag_start is None:
            return
        location = self.convertPoint_fromView_(event.locationInWindow(), None)
        self._drag_current = (location.x, location.y)

        # Only activate drag if moved beyond threshold
        dx = abs(self._drag_current[0] - self._drag_start[0])
        dy = abs(self._drag_current[1] - self._drag_start[1])
        if dx > DRAG_THRESHOLD or dy > DRAG_THRESHOLD:
            self._is_dragging = True
            self.setNeedsDisplay_(True)

    def mouseUp_(self, event):
        if self._is_dragging and self._drag_start and self._drag_current:
            self._finalize_drag_selection()
        elif not self._is_dragging and event.clickCount() == 1:
            # Simple single click (no drag)
            loc = self.convertPoint_fromView_(event.locationInWindow(), None)

            # Tooltip already handled in mouseDown_, but double-check
            if self._hit_test_tooltip(loc.x, loc.y):
                pass  # already handled
            elif self._hit_test_word(loc.x, loc.y) >= 0:
                hit_word = self._hit_test_word(loc.x, loc.y)
                # Click on a word → select it (no translate on single click)
                self.setSelectedIndices_([hit_word])
                window = self.window()
                if window is not None and hasattr(window, '_update_selected_text'):
                    window._update_selected_text([hit_word])
                self.clearTooltip()
            else:
                # Click outside text and tooltip → close overlay
                window = self.window()
                if window is not None and hasattr(window, 'closeOverlay_'):
                    window.closeOverlay_(None)

        self._is_dragging = False
        self._drag_start = None
        self._drag_current = None
        self.setNeedsDisplay_(True)

    @objc.python_method
    def _on_tooltip_clicked(self):
        """Handle click on tooltip: copy translation, show 'Copied ✓' feedback."""
        if self._tooltip_original_text:
            copy_to_clipboard(self._tooltip_original_text)

        # Show feedback
        self._tooltip_text = "Copied ✓"
        self.setNeedsDisplay_(True)

        # Cancel any previous timer
        if self._copied_timer is not None:
            self._copied_timer.invalidate()

        # Restore original text after delay
        self._copied_timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            COPIED_FEEDBACK_DURATION, self, objc.selector(self.restoreTooltip_, signature=b"v@:@"), None, False
        )

    def restoreTooltip_(self, timer):
        """Restore tooltip to original translation text after 'Copied' feedback."""
        if self._tooltip_original_text:
            self._tooltip_text = self._tooltip_original_text
            self.setNeedsDisplay_(True)
        self._copied_timer = None

    @objc.python_method
    def _finalize_drag_selection(self):
        """Select all lines intersecting the drag rect."""
        dr = self._drag_rect()
        drx = dr.origin.x
        dry = dr.origin.y
        drw = dr.size.width
        drh = dr.size.height

        intersecting_line_ids = set()
        for line in self._lines:
            bbox = line["bbox"]
            lx = bbox[0] * self._scale_x
            ly = bbox[1] * self._scale_y
            lw = bbox[2] * self._scale_x
            lh = bbox[3] * self._scale_y

            if (lx < drx + drw and lx + lw > drx and
                    ly < dry + drh and ly + lh > dry):
                intersecting_line_ids.add(line["line_id"])

        new_indices = set(
            i for i, w in enumerate(self._words)
            if w["line_id"] in intersecting_line_ids
        )

        mods = self._drag_modifiers
        current = set(self._selected_indices)

        if mods & NSShiftKeyMask:
            result = current | new_indices
        elif mods & NSCommandKeyMask:
            result = current - new_indices
        else:
            result = new_indices

        self.setSelectedIndices_(list(result))

        window = self.window()
        if window is not None and hasattr(window, 'onDragSelected'):
            window.onDragSelected()

    @objc.python_method
    def _handle_double_click(self, location):
        click_x, click_y = location.x, location.y
        hit = self._hit_test_word(click_x, click_y)
        if hit >= 0:
            self.setSelectedIndices_([hit])
            window = self.window()
            if window is not None and hasattr(window, 'onWordSelected_'):
                window.onWordSelected_(hit)
        else:
            self.setSelectedIndices_([])
            self.clearTooltip()

    @objc.python_method
    def _handle_triple_click(self, location):
        click_x, click_y = location.x, location.y
        hit = self._hit_test_word(click_x, click_y)
        if hit >= 0:
            word = self._words[hit]
            target_line_id = word["line_id"]
            target_para_id = self._paragraph_map.get(target_line_id, -1)
            para_line_ids = set(
                lid for lid, pid in self._paragraph_map.items()
                if pid == target_para_id
            )
            para_indices = [
                j for j, wd in enumerate(self._words)
                if wd["line_id"] in para_line_ids
            ]
            self.setSelectedIndices_(para_indices)
            window = self.window()
            if window is not None and hasattr(window, 'onParagraphSelected_'):
                window.onParagraphSelected_(para_line_ids)
        else:
            self.setSelectedIndices_([])
            self.clearTooltip()


class OverlayWindow(NSWindow):
    """Fullscreen borderless overlay window."""

    def initWithScreen_(self, screen):
        if screen is None:
            screen = NSScreen.mainScreen()
        frame = screen.frame()

        self = objc.super(OverlayWindow, self).initWithContentRect_styleMask_backing_defer_(
            frame,
            NSWindowStyleMaskBorderless,
            NSBackingStoreBuffered,
            False,
        )
        if self is None:
            return None

        self.setLevel_(Quartz.CGShieldingWindowLevel())
        self.setOpaque_(True)
        self.setBackgroundColor_(NSColor.blackColor())
        # CanJoinAllSpaces (1<<0) | Stationary (1<<4) | FullScreenAuxiliary (1<<8)
        self.setCollectionBehavior_((1 << 0) | (1 << 4) | (1 << 8))
        self.setAcceptsMouseMovedEvents_(True)

        self._recognizer = TextRecognizer()
        config = get_config()
        self._translator = DeepLTranslator(
            api_key=config.get("deepl_api_key", ""),
        )
        self._cg_image = None
        self._ocr_results = {"words": [], "lines": []}
        self._selected_indices = []
        self._selected_text = ""

        self._overlay_view = OverlayView.alloc().initWithFrame_(frame)
        self.setContentView_(self._overlay_view)

        return self

    def canBecomeKeyWindow(self):
        return True

    def canBecomeMainWindow(self):
        return True

    def keyDown_(self, event):
        keycode = event.keyCode()
        modifiers = event.modifierFlags()

        if keycode == 53:  # ESC
            self.closeOverlay_(None)
        elif keycode == 8 and (modifiers & NSCommandKeyMask):  # Cmd+C
            self._copy_selected_text()
        else:
            objc.super(OverlayWindow, self).keyDown_(event)

    @objc.python_method
    def _copy_selected_text(self):
        if self._selected_text:
            copy_to_clipboard(self._selected_text)

    # --- Actions ---

    @objc.python_method
    def showAndCapture(self):
        """Capture screen and show overlay."""
        # Check permissions first
        if not check_screen_recording_permission():
            # Trigger system prompt if hasn't been shown
            request_screen_recording_permission()
            
            # Show explanation alert
            alert = NSAlert.alloc().init()
            alert.setMessageText_("LensSense needs Screen Recording permission")
            alert.setInformativeText_(
                "Please enable Screen Recording for LensSense in System Settings to capture text.\n\n"
                "Go to System Settings → Privacy & Security → Screen Recording."
            )
            alert.addButtonWithTitle_("Open Settings")
            alert.addButtonWithTitle_("Cancel")
            alert.setAlertStyle_(2)  # Critical
            
            response = alert.runModal()
            if response == 1000:  # First button (Open Settings)
                open_screen_recording_settings()
            
            # Abort capture
            return

        self._do_capture()

    @objc.python_method
    def refreshOverlayStyle(self):
        """Reload config and redraw overlay (called from Settings live)."""
        if self.isVisible():
            self._overlay_view.setNeedsDisplay_(True)

    @objc.python_method
    def _do_capture(self):
        # Reload translator with latest config
        config = get_config()
        self._translator = DeepLTranslator(
            api_key=config.get("deepl_api_key", ""),
        )

        cg_image, width, height = capture_screen()
        if cg_image is None:
            print("[LensSense] Screen capture failed. Check Screen Recording permission.")
            self.makeKeyAndOrderFront_(None)
            return

        self._cg_image = cg_image
        self._ocr_results = {"words": [], "lines": []}
        self._selected_indices = []
        self._selected_text = ""

        self._overlay_view.setScreenshot_width_height_(cg_image, width, height)
        self._overlay_view.setSelectedIndices_([])
        self._overlay_view.clearTooltip()

        self.makeKeyAndOrderFront_(None)
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)

        self._recognizer.recognize(cg_image, width, height, self._on_ocr_complete)

    def _on_ocr_complete(self, results):
        if not self.isVisible():
            return
        self._ocr_results = results
        self._overlay_view.setOCRResults_(results)

    @objc.python_method
    def _update_selected_text(self, indices):
        """Update selected text from word indices (no translate)."""
        words = self._ocr_results.get("words", [])
        self._selected_indices = indices
        selected_line_ids = set()
        for i in indices:
            if 0 <= i < len(words):
                selected_line_ids.add(words[i]["line_id"])
        lines = self._ocr_results.get("lines", [])
        selected_lines = sorted(
            [ln for ln in lines if ln["line_id"] in selected_line_ids],
            key=lambda ln: ln["bbox"][1]
        )
        self._selected_text = " ".join(ln["text"] for ln in selected_lines)

    def onWordSelected_(self, word_index):
        """Double-click on word → select + translate."""
        self._selected_indices = [word_index]
        words = self._ocr_results.get("words", [])
        if 0 <= word_index < len(words):
            self._selected_text = words[word_index]["text"]
            self._translate_and_show(self._selected_text, [word_index])

    def onParagraphSelected_(self, line_ids):
        """Triple-click → select paragraph + translate."""
        words = self._ocr_results.get("words", [])
        para_indices = [i for i, w in enumerate(words) if w["line_id"] in line_ids]
        self._selected_indices = para_indices

        lines = self._ocr_results.get("lines", [])
        para_lines = sorted(
            [ln for ln in lines if ln["line_id"] in line_ids],
            key=lambda ln: ln["bbox"][1]
        )
        para_text = " ".join(ln["text"] for ln in para_lines)
        self._selected_text = para_text
        if para_text:
            self._translate_and_show(para_text, para_indices)

    @objc.python_method
    def onDragSelected(self):
        """Called after drag selection completes → translate."""
        indices = self._overlay_view._selected_indices
        self._selected_indices = indices

        words = self._ocr_results.get("words", [])
        selected_line_ids = set()
        for i in indices:
            if 0 <= i < len(words):
                selected_line_ids.add(words[i]["line_id"])

        lines = self._ocr_results.get("lines", [])
        selected_lines = sorted(
            [ln for ln in lines if ln["line_id"] in selected_line_ids],
            key=lambda ln: ln["bbox"][1]
        )
        self._selected_text = "\n".join(ln["text"] for ln in selected_lines)

        if self._selected_text:
            self._translate_and_show(self._selected_text, indices)

    @objc.python_method
    def _guess_target_lang(self, text):
        """Quick heuristic guess for initial target language."""
        config = get_config()
        primary = config.get("target_language_primary", "RU")
        auto_ru_en = config.get("target_language_auto_ru_en", True)

        if not auto_ru_en:
            return primary

        # Count Cyrillic vs Latin characters
        cyrillic_count = len(_CYRILLIC.findall(text))
        latin_count = len(_LATIN.findall(text))

        if cyrillic_count > latin_count:
            return "EN"
        elif latin_count > cyrillic_count:
            return "RU"
        else:
            return primary

    @objc.python_method
    def _determine_target_from_detected(self, detected_lang, text):
        """Determine correct target based on DeepL detected_source_language."""
        config = get_config()
        primary = config.get("target_language_primary", "RU")
        auto_ru_en = config.get("target_language_auto_ru_en", True)

        if not auto_ru_en:
            return primary

        if detected_lang:
            detected = detected_lang.upper()
            if detected == "EN":
                return "RU"
            elif detected == "RU":
                return "EN"
            else:
                # Non-RU/EN source → use primary
                return primary

        # No detected language — fallback to heuristic for long enough text
        letter_count = len(_CYRILLIC.findall(text)) + len(_LATIN.findall(text))
        if letter_count >= 6:
            return self._guess_target_lang(text)

        return primary

    @objc.python_method
    def _translate_and_show(self, text, indices):
        if not self._translator.is_available:
            return
        anchor = self._compute_selection_rect(indices)
        self._pending_tooltip_anchor = anchor
        self._pending_translate_text = text
        self._pending_translate_indices = indices
        # Use heuristic for initial target guess
        target_lang = self._guess_target_lang(text)
        self._pending_initial_target = target_lang
        self._translator.translate(text, target_lang, self._on_translation_complete)

    @objc.python_method
    def _compute_selection_rect(self, indices):
        words = self._ocr_results.get("words", [])
        scale_x = self._overlay_view._scale_x
        scale_y = self._overlay_view._scale_y
        min_x = float('inf')
        min_y = float('inf')
        max_x = 0
        max_y = 0
        for i in indices:
            if 0 <= i < len(words):
                bbox = words[i]["bbox"]
                x = bbox[0] * scale_x
                y = bbox[1] * scale_y
                w = bbox[2] * scale_x
                h = bbox[3] * scale_y
                min_x = min(min_x, x)
                min_y = min(min_y, y)
                max_x = max(max_x, x + w)
                max_y = max(max_y, y + h)
        if min_x == float('inf'):
            return (0, 0, 100, 20)
        return (min_x, min_y, max_x - min_x, max_y - min_y)

    @objc.python_method
    def _on_translation_complete(self, translated, detected_lang, error):
        if error:
            print(f"[LensSense] Translation error: {error}")
            return
        if not translated:
            return
        if not hasattr(self, '_pending_tooltip_anchor'):
            return

        # Check if we need to retry with correct target
        # Only retry for RU/EN — for other languages accept the result
        if detected_lang and hasattr(self, '_pending_initial_target'):
            detected_upper = detected_lang.upper()
            initial_target = self._pending_initial_target

            # Only retry when detected source is RU or EN and matches our target
            if detected_upper in ("RU", "EN") and detected_upper == initial_target.upper():
                correct_target = self._determine_target_from_detected(
                    detected_lang,
                    getattr(self, '_pending_translate_text', '')
                )
                if correct_target != initial_target:
                    self._pending_initial_target = correct_target
                    self._translator.translate(
                        self._pending_translate_text,
                        correct_target,
                        self._on_retry_translation_complete
                    )
                    return

        # Track successfully translated words
        if hasattr(self, '_pending_translate_text') and self._pending_translate_text:
            word_count = len(self._pending_translate_text.split())
            add_translated_words(word_count)

        anchor = self._pending_tooltip_anchor
        self._overlay_view.setTooltip_rect_(translated, anchor)
        if detected_lang:
            print(f"[LensSense] Detected: {detected_lang} → target used")
            
        # Notify MenuBar to update stats
        delegate = NSApplication.sharedApplication().delegate()
        if delegate and hasattr(delegate, 'updateStats'):
            delegate.updateStats()

    @objc.python_method
    def _on_retry_translation_complete(self, translated, detected_lang, error):
        """Callback for retry translation (when initial guess was wrong)."""
        if error:
            print(f"[LensSense] Retry translation error: {error}")
            return
        if translated and hasattr(self, '_pending_tooltip_anchor'):
            anchor = self._pending_tooltip_anchor
            self._overlay_view.setTooltip_rect_(translated, anchor)
            if detected_lang:
                print(f"[LensSense] Retry detected: {detected_lang}")
                
            # Track successfully translated words
            if hasattr(self, '_pending_translate_text') and self._pending_translate_text:
                word_count = len(self._pending_translate_text.split())
                add_translated_words(word_count)
                
            # Notify MenuBar to update stats
            delegate = NSApplication.sharedApplication().delegate()
            if delegate and hasattr(delegate, 'updateStats'):
                delegate.updateStats()

    def closeOverlay_(self, sender):
        self._recognizer.cancel()
        self._translator.cancel()
        self.orderOut_(None)
        self._cg_image = None
        self._ocr_results = {"words": [], "lines": []}
        self._selected_indices = []
        self._selected_text = ""
        self._overlay_view.setSelectedIndices_([])
        self._overlay_view.setOCRResults_({"words": [], "lines": []})
        self._overlay_view._screenshot_image = None
        self._overlay_view.clearTooltip()
