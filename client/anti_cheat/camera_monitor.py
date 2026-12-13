"""Exclusive webcam capture with independent face and phone analyzers."""
from collections import deque
from dataclasses import dataclass, replace
import logging
from threading import Condition, Event, Lock, Thread
from time import monotonic

from common.snapshots import SNAPSHOT_EVENTS
from client.anti_cheat.camera_episodes import CameraEpisodes as CameraEpisodes
from client.anti_cheat.face_detector import FaceDetector, HeadPose, HeadPoseTracker
from client.anti_cheat.phone_detector import MODEL_PATH, PhoneDetector


DISCONNECTED = "CAMERA_DISCONNECTED"
MAX_FRAME_AGE = 2.5
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CameraSample:
    timestamp: float
    condition: str | None
    faces: int | None = None
    preview: object = None
    error: str | None = None
    device_index: int | None = None
    evidence: object = None
    phone_detected: bool | None = None
    head_pose: HeadPose = HeadPose.UNAVAILABLE
    preview_timestamp: float | None = None


@dataclass(frozen=True)
class PhoneSample:
    timestamp: float
    detected: bool | None
    evidence: object = None


@dataclass(frozen=True)
class _Frame:
    generation: int
    preview: bool
    timestamp: float
    pixels: object


class CameraMonitor:
    # Keep the device exclusive across a cancelled preview and a new preview.
    _device = Lock()

    def __init__(self, index=0, cv=None, detector_factory=FaceDetector, phone_model=MODEL_PATH):
        self.index = index
        self.cv = cv
        self.detector_factory = detector_factory
        self.phone_model = phone_model
        self.stopped = Event()
        self.finished = Event()
        self.changed = Event()
        self._condition = Condition()
        self._generation = 0
        self._frame = None
        self._preview_rgb = self._preview_time = None
        self.preview = True
        self.evidence_enabled = self.watch_head = self.snapshot_consent = False
        self.phone_available = False
        self._phone = None
        self._phone_samples = deque(maxlen=16)
        self.latest = CameraSample(monotonic(), DISCONNECTED)
        self.thread = Thread(target=self._run, daemon=True, name="exam-camera")
        self.thread.start()

    def _reset(self, message):
        self._generation += 1
        self._frame = self._preview_rgb = self._preview_time = self._phone = None
        self.latest = CameraSample(monotonic(), DISCONNECTED, error=message)
        self._phone_samples.clear()
        if not self.preview:
            self._phone_samples.append(PhoneSample(self.latest.timestamp, None))

    def retry(self, index):
        with self._condition:
            self.index = index
            self._reset("Đang kết nối lại camera…")
            self.changed.set()

    def begin_exam(self, evidence=False, watch_head=False):
        with self._condition:
            self.evidence_enabled = evidence
            self.watch_head = watch_head
            self.preview = False
            self._frame = self._preview_rgb = self._preview_time = self._phone = None
            self._phone_samples.clear()
            # Keep the face calibration, but never report pre-exam frames.
            self.latest = replace(self.latest, head_pose=HeadPose.UNAVAILABLE)

    def stop(self):
        with self._condition:
            self.stopped.set()
            self.changed.set()
            self._frame = self._preview_rgb = self._phone = None
            self._phone_samples.clear()
            self.latest = replace(self.latest, evidence=None)
            self._condition.notify_all()

    def snapshot(self):
        with self._condition:
            now = monotonic()
            sample = self.latest
            if now - sample.timestamp > MAX_FRAME_AGE:
                return CameraSample(now, DISCONNECTED, error=sample.error)
            phone = self._phone
            detected = phone.detected if phone and now - phone.timestamp <= MAX_FRAME_AGE else None
            return replace(sample, preview=self._preview_rgb, preview_timestamp=self._preview_time,
                           phone_detected=detected)

    def take_phone_samples(self):
        # Preserve intervening negative frames even when Tk polls slower than YOLOX.
        with self._condition:
            samples = tuple(self._phone_samples)
            self._phone_samples.clear()
            return samples

    def _fail(self, error):
        logger.exception("Camera failed")
        with self._condition:
            if not self.stopped.is_set():
                self._reset(f"Không thể khởi chạy camera ({type(error).__name__}). "
                            "Kiểm tra OpenCV, thiết bị và quyền truy cập.")
                self.stop()

    def _run(self):
        try:
            if self.cv is None:
                import cv2
                self.cv = cv2
            Thread(target=self._analyze_faces, daemon=True, name="camera-faces").start()
            if self.phone_model is not None and self.phone_model.is_file():
                Thread(target=self._analyze_phone, daemon=True, name="camera-phone").start()
            while not self.stopped.is_set():
                if self._device.acquire(timeout=.2):
                    try:
                        self._capture()
                    finally:
                        self._device.release()
                    return
        except Exception as exc:
            self._fail(exc)
        finally:
            self.finished.set()

    def _resize(self, frame):
        h, w = frame.shape[:2]
        scale = 480 / max(w, h)
        if scale >= 1:
            return frame
        return self.cv.resize(frame, (max(1, int(w*scale + .5)), max(1, int(h*scale + .5))))

    def _rgb(self, frame):
        return self.cv.cvtColor(frame, self.cv.COLOR_BGR2RGB)

    def _capture(self):
        while not self.stopped.is_set():
            with self._condition:
                if self.stopped.is_set():
                    return
                self.changed.clear()
                generation, index = self._generation, self.index
            capture = self.cv.VideoCapture(index)
            try:
                while not self.stopped.is_set() and not self.changed.is_set():
                    started = monotonic()
                    ok, pixels = capture.read() if capture.isOpened() else (False, None)
                    timestamp = monotonic()
                    if not ok or pixels is None or not all(pixels.shape[:2]):
                        with self._condition:
                            if generation == self._generation and not self.stopped.is_set():
                                self._reset("Không đọc được camera. Kiểm tra thiết bị và quyền truy cập.")
                        break
                    preview = self.preview
                    rgb = self._rgb(self._resize(pixels)) if preview else None
                    with self._condition:
                        if generation != self._generation or self.stopped.is_set():
                            break
                        if preview != self.preview:
                            continue
                        # VideoCapture.read() returns a new array. Both workers only read it.
                        self._frame = _Frame(generation, preview, timestamp, pixels)
                        self._preview_rgb, self._preview_time = rgb, timestamp if preview else None
                        self._condition.notify_all()
                    self.changed.wait(max(0, .033 - (monotonic() - started)))
            finally:
                capture.release()
            self.changed.wait(.9)

    def _frames(self, interval=0):
        # A slow inference skips intermediate frames instead of building a backlog.
        last = None
        while True:
            with self._condition:
                if self.stopped.is_set():
                    return
                frame = self._frame
                if frame is None or frame is last or (
                    last and frame.generation == last.generation and frame.preview == last.preview
                    and frame.timestamp - last.timestamp < interval
                ):
                    self._condition.wait()
                    continue
                last = frame
            yield frame

    def _current(self, frame):
        return (not self.stopped.is_set() and frame.generation == self._generation
                and frame.preview == self.preview and monotonic() - frame.timestamp <= MAX_FRAME_AGE)

    def _analyze_faces(self):
        try:
            detector = self.detector_factory(self.cv)
            generation = None
            for frame in self._frames(.333):
                if generation != frame.generation:
                    generation = frame.generation
                    head = HeadPoseTracker()
                resized = self._resize(frame.pixels)
                condition, faces, measurement = detector.observe(resized)
                pose = head.update(measurement, frame.timestamp)
                evidence = None
                if not frame.preview and self.evidence_enabled and (
                    condition in SNAPSHOT_EVENTS or self.watch_head and pose == HeadPose.TURNED
                ):
                    evidence = self._rgb(resized)
                with self._condition:
                    if self._current(frame):
                        self.latest = CameraSample(frame.timestamp, condition, faces,
                                                   device_index=self.index, evidence=evidence, head_pose=pose)
        except Exception as exc:
            self._fail(exc)

    def _analyze_phone(self):
        try:
            detector = PhoneDetector(self.cv, self.phone_model)
            self.phone_available = True
            source = None
            for frame in self._frames():
                if source != (frame.generation, frame.preview):
                    detector.reset()
                    source = (frame.generation, frame.preview)
                detected = detector.sees_phone(frame.pixels, frame.timestamp)
                evidence = None
                if not frame.preview and detected and self.evidence_enabled:
                    evidence = self._rgb(self._resize(frame.pixels))
                with self._condition:
                    if self._current(frame):
                        self._phone = PhoneSample(frame.timestamp, detected, evidence)
                        if not frame.preview:
                            self._phone_samples.append(self._phone)
        except Exception:
            logger.warning("Phone detection unavailable", exc_info=True)
        finally:
            self.phone_available = False
