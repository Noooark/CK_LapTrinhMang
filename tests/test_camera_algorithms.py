"""Regression cases for the DACS4 face, pose and phone algorithms."""
from pathlib import Path
from threading import Event
from time import monotonic, sleep
import unittest
from importlib.util import find_spec
from unittest.mock import Mock, patch

import numpy as np

from client.anti_cheat.camera_monitor import CameraEpisodes, CameraMonitor
from client.anti_cheat.face_detector import FaceDetector, HeadMeasurement, HeadPose, HeadPoseTracker
from client.anti_cheat.phone_detector import PhoneDetector, Scan


class HeadPoseTests(unittest.TestCase):
    def test_calibration_hysteresis_and_both_profiles(self):
        tracker = HeadPoseTracker()
        for i, (offset, expected) in enumerate([
            (None, HeadPose.UNAVAILABLE), (-.40, HeadPose.TURNED), (.48, HeadPose.TURNED),
            (.25, HeadPose.CALIBRATING), (.01, HeadPose.CALIBRATING), (.02, HeadPose.CALIBRATING),
            (0, HeadPose.CENTERED), (.15, HeadPose.CENTERED), (.26, HeadPose.TURNED),
            (.16, HeadPose.TURNED), (.10, HeadPose.CENTERED), (-.23, HeadPose.TURNED),
            (None, HeadPose.UNAVAILABLE), (.01, HeadPose.CENTERED),
        ]):
            measurement = None if offset is None else HeadMeasurement(offset, 0)
            self.assertEqual(tracker.update(measurement, i * .333), expected)

    def test_unstable_calibration_and_duplicates(self):
        tracker = HeadPoseTracker()
        for t, offset in [(0, .02), (0, .02), (.666, .14), (1, .13), (1, .13)]:
            self.assertEqual(tracker.update(HeadMeasurement(offset, 0), t), HeadPose.CALIBRATING)
        self.assertEqual(tracker.update(HeadMeasurement(.12, 0), 1.333), HeadPose.CENTERED)

    def test_landmarks_and_profile_count(self):
        face = [10, 10, 80, 80, 30, 30, 70, 30, 50, 50, 35, 70, 65, 70, .95]
        def analyze(*rows):
            return FaceDetector._count(np.asarray(rows, dtype=np.float32), 100, 100)

        self.assertEqual(analyze(face), (1, HeadMeasurement(0, 0)))
        self.assertEqual(analyze(face, face), (2, None))
        face[-1] = .75
        self.assertEqual(analyze(face), (0, HeadMeasurement(0, 0)))
        face[8] = 62
        self.assertEqual(analyze(face), (1, HeadMeasurement(.3, 0)))
        face[8] = 100
        self.assertEqual(analyze(face), (0, None))

    def test_tilt_with_no_nose_displacement_on_both_sides(self):
        for direction in (-1, 1):
            tracker = HeadPoseTracker()
            episodes = CameraEpisodes({"head_turn_confirmation_seconds": 4})
            # All five landmarks rotate together. The yaw-only signal stays zero.
            points = np.array([[-20, -20], [20, -20], [0, 0], [-15, 20], [15, 20]])
            events = []
            for t in range(10):
                angle = np.deg2rad(4 + (direction * 24 if t >= 3 else 0))
                c, s = np.cos(angle), np.sin(angle)
                rotated = points @ np.array([[c, s], [-s, c]]) + 50
                face = np.r_[10, 10, 80, 80, rotated.flatten(), .95]
                count, measurement = FaceDetector._count(face[None, :], 100, 100)
                self.assertEqual(count, 1)
                self.assertAlmostEqual(measurement.offset, 0)
                pose = tracker.update(measurement, t)
                event = episodes.sample_head(pose, t)
                if event:
                    events.append((t, event))
            self.assertEqual(events, [(7, ("CAMERA_HEAD_TURNED", 4, None))])

    def test_tilt_threshold_and_recovery_relative_to_camera(self):
        tracker = HeadPoseTracker()
        for t in range(3):
            tracker.update(HeadMeasurement(0, 6), t)
        for t, (angle, expected) in enumerate([
            (18, HeadPose.CENTERED), (21, HeadPose.TURNED),
            (17, HeadPose.TURNED), (16, HeadPose.CENTERED)
        ], 3):
            self.assertIs(tracker.update(HeadMeasurement(0, angle), t), expected)
        tracker = HeadPoseTracker()
        for t in range(6):
            self.assertIs(tracker.update(HeadMeasurement(0, -25), t), HeadPose.TURNED)

    @unittest.skipUnless(find_spec("cv2") and find_spec("matplotlib"), "requires OpenCV and sample photo")
    def test_yunet_tilt_with_sample_photo(self):
        import cv2
        import matplotlib

        photo = cv2.imread(str(Path(matplotlib.get_data_path()) / "sample_data/grace_hopper.jpg"))
        if photo is None:
            self.skipTest("Matplotlib sample photo not installed")
        detector = FaceDetector(cv2)
        self.assertIsNotNone(detector.yunet)
        h, w = photo.shape[:2]
        tracker = HeadPoseTracker()
        episodes = CameraEpisodes({"head_turn_confirmation_seconds": 4})
        events = []
        t = 0
        for angle, frames in [(0, 4), (8, 6), (-25, 7), (0, 3), (25, 7)]:
            matrix = cv2.getRotationMatrix2D((w/2, h/2), angle, 440/max(w, h))
            matrix[:, 2] += np.array([240 - w/2, 240 - h/2])
            image = cv2.warpAffine(photo, matrix, (480, 480))
            for _ in range(frames):
                condition, count, measurement = detector.observe(image)
                self.assertEqual((condition, count), (None, 1))
                event = episodes.sample_head(tracker.update(measurement, t), t)
                if event:
                    events.append((angle, event))
                t += 1
        self.assertEqual(events, [(angle, ("CAMERA_HEAD_TURNED", 4, None)) for angle in (-25, 25)])

    def test_one_alert_until_centered_for_a_second(self):
        episodes = CameraEpisodes({"head_turn_confirmation_seconds": 4})
        legacy = CameraEpisodes({})
        for t in range(13):
            pose = HeadPose.CENTERED if t in (6, 7) else HeadPose.TURNED
            event = episodes.sample_head(pose, t)
            self.assertEqual(event, ("CAMERA_HEAD_TURNED", 4, None) if t in (4, 12) else None)
            self.assertIsNone(episodes.sample_head(pose, t))
            self.assertIsNone(legacy.sample_head(pose, t))

    def test_landmark_grace_and_frame_gaps(self):
        for last, missing, end, expected in [(3.6, 3.9, 4.2, True), (3, 3.4, 4, False), (3, 3.6, 6, False)]:
            episodes = CameraEpisodes({"head_turn_confirmation_seconds": 4})
            for t in [0, 1, 2, 3, last]:
                self.assertIsNone(episodes.sample_head(HeadPose.TURNED, t))
            self.assertIsNone(episodes.sample_head(HeadPose.UNAVAILABLE, missing))
            self.assertEqual(bool(episodes.sample_head(HeadPose.TURNED, end)), expected)


