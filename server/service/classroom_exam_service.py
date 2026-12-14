from datetime import datetime, timedelta, timezone

from server.dao.classroom_exam_dao import ClassroomExamDAO
from server.service.proctoring_service import valid_id

QUIZ_TIMEZONE = timezone(timedelta(hours=7))
SCHEDULE_FORMAT = "%Y-%m-%d %H:%M"


def to_utc(value):
    try:
        local = datetime.strptime(value, SCHEDULE_FORMAT)
        if 1001 <= local.year <= 9998:
            return local.replace(tzinfo=QUIZ_TIMEZONE).astimezone(timezone.utc).replace(tzinfo=None)
    except (TypeError, ValueError, OverflowError):
        pass
    return None


def display_windows(rows):
    for row in rows:
        for key in ("opens_at", "closes_at"):
            utc = row.pop(key + "_utc")
            row[key] = utc.replace(tzinfo=timezone.utc).astimezone(QUIZ_TIMEZONE).strftime(SCHEDULE_FORMAT)
    return rows


class ClassroomExamService:
    @staticmethod
    def assign(data, user):
        exam_id = data.get("exam_id")
        classes = data.get("classroom_ids")
        if not valid_id(exam_id):
            return False, "Chọn đề thi cần giao.", None
        if (not isinstance(classes, list) or not 1 <= len(classes) <= 1000
                or any(not valid_id(classroom_id) for classroom_id in classes)):
            return False, "Chọn ít nhất một lớp hợp lệ.", None
        opens = to_utc(data.get("opens_at"))
        closes = to_utc(data.get("closes_at"))
        if opens is None or closes is None or opens >= closes:
            return False, "Nhập giờ mở và hạn nộp hợp lệ theo định dạng YYYY-MM-DD HH:MM.", None
        publish_scores_on_submit = data.get("publish_scores_on_submit", False)
        if not isinstance(publish_scores_on_submit, bool):
            return False, "Chọn cách công bố điểm hợp lệ.", None
        classes = sorted(set(classes))
        error = ClassroomExamDAO.assign(
            user["id"], exam_id, classes, opens, closes,
            publish_scores_on_submit=publish_scores_on_submit,
        )
        if error:
            return False, error, None
        return True, f"Đã giao đề cho {len(classes)} lớp.", None

    @staticmethod
    def teacher_list(user):
        return True, "", display_windows(ClassroomExamDAO.teacher_assignments(user["id"]))

    @staticmethod
    def progress(data, user):
        exam_id = data.get("exam_id")
        classroom_id = data.get("classroom_id")
        if not valid_id(exam_id) or not valid_id(classroom_id):
            return False, "Đề thi hoặc lớp không hợp lệ.", None
        rows = ClassroomExamDAO.teacher_progress(user["id"], exam_id, classroom_id)
        if rows is None:
            return False, "Bạn không phụ trách đề thi và lớp này.", None
        return True, "", rows

    @staticmethod
    def student_list(data, user, snapshot_days=None):
        classroom_id = data.get("classroom_id")
        if not valid_id(classroom_id):
            return False, "Lớp không hợp lệ.", None
        rows = ClassroomExamDAO.student_assignments(user["id"], classroom_id)
        if rows is None:
            return False, "Bạn chưa tham gia lớp này.", None
        for row in rows:
            row["snapshot_retention_days"] = snapshot_days if row["snapshot_enabled"] else None
        return True, "", display_windows(rows)
