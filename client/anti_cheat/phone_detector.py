"""DACS4's adaptive YOLOX phone detector. Coordinates use a 640px long side."""
from dataclasses import dataclass
import math
from os import getenv
from pathlib import Path
from time import monotonic


MODEL_PATH = Path(getenv("QUIZ_PHONE_MODEL", Path(__file__).resolve().parents[2]
                         / "models" / "object_detection_yolox_2022nov.onnx"))
PHONE_CLASS = 67
MODEL_SIZE = 640
FAST_SIZE = 480
STRIDES = (8, 16, 32)
PHONE_MIN_SCORE = .50
CANDIDATE_MIN_SCORE = .04
LANDSCAPE_ASPECT = 1.55
TIGHT_CROP, WIDE_CROP = 160, 208
ALTERNATE_INTERVAL = .420
ALTERNATES = ("edge", "edge", "detail", "edge", "mirrored", "edge", "rotated", "coverage")
EDGES = {
    "left_low": (0, .417, .396, 1),
    "bottom_right": (.292, .678, .927, 1),
    "right_low": (.604, .417, 1, 1),
    "left": (0, 0, .363, 1),
    "right": (.604, 0, 1, 1),
    "bottom_left": (.075, .678, .710, 1),
    "left_context": (0, .306, .513, 1),
    "right_context": (.488, .306, 1, 1),
}


@dataclass(frozen=True)
class Scan:
    detected: bool = False
    candidate: tuple[float, float] | None = None
    score: float = 0
    aspect: float = 0

    @property
    def landscape(self):
        return self.aspect >= LANDSCAPE_ASPECT