class PhoneTests(unittest.TestCase):
    def setUp(self):
        self.cv = Mock()
        self.cv.dnn.readNetFromONNX.return_value.empty.return_value = False
        self.detector = PhoneDetector(self.cv)
        self.frame = np.zeros((480, 640, 3), dtype=np.uint8)

    def test_yolox_grid_decodes_fast_input_and_class(self):
        output = np.zeros((1, 4725, 85), dtype=np.float32)
        output[0, 3600 + 31, [0, 1, 4, 72]] = [.5, .5, 1, .65]
        self.detector.net.forward.return_value = output
        scan = self.detector._scan(self.frame[:, :480], True)
        self.assertTrue(scan.detected)
        self.assertEqual(scan.candidate, (32, 32))
        output[0, 3600 + 31, 5] = .7
        self.assertEqual(self.detector._scan(self.frame[:, :480], True), Scan())

    def test_weak_mirrored_edges_require_agreeing_positions(self):
        self.cv.flip.side_effect = lambda frame, axis: frame[:, ::-1]
        for x, expected in [(209, True), (25, False)]:
            self.detector._original = Mock(side_effect=[Scan(False, (100, 250), .20), Scan(False, (x, 255), .15)])
            self.assertEqual(self.detector._scan_edge(self.frame, "left"), expected)

    def test_bottom_confirmation_and_rotated_landscape(self):
        self.detector._motion_center = Mock(return_value=None)
        self.detector._original = Mock(side_effect=[
            Scan(False, (300, 400), .18, 2), Scan(False, (318, 412), .13, 2),
            Scan(False, (300, 400), .18, 2), Scan(), Scan(False, (79, 300), .14, .5),
        ])
        self.assertTrue(self.detector.sees_phone(self.frame, 0))
        self.assertTrue(self.detector.sees_phone(self.frame, .1))
        self.cv.rotate.assert_called_once_with(self.frame, self.cv.ROTATE_90_CLOCKWISE)

    def test_confirmed_motion_region_is_revisited(self):
        self.detector._motion_center = Mock(return_value=(320, 180))
        self.detector._fast = Mock(return_value=Scan())
        self.detector._detect_crop = Mock(side_effect=[True, True, False])
        self.assertTrue(self.detector.sees_phone(self.frame, 0))
        self.assertTrue(self.detector.sees_phone(self.frame, .1))
        self.assertFalse(self.detector.sees_phone(self.frame, .2))
        self.assertEqual(self.detector._fast.call_count, 2)
        self.assertIsNone(self.detector.confirmed_region)


