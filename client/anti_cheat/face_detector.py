"""YuNet face counting and head pose estimation, ported from DACS4."""
from dataclasses import dataclass
from enum import Enum
import logging
import math
from os import getenv
from pathlib import Path


MODEL_PATH = Path(__file__).resolve().parents[2] / "models" / "face_detection_yunet_2023mar.onnx"
logger = logging.getLogger(__name__)


class HeadPose(Enum):
    UNAVAILABLE = 0
    CALIBRATING = 1
    CENTERED = 2
    TURNED = 3


@dataclass(frozen=True)
class HeadMeasurement:
    offset: float  # Nose displacement along the eye axis, in eye spans.
    roll: float    # Eye-line angle relative to horizontal, in degrees.


class HeadPoseTracker:
    """Track turning and tilting independently around a stable neutral pose."""

    TILT_START = 15.0
    TILT_END = 10.0

    def __init__(self):
        self.baseline = None
        self.samples = 0
        self.turned = self.tilted = False

    def update(self, measurement, timestamp):
        if measurement is None:
            self.samples = 0
            self.turned = self.tilted = False
            return HeadPose.UNAVAILABLE
        offset, roll = measurement.offset, measurement.roll
        if self.baseline is None:
            # Never learn a sustained tilt as the student's normal position.
            if abs(roll) > self.TILT_END or abs(offset) > .16:
                self.samples = 0
                if abs(roll) >= self.TILT_START or abs(offset) >= .30:
                    return HeadPose.TURNED
                return HeadPose.CALIBRATING
            if (not self.samples or timestamp - self.last > 1.5
                    or max(self.high, offset) - min(self.low, offset) > .08
                    or max(self.high_roll, roll) - min(self.low_roll, roll) > 6):
                self.first = timestamp
                self.samples = self.total = self.roll_total = 0
                self.low = self.high = offset
                self.low_roll = self.high_roll = roll
            if not self.samples or timestamp > self.last:
                self.total += offset
                self.roll_total += roll
                self.low = min(self.low, offset)
                self.high = max(self.high, offset)
                self.low_roll = min(self.low_roll, roll)
                self.high_roll = max(self.high_roll, roll)
                self.last = timestamp
                self.samples += 1
            if self.samples < 3 or timestamp - self.first < .65:
                return HeadPose.CALIBRATING
            self.baseline = HeadMeasurement(self.total / self.samples, self.roll_total / self.samples)
        deviation = abs(offset - self.baseline.offset)
        tilt = abs(roll - self.baseline.roll)
        self.turned = deviation > .12 if self.turned else deviation >= .16
        self.tilted = tilt > self.TILT_END if self.tilted else tilt >= self.TILT_START
        return HeadPose.TURNED if self.turned or self.tilted else HeadPose.CENTERED


class FaceDetector:
    def __init__(self, cv):
        self.cv = cv
        self.minimum_brightness = self._threshold("QUIZ_CAMERA_MIN_BRIGHTNESS", 35)
        self.minimum_contrast = self._threshold("QUIZ_CAMERA_MIN_CONTRAST", 9)
        self.yunet = self.cascade = None
        model = getenv("QUIZ_FACE_MODEL", str(MODEL_PATH))
        if model:
            try:
                self.yunet = cv.FaceDetectorYN.create(model, "", (320, 320), .70, .3, 5000)
            except (AttributeError, OSError, RuntimeError, cv.error):
                logger.warning("Cannot load YuNet, using Haar Cascade", exc_info=True)

    @staticmethod
    def _threshold(name, default):
        try:
            value = int(getenv(name, str(default)))
        except ValueError:
            return default
        return value if 0 <= value <= 255 else default

    def observe(self, frame):
        """Return condition, face count and optional head measurements."""
        cv = self.cv
        gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
        mean, deviation = cv.meanStdDev(gray)
        if deviation.item() < self.minimum_contrast:
            return "CAMERA_OBSTRUCTED", None, None
        brightness = mean.item()
        if self.yunet is not None:
            try:
                if brightness < self.minimum_brightness:
                    gain = min(2, self.minimum_brightness / max(1, brightness))
                    frame = cv.convertScaleAbs(frame, alpha=gain)
                height, width = frame.shape[:2]
                self.yunet.setInputSize((width, height))
                _, faces = self.yunet.detect(frame)
                count, measurement = self._count(faces, width, height)
                return self._result(count, brightness, measurement)
            except (RuntimeError, ValueError, IndexError, cv.error):
                self.yunet = None
                logger.warning("YuNet analysis failed, using Haar Cascade", exc_info=True)
        if self.cascade is None:
            path = getenv("QUIZ_CAMERA_CASCADE", cv.data.haarcascades + "haarcascade_frontalface_default.xml")
            self.cascade = cv.CascadeClassifier(path)
            if self.cascade.empty():
                raise RuntimeError("OpenCV face cascade is unavailable")
        faces = self.cascade.detectMultiScale(
            cv.equalizeHist(gray), scaleFactor=1.1, minNeighbors=5, minSize=(32, 32),
        )
        return self._result(len(faces), brightness, None)

    def _result(self, count, brightness, measurement):
        if not count:
            if brightness < self.minimum_brightness:
                return "CAMERA_OBSTRUCTED", None, None
            return "CAMERA_NO_FACE", 0, measurement
        return "CAMERA_MULTIPLE_FACES" if count > 1 else None, count, measurement

    @classmethod
    def _count(cls, faces, width, height):
        if faces is None or not len(faces):
            return 0, None
        scores = faces[:, 14]
        count = int((scores >= .85).sum())
        measurement = None
        if count == 1 or len(faces) == 1:
            measurement = cls._head_measurement(faces[scores.argmax()], width, height)
            # A profile can retain reliable landmarks below the face-count threshold.
            if not count and measurement is not None and (
                abs(measurement.offset) >= .22 or abs(measurement.roll) >= HeadPoseTracker.TILT_START
            ):
                count = 1
        return count, measurement

    @staticmethod
    def _head_measurement(face, width, height):
        for i in range(4, 14, 2):
            if not (0 <= face[i] < width and 0 <= face[i+1] < height):
                return None
        x, _, w, _, ex, ey, fx, fy, nx, ny, mx, my, px, py = map(float, face[:14])
        dx, dy = fx - ex, fy - ey
        span_squared = dx*dx + dy*dy
        if span_squared < 16**2:
            if span_squared < 8**2 or w < 45 or abs((nx - x) / w - .5) < .22:
                return None
        # Project the nose displacement onto the eye axis to compensate for tilt.
        center_x = (ex + fx + mx + px) / 4
        center_y = (ey + fy + my + py) / 4
        offset = ((nx - center_x)*dx + (ny - center_y)*dy) / span_squared
        # Rotating the entire face leaves offset unchanged. Retain the eye-line
        # angle as a second signal for a tilt toward either shoulder.
        roll = math.degrees(math.atan2(dy, dx))
        if not math.isfinite(offset) or not math.isfinite(roll):
            return None
        return HeadMeasurement(offset, roll)
