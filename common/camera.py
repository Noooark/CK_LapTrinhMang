"""Camera event metadata shared by the client and server."""

CAMERA_THRESHOLDS = {
    "CAMERA_NO_FACE": ("no_face_threshold_seconds", 10),
    "CAMERA_MULTIPLE_FACES": ("multiple_faces_threshold_seconds", 3),
    "CAMERA_DISCONNECTED": ("camera_disconnect_threshold_seconds", 5),
    "CAMERA_OBSTRUCTED": ("obstruction_threshold_seconds", 10),
}
CAMERA_RECOVERED = "CAMERA_RECOVERED"
CAMERA_PHONE_DETECTED = "CAMERA_PHONE_DETECTED"
CAMERA_HEAD_TURNED = "CAMERA_HEAD_TURNED"
PHONE_CONFIRMATION_FIELD = "phone_confirmation_seconds"
HEAD_TURN_CONFIRMATION_FIELD = "head_turn_confirmation_seconds"
PHONE_THRESHOLD_SECONDS = 0.2
HEAD_TURN_THRESHOLD_SECONDS = 4.0
# These alerts are independent of the camera's connection/face-count status.
CAMERA_ALERTS = {
    CAMERA_PHONE_DETECTED: (PHONE_CONFIRMATION_FIELD, PHONE_THRESHOLD_SECONDS),
    CAMERA_HEAD_TURNED: (HEAD_TURN_CONFIRMATION_FIELD, HEAD_TURN_THRESHOLD_SECONDS),
}
CAMERA_EVENTS = {*CAMERA_THRESHOLDS, CAMERA_RECOVERED, *CAMERA_ALERTS}