class AnalyzerTests(unittest.TestCase):
    def test_slow_phone_analysis_does_not_block_faces_or_leak_preview_evidence(self):
        cv = Mock()
        preview = np.zeros((120, 160, 3), dtype=np.uint8)
        exam = np.ones_like(preview)
        device = cv.VideoCapture.return_value
        device.read.return_value = True, preview
        cv.cvtColor.side_effect = lambda frame, code: frame
        detector = Mock()
        detector.observe.return_value = (None, 1, HeadMeasurement(0, 25))
        started, resume = Event(), Event()

        def detect(frame, timestamp):
            if frame is preview:
                started.set()
                resume.wait(3)
            return True

        with patch("client.anti_cheat.camera_monitor.PhoneDetector") as phone:
            phone.return_value.sees_phone.side_effect = detect
            camera = CameraMonitor(cv=cv, detector_factory=lambda _: detector, phone_model=Path(__file__))
            self.addCleanup(camera.finished.wait, 3)
            self.addCleanup(camera.stop)
            self.addCleanup(resume.set)
            self.assertTrue(started.wait(2))
            device.read.return_value = True, exam
            camera.begin_exam(True, True)
            deadline = monotonic() + 2
            while camera.snapshot().evidence is not exam and monotonic() < deadline:
                sleep(.01)
            self.assertIs(camera.snapshot().evidence, exam)
            self.assertIs(camera.snapshot().head_pose, HeadPose.TURNED)
            self.assertEqual(camera.take_phone_samples(), ())
            resume.set()
            deadline = monotonic() + 2
            while not camera.snapshot().phone_detected and monotonic() < deadline:
                sleep(.01)
            samples = camera.take_phone_samples()
            self.assertTrue(samples)
            self.assertTrue(all(sample.evidence is exam for sample in samples))

    def test_dark_image_and_haar_fallback(self):
        cv = Mock()
        cv.error = RuntimeError
        cv.meanStdDev.return_value = np.array([25]), np.array([12])
        frame = np.zeros((120, 160, 3), dtype=np.uint8)
        cv.convertScaleAbs.return_value = frame
        with patch.dict("os.environ", QUIZ_FACE_MODEL="model.onnx", QUIZ_CAMERA_MIN_BRIGHTNESS="35",
                        QUIZ_CAMERA_MIN_CONTRAST="9"):
            detector = FaceDetector(cv)
        detector.yunet.detect.return_value = (1, None)
        self.assertEqual(detector.observe(frame), ("CAMERA_OBSTRUCTED", None, None))
        cv.convertScaleAbs.assert_called_once_with(frame, alpha=1.4)
        cv.data.haarcascades = ""
        cv.CascadeClassifier.return_value.empty.return_value = False
        cv.CascadeClassifier.return_value.detectMultiScale.return_value = [(0, 0, 60, 60)]
        detector.yunet.detect.side_effect = RuntimeError()
        with self.assertLogs("client.anti_cheat.face_detector", "WARNING"):
            self.assertEqual(detector.observe(frame), (None, 1, None))
        self.assertIsNone(detector.yunet)
