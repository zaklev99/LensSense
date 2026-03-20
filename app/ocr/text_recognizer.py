"""OCR using Apple Vision framework VNRecognizeTextRequest."""

import re
import threading
import unicodedata
import objc
import Vision
import Quartz
from Foundation import NSObject, NSRange


# Regex: line contains at least one Latin or Cyrillic letter
_HAS_LETTER = re.compile(r'[A-Za-zА-Яа-яЁё]')
# Regex: entire string is emoji / symbols / pictographs / whitespace
_EMOJI_PATTERN = re.compile(
    r'^[\s\u2000-\u2FFF\uFE00-\uFE0F\u200D'
    r'\U0001F000-\U0001FAFF\u2600-\u27BF'
    r'\u2300-\u23FF\u25A0-\u25FF\u2700-\u27BF'
    r'\u2190-\u21FF\u2B05-\u2B07\u2934-\u2935'
    r'\u3030\u303D\uFE0F\u2764\u2122\u00A9\u00AE'
    r'\u2020-\u2027\u2030-\u205E'
    r'\u231A-\u231B\u23E9-\u23F3\u23F8-\u23FA'
    r'✕✖✗✘×\-–—•·…★☆●○◆◇]+$'
)


def _is_text_content(text):
    """Check if OCR result is real text (not emoji/icon/garbage).
    
    Returns True only if the text contains letters and is not
    pure emoji/symbols/UI-icons.
    """
    if not text or len(text.strip()) == 0:
        return False
    
    stripped = text.strip()
    
    # Must contain at least one letter (Latin or Cyrillic)
    if not _HAS_LETTER.search(stripped):
        return False
    
    # Single character without meaningful context
    if len(stripped) == 1:
        return False
    
    # If it matches pure emoji/symbols pattern → skip
    if _EMOJI_PATTERN.match(stripped):
        return False
    
    return True


class TextRecognizer:
    """Performs text recognition on a CGImage using Vision framework."""

    def __init__(self):
        self._cancel_flag = threading.Event()

    def recognize(self, cg_image, image_width, image_height, callback):
        """
        Run OCR on cg_image in a background thread.

        Args:
            cg_image: CGImageRef from screen capture.
            image_width: Pixel width of the image.
            image_height: Pixel height of the image.
            callback: Called on main thread with dict:
                      {
                        "words": [{"text", "bbox", "line_id"}],
                        "lines": [{"text", "bbox", "line_id"}]
                      }
                      bbox is (x, y, w, h) in image pixel coordinates (top-left origin).
        """
        self._cancel_flag.clear()
        t = threading.Thread(
            target=self._run_ocr,
            args=(cg_image, image_width, image_height, callback),
            daemon=True,
        )
        t.start()

    def cancel(self):
        """Signal cancellation of in-progress OCR."""
        self._cancel_flag.set()

    def _normalized_rect_to_pixels(self, rect, image_width, image_height):
        """Convert a normalized CGRect (bottom-left origin) to pixel coords (top-left origin)."""
        x = rect.origin.x * image_width
        y = (1.0 - rect.origin.y - rect.size.height) * image_height
        w = rect.size.width * image_width
        h = rect.size.height * image_height
        return (x, y, w, h)

    def _quad_to_pixel_rect(self, quad_obs, image_width, image_height):
        """Convert a VNRectangleObservation (quad) to a pixel rect (top-left origin)."""
        try:
            tl = quad_obs.topLeft()
            tr = quad_obs.topRight()
            bl = quad_obs.bottomLeft()
            br = quad_obs.bottomRight()

            xs = [tl.x, tr.x, bl.x, br.x]
            ys = [tl.y, tr.y, bl.y, br.y]

            min_x = min(xs) * image_width
            max_x = max(xs) * image_width
            min_y = (1.0 - max(ys)) * image_height
            max_y = (1.0 - min(ys)) * image_height

            return (min_x, min_y, max_x - min_x, max_y - min_y)
        except Exception:
            return None

    def _run_ocr(self, cg_image, image_width, image_height, callback):
        """Background thread: run VNRecognizeTextRequest."""
        from AppKit import NSApp

        words_list = []
        lines_list = []

        try:
            handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(
                cg_image, None
            )

            request = Vision.VNRecognizeTextRequest.alloc().init()
            request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
            request.setUsesLanguageCorrection_(True)

            error = None
            success, error = handler.performRequests_error_([request], None)

            if self._cancel_flag.is_set():
                return

            if not success or error is not None:
                self._deliver_results({"words": [], "lines": []}, callback)
                return

            observations = request.results()
            if observations is None:
                self._deliver_results({"words": [], "lines": []}, callback)
                return

            line_id = 0
            for obs in observations:
                if self._cancel_flag.is_set():
                    return

                candidates = obs.topCandidates_(1)
                if not candidates or len(candidates) == 0:
                    continue

                candidate = candidates[0]
                line_text = str(candidate.string())

                # --- Filter non-text content ---
                if not _is_text_content(line_text):
                    continue

                # Line bounding box
                line_bbox_norm = obs.boundingBox()
                line_bbox = self._normalized_rect_to_pixels(
                    line_bbox_norm, image_width, image_height
                )
                lines_list.append({
                    "text": line_text,
                    "bbox": line_bbox,
                    "line_id": line_id,
                })

                # Extract word-level bounding boxes
                self._extract_words(
                    candidate, line_text, line_id,
                    image_width, image_height, words_list
                )

                line_id += 1

        except Exception as e:
            print(f"[OCR] Error: {e}")
            import traceback
            traceback.print_exc()

        if not self._cancel_flag.is_set():
            self._deliver_results({"words": words_list, "lines": lines_list}, callback)

    def _extract_words(self, candidate, line_text, line_id,
                       image_width, image_height, words_list):
        """Extract word-level bounding boxes from a VNRecognizedText candidate."""
        for match in re.finditer(r'\S+', line_text):
            word = match.group()
            start_idx = match.start()
            end_idx = match.end()

            # Skip non-text words (emoji, single symbols, etc.)
            if not _is_text_content(word):
                # Allow single-char words if the whole line is valid text
                if len(word.strip()) == 1 and _HAS_LETTER.search(word):
                    pass  # single letter in a text line → keep
                else:
                    continue

            try:
                ns_range = NSRange(start_idx, end_idx - start_idx)
                box_obs, err = candidate.boundingBoxForRange_error_(ns_range, None)

                if box_obs is not None:
                    bbox = self._quad_to_pixel_rect(box_obs, image_width, image_height)
                    if bbox is not None:
                        words_list.append({
                            "text": word,
                            "bbox": bbox,
                            "line_id": line_id,
                        })
            except Exception as e:
                print(f"[OCR] Word bbox error for '{word}': {e}")
                continue

    def _deliver_results(self, results, callback):
        """Deliver results to callback on main thread."""
        from AppKit import NSApp, NSObject
        from PyObjCTools import AppHelper

        if self._cancel_flag.is_set():
            return

        AppHelper.callAfter(callback, results)