class PhoneDetector:
    def __init__(self, cv, path=MODEL_PATH):
        self.cv = cv
        self.net = cv.dnn.readNetFromONNX(str(path))
        if self.net.empty():
            raise RuntimeError("Empty YOLOX network")
        self.reset()

    def reset(self):
        self.quick_size = FAST_SIZE
        self.quick_checked = False
        self.preferred = self.active_edge = self.last_hint = None
        self.alternate_index = self.coverage_index = self.edge_index = 0
        self.last_edge_positive = self.last_hint_at = self.last_lower_at = 0
        self.last_lower_score = 0
        self.check_crop_next = self.clockwise = True
        self.recheck_lower = self.widened_hint = False
        self.last_region = self.confirmed_region = self.detailed_candidate = None
        self.previous_motion = None
        self.next_alternate = 0

    def sees_phone(self, frame, captured_at=None):
        now = monotonic() if captured_at is None else captured_at
        motion = self._motion_center(frame)
        # Revisit a successful region or orientation first on subsequent frames.
        if self.confirmed_region is not None:
            if self._detect_crop(frame, self.confirmed_region):
                return True
            self.confirmed_region = None
            return self._fast(frame).detected
        if self.preferred is not None:
            if self._alternate(frame, self.preferred):
                if self.preferred == "edge":
                    self.last_edge_positive = now
                return True
            if self.preferred == "edge" and now - self.last_edge_positive <= .650:
                return self._fast(frame).detected
            if self.preferred == "coverage":
                self.coverage_index = (self.coverage_index + 1) % 4
            self.preferred = None
            return self._fast(frame).detected

        original = self._fast(frame)
        if original.detected:
            self.detailed_candidate = None
            return True
        lower = self.quick_size != MODEL_SIZE and self._near_bottom(frame, original)
        if not lower:
            self.last_lower_score = 0
        if self.recheck_lower:
            self.recheck_lower = lower and self._check_bottom(frame, original, now)
            if lower:
                return self.recheck_lower

        verify = self.detailed_candidate is not None
        candidate = self.detailed_candidate or original.candidate or motion
        self.detailed_candidate = None
        if candidate is None:
            self.last_hint = None
        new_region = candidate is not None and (
            self.last_region is None or math.dist(candidate, self.last_region) >= TIGHT_CROP / 2)
        remaining = self.next_alternate - now
        check_new = self.check_crop_next and new_region and remaining <= ALTERNATE_INTERVAL - .180
        priority_score = .12 if original.landscape else .16
        prioritize_lower = lower and original.score >= priority_score and (
            not self.last_lower_score or now - self.last_lower_at >= .550
            or original.score - self.last_lower_score >= .06)
        if remaining > 0 and not (check_new or verify or prioritize_lower):
            return False

        # Spread additional inferences across frames while the scene is clear.
        self.next_alternate = now + ALTERNATE_INTERVAL
        if prioritize_lower or (self.check_crop_next and lower and not verify):
            self.check_crop_next = False
            self.recheck_lower = self._check_bottom(frame, original, now)
            return self.recheck_lower
        if candidate is not None and (self.check_crop_next or verify):
            self.check_crop_next = False
            self.last_region = candidate
            hint = self._edge_near(frame, motion) or self._edge_near(frame, candidate)
            if not verify and hint and (hint != self.last_hint or now - self.last_hint_at >= .850):
                self.widened_hint = hint == self.last_hint and not self.widened_hint
                self.last_hint, self.last_hint_at = hint, now
                if self.widened_hint and hint.startswith(("left", "right")):
                    hint = hint.split("_")[0] + "_context"
                if not self._scan_edge(frame, hint):
                    return False
                self.active_edge, self.last_edge_positive, self.preferred = hint, now, "edge"
                return True
            if not self._detect_crop(frame, candidate):
                return False
            self.confirmed_region = candidate
            return True

        self.check_crop_next = True
        mode = ALTERNATES[self.alternate_index]
        self.alternate_index = (self.alternate_index + 1) % len(ALTERNATES)
        if mode == "edge":
            self.active_edge = tuple(EDGES)[self.edge_index]
            self.edge_index = (self.edge_index + 1) % len(EDGES)
        if not self._alternate(frame, mode):
            if mode == "coverage":
                self.coverage_index = (self.coverage_index + 1) % 4
            return False
        self.preferred = mode
        if mode == "edge":
            self.last_edge_positive = now
        return True

    def _fast(self, frame):
        if not self.quick_checked:
            self.quick_checked = True
            try:
                return self._original(frame, self.quick_size)
            except self.cv.error:
                # Some OpenCV/model combinations require a fixed input shape.
                self.quick_size = MODEL_SIZE
        return self._original(frame, self.quick_size)

    def _original(self, frame, size, locate=True):
        import numpy as np

        resized = self._fit(frame, size)
        padded = np.full((size, size, 3), 114, dtype=np.uint8)
        padded[:resized.shape[0], :resized.shape[1]] = resized
        return self._scan(padded, locate)

    def _alternate(self, frame, mode):
        if mode == "edge":
            return self._scan_edge(frame, self.active_edge)
        if mode == "detail":
            detail = self._original(frame, MODEL_SIZE)
            self.detailed_candidate = None if detail.detected else detail.candidate
            return detail.detected
        if mode == "coverage":
            h, w = frame.shape[:2]
            width, height = (w * 2 + 2) // 3, (h * 2 + 2) // 3
            x = w - width if self.coverage_index % 2 else 0
            y = h - height if self.coverage_index >= 2 else 0
            return self._original(frame[y:y+height, x:x+width], self.quick_size, False).detected
        if mode == "mirrored":
            return self._original(self.cv.flip(frame, 1), self.quick_size, False).detected
        return self._scan(self._rotation_grid(self._deskew(frame)), False).detected

    @staticmethod
    def _edge_near(frame, point):
        if point is None:
            return None
        h, w = frame.shape[:2]
        scale = max(w, h) / MODEL_SIZE
        x, y = point[0] * scale / w, point[1] * scale / h
        if not (0 <= x < 1 and 0 <= y < 1):
            return None
        if x < .28:
            return "left_low" if y >= .62 else "left"
        if x > .72:
            return "right_low" if y >= .62 else "right"
        if y >= .72:
            return "bottom_right" if x >= .5 else "bottom_left"
        return None

    @staticmethod
    def _near_bottom(frame, scan):
        if scan.score < .10 or scan.candidate is None:
            return False
        h, w = frame.shape[:2]
        scale = MODEL_SIZE / max(w, h)
        x, y = scan.candidate
        return 0 <= x < w * scale and h * scale * .76 <= y < h * scale

    def _check_bottom(self, frame, original, now):
        self.last_lower_at, self.last_lower_score = now, original.score
        detail = self._original(frame, MODEL_SIZE)
        if detail.detected:
            self.detailed_candidate = None
            return True
        minimum = .30 if original.landscape and detail.landscape else .36
        matches = (self._near_bottom(frame, detail) and original.score + detail.score >= minimum
                   and math.dist(original.candidate, detail.candidate) <= MODEL_SIZE * .07)
        if not matches and original.landscape:
            matches = self._check_rotated(frame, original)
        self.detailed_candidate = None if matches else detail.candidate
        return matches

    def _check_rotated(self, frame, original):
        rotation = self.cv.ROTATE_90_CLOCKWISE if self.clockwise else self.cv.ROTATE_90_COUNTERCLOCKWISE
        check = self._original(self.cv.rotate(frame, rotation), self.quick_size)
        if (check.candidate and 0 < check.aspect < 1 / LANDSCAPE_ASPECT
                and check.score >= .10 and original.score + check.score >= .30):
            h, w = frame.shape[:2]
            scale = MODEL_SIZE / max(w, h)
            x, y = check.candidate
            restored = (y, (h - 1) * scale - x) if self.clockwise else ((w - 1) * scale - y, x)
            if math.dist(original.candidate, restored) <= MODEL_SIZE * .07:
                return True
        self.clockwise = not self.clockwise
        return False

    def _scan_edge(self, frame, edge):
        h, w = frame.shape[:2]
        x0, y0, x1, y1 = EDGES[edge]
        x, y = int(w*x0 + .5), int(h*y0 + .5)
        crop = frame[y:max(y+1, int(h*y1 + .5)), x:max(x+1, int(w*x1 + .5))]
        direct = self._original(crop, self.quick_size)
        if direct.detected:
            return True
        mirror = self._original(self.cv.flip(crop, 1), self.quick_size)
        if mirror.detected:
            return True
        if (not direct.candidate or not mirror.candidate or min(direct.score, mirror.score) < .12
                or direct.score + mirror.score < .34):
            return False
        # Two weak views must agree on the object's location after undoing the flip.
        h, w = crop.shape[:2]
        scale = MODEL_SIZE / max(w, h)
        a, b = direct.candidate, mirror.candidate
        return abs(a[0]+b[0]-w*scale) <= w*scale*.15 and abs(a[1]-b[1]) <= h*scale*.15

    def _motion_center(self, frame):
        import numpy as np

        small = self.cv.resize(frame, (32, 24), interpolation=self.cv.INTER_AREA)
        pixels = self.cv.cvtColor(small, self.cv.COLOR_BGR2GRAY)
        previous, self.previous_motion = self.previous_motion, pixels
        if previous is None:
            return None
        ys, xs = np.nonzero(self.cv.absdiff(pixels, previous) >= 22)
        if not 3 <= len(xs) <= pixels.size // 3:
            return None
        h, w = frame.shape[:2]
        scale = MODEL_SIZE / max(w, h)
        return (xs.mean() + .5)*w*scale/32, (ys.mean() + .5)*h*scale/24

    def _detect_crop(self, frame, candidate):
        h, w = frame.shape[:2]
        scale = max(w, h) / MODEL_SIZE
        x, y = candidate[0] * scale, candidate[1] * scale
        if not (0 <= x < w and 0 <= y < h):
            return False

        def crop(extent):
            size = max(1, int(extent * scale + .5))
            width, height = min(size, w), min(size, h)
            left = max(0, min(w - width, int(x) - width // 2))
            top = max(0, min(h - height, int(y) - height // 2))
            return frame[top:top+height, left:left+width]

        tight = crop(TIGHT_CROP)
        context = crop(WIDE_CROP) if min(x, y, w-x, h-y) < WIDE_CROP * scale / 2 else tight
        return self._scan(self._rotation_grid(context, tight), False).detected

    def _fit(self, frame, size):
        height, width = frame.shape[:2]
        scale = size / max(height, width)
        return self.cv.resize(frame, (max(1, int(width * scale)), max(1, int(height * scale))))

    def _rotation_grid(self, frame, tight=None):
        import numpy as np

        # Evaluate four orientations in one network pass.
        tile = MODEL_SIZE // 2
        grid = np.full((MODEL_SIZE, MODEL_SIZE, 3), 114, dtype=np.uint8)
        rotations = (None, self.cv.ROTATE_90_CLOCKWISE, self.cv.ROTATE_90_COUNTERCLOCKWISE, self.cv.ROTATE_180)
        for index, rotation in enumerate(rotations):
            view = frame if rotation is None else self.cv.rotate(frame if tight is None else tight, rotation)
            view = self._fit(view, tile)
            height, width = view.shape[:2]
            x = (index % 2) * tile + (tile - width) // 2
            y = (index // 2) * tile + (tile - height) // 2
            grid[y:y + height, x:x + width] = view
        return grid

    def _deskew(self, frame):
        import numpy as np

        height, width = frame.shape[:2]
        gray = self.cv.cvtColor(frame, self.cv.COLOR_BGR2GRAY)
        lines = self.cv.HoughLinesP(self.cv.Canny(gray, 35, 100), 1, np.pi / 180, 25,
                                   minLineLength=min(width, height) / 6, maxLineGap=8)
        if lines is None:
            return frame
        segments = lines[:, 0]
        dx = segments[:, 2] - segments[:, 0]
        dy = segments[:, 3] - segments[:, 1]
        lengths = np.hypot(dx, dy)
        angles = (np.degrees(np.arctan2(dy, dx)) + 45) % 90 - 45
        strongest = lengths.argmax()
        angle = angles[strongest]
        agreeing = np.abs((angles - angle + 45) % 90 - 45) <= 5
        if abs(angle) <= 5 or np.count_nonzero(agreeing & (lengths >= lengths[strongest] / 3)) < 2:
            return frame
        transform = self.cv.getRotationMatrix2D((width / 2, height / 2), float(angle), 1.2)
        return self.cv.warpAffine(frame, transform, (width, height), borderValue=(114, 114, 114))

    def _scan(self, image, locate):
        import numpy as np

        self.net.setInput(self.cv.dnn.blobFromImage(image, swapRB=True))
        rows = self.net.forward().reshape(-1, 85)
        size = image.shape[1]
        locate = locate and len(rows) == sum((size // s)**2 for s in STRIDES)
        scores = rows[:, 4] * rows[:, 5 + PHONE_CLASS]
        candidates = np.flatnonzero(scores >= (CANDIDATE_MIN_SCORE if locate else PHONE_MIN_SCORE))
        candidates = candidates[rows[candidates, 5:].argmax(axis=1) == PHONE_CLASS]
        if not len(candidates):
            return Scan()
        if not locate:
            return Scan(True, score=PHONE_MIN_SCORE)
        # As in DACS4, the last matching anchor wins a tie.
        candidates = candidates[::-1]
        index = int(candidates[scores[candidates].argmax()])
        score = float(scores[index])
        row = rows[index]
        aspect = np.exp(float(row[2]) - float(row[3]))
        return Scan(score >= PHONE_MIN_SCORE, self._anchor_center(row, index, size),
                    score, float(aspect) if math.isfinite(aspect) else 0)

    @staticmethod
    def _anchor_center(row, index, size):
        for stride in STRIDES:
            side = size // stride
            if index < side * side:
                scale = stride * MODEL_SIZE / size
                return (float(row[0]) + index % side) * scale, (float(row[1]) + index // side) * scale
            index -= side * side
        raise ValueError("Invalid YOLOX anchor")
