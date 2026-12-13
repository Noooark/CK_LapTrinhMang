"""DACS4 camera episode timing. All timestamps are monotonic seconds."""
from common.camera import (
    CAMERA_HEAD_TURNED, CAMERA_PHONE_DETECTED, CAMERA_RECOVERED, CAMERA_THRESHOLDS,
    HEAD_TURN_CONFIRMATION_FIELD, PHONE_CONFIRMATION_FIELD,
)
from client.anti_cheat.face_detector import HeadPose


MAX_FRAME_GAP = 1.5
PHONE_REARM = .60
LANDMARK_GRACE = .85


class CameraEpisodes:
    def __init__(self, settings):
        self.thresholds = {
            event: settings.get(key, default)
            for event, (key, default) in CAMERA_THRESHOLDS.items()
        }
        # Legacy servers require 2 seconds for phones and cannot store head turns.
        self.phone_confirmation = settings.get(PHONE_CONFIRMATION_FIELD, 2)
        self.head_confirmation = settings.get(HEAD_TURN_CONFIRMATION_FIELD, 0)
        self.condition = self.since = self.alert = None
        self.phone_since = self.phone_clear_since = self.phone_last_frame = None
        self.phone_reported = False
        self.head_since = self.head_centered = self.head_last_frame = None
        self.last_turned = None
        self.head_reported = self.landmarks_missing = False

    def sample_phone(self, detected, timestamp):
        previous = self.phone_last_frame
        if previous is not None and timestamp <= previous:
            return None
        self.phone_last_frame = timestamp
        if detected is None or (previous is not None and timestamp - previous > MAX_FRAME_GAP):
            self.phone_since = self.phone_clear_since = None
        if detected is None:
            self.phone_reported = False
            return None
        if not detected:
            self.phone_since = None
            if self.phone_clear_since is None:
                self.phone_clear_since = timestamp
            if timestamp - self.phone_clear_since >= PHONE_REARM:
                self.phone_reported = False
            return None
        # A single missed frame must not rearm a reported episode.
        if (self.phone_clear_since is not None and previous > self.phone_clear_since
                and timestamp - self.phone_clear_since >= PHONE_REARM):
            self.phone_reported = False
        self.phone_clear_since = None
        if self.phone_since is None:
            self.phone_since = timestamp
        duration = timestamp - self.phone_since
        if not self.phone_reported and duration >= self.phone_confirmation:
            self.phone_reported = True
            return CAMERA_PHONE_DETECTED, duration, None
        return None

    def sample_head(self, pose, timestamp):
        if self.head_confirmation <= 0:
            return None
        if self.head_last_frame is not None:
            if timestamp <= self.head_last_frame:
                return None
            if timestamp - self.head_last_frame > MAX_FRAME_GAP:
                self.head_since = self.head_centered = None
        self.head_last_frame = timestamp
        missing = pose == HeadPose.UNAVAILABLE
        if (missing or self.landmarks_missing) and self.last_turned is not None:
            if timestamp - self.last_turned > LANDMARK_GRACE:
                self.head_since = None
        self.landmarks_missing = missing
        if missing:
            self.head_centered = None
            return None
        if pose != HeadPose.TURNED:
            self.head_since = None
            if pose == HeadPose.CENTERED:
                if self.head_centered is None:
                    self.head_centered = timestamp
                if timestamp - self.head_centered >= 1:
                    self.head_reported = False
            else:
                self.head_centered = None
            return None
        self.last_turned = timestamp
        self.head_centered = None
        if self.head_since is None:
            self.head_since = timestamp
        duration = timestamp - self.head_since
        if not self.head_reported and duration >= self.head_confirmation:
            self.head_reported = True
            return CAMERA_HEAD_TURNED, duration, None
        return None

    def sample(self, condition, faces, now):
        if self.since is None or self.condition != condition:
            self.condition, self.since = condition, now
        duration = now - self.since
        if condition is None:
            if self.alert and duration >= 1:
                self.alert = None
                return CAMERA_RECOVERED, None, None
        elif condition != self.alert and duration >= self.thresholds[condition]:
            self.alert = condition
            return condition, duration, faces if condition == "CAMERA_MULTIPLE_FACES" else None
        return None
