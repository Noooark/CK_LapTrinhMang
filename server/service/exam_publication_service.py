from datetime import timedelta, timezone

from server.dao.exam_publication_dao import ExamPublicationDAO
from server.service.classroom_exam_service import QUIZ_TIMEZONE, SCHEDULE_FORMAT, to_utc
from server.service.proctoring_service import valid_id


class ExamPublicationService:
    @staticmethod
    def settings(data, user):
        exam_id = data.get("exam_id")
        if not valid_id(exam_id):
            return False, "Chọn đề cần công bố.", None
        exam = ExamPublicationDAO.settings(exam_id, user["id"])
        if not exam:
            return False, "Bạn không quản lý đề thi này.", None
        now = exam.pop("utc_now")
        for field in ("scores_at_utc", "answers_at_utc"):
            value = exam[field]
            exam[field.removesuffix("_at_utc") + "_published"] = bool(value and value <= now)
        for field in ("scores_at_utc", "answers_at_utc", "answers_from"):
            value = exam[field]
            if field == "answers_from" and (value.second or value.microsecond):
                value = value.replace(second=0, microsecond=0) + timedelta(minutes=1)
            exam[field] = (
                value.replace(tzinfo=timezone.utc).astimezone(QUIZ_TIMEZONE).strftime(SCHEDULE_FORMAT)
                if value else ""
            )
        return True, "", exam

    @staticmethod
    def save(data, user):
        exam_id = data.get("exam_id")
        if not valid_id(exam_id):
            return False, "Chọn đề cần công bố.", None
        changes = {}
        for key in ("scores_at", "answers_at"):
            if key in data:
                value = data[key]
                date = to_utc(value) if value != "" else None
                if value != "" and date is None:
                    return False, "Nhập thời điểm công bố theo định dạng YYYY-MM-DD HH:MM.", None
                changes[key + "_utc"] = date

        values = data.get("explanations", [])
        if not isinstance(values, list) or len(values) > 1000:
            return False, "Danh sách lời giải không hợp lệ.", None
        explanations = {}
        for item in values:
            if (not isinstance(item, dict) or not valid_id(item.get("question_id"))
                    or not isinstance(item.get("text"), str) or len(item["text"]) > 4000):
                return False, "Mỗi lời giải tối đa 4.000 ký tự.", None
            explanations[item["question_id"]] = item["text"].strip()
        error = ExamPublicationDAO.save(exam_id, user["id"], changes, explanations)
        if error:
            return False, error, None
        return True, "Đã lưu cài đặt công bố và lời giải.", None

    @staticmethod
    def student_review(data, user):
        result_id = data.get("result_id")
        if not valid_id(result_id):
            return False, "Mã kết quả không hợp lệ.", None
        review = ExamPublicationDAO.student_review(result_id, user["id"])
        if not review:
            return False, "Đáp án chưa được công bố hoặc bài nộp không thuộc tài khoản này.", None
        return True, "", review
