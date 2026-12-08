from datetime import datetime, timedelta, timezone
from uuid import UUID

from server.dao.proctoring_dao import HEARTBEAT_TIMEOUT
from server.database import DatabaseConnection
from server.service.proctoring_service import valid_id


REPORT_STATUSES = {"OPEN", "IN_PROGRESS", "RESOLVED"}
PAGE_SIZE = 40
VIETNAM_TIME = timezone(timedelta(hours=7))
NO_ACCESS = (False, "Bạn không có quyền thực hiện thao tác này.", None)


def _active_role(cursor, user):
    cursor.execute("SELECT role FROM users WHERE id = %s AND is_active = TRUE", (user["id"],))
    row = cursor.fetchone()
    return row and row["role"] == user["role"]


def _report_id(value):
    return valid_id(value, 2**63 - 1)


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _local_times(row, *keys):
    for key in keys:
        value = row.pop(key + "_utc")
        row[key] = (
            value.replace(tzinfo=timezone.utc).astimezone(VIETNAM_TIME).strftime("%d/%m/%Y %H:%M:%S")
            if value else None
        )
    return row


REPORT_COLUMNS = (
    "r.id, r.title, r.status, r.created_at_utc, r.updated_at_utc, "
    "u.username AS reporter, r.reporter_role, e.title AS exam_title, c.name AS classroom_name"
)
REPORT_JOINS = (
    "FROM support_reports r JOIN users u ON u.id = r.reporter_id "
    "LEFT JOIN exams e ON e.id = r.exam_id LEFT JOIN classrooms c ON c.id = r.classroom_id "
)
STUDENT_ASSIGNMENTS = (
    "FROM classroom_exam_targets t JOIN classroom_students m ON m.classroom_id=t.classroom_id "
    "JOIN classrooms c ON c.id=t.classroom_id JOIN classroom_access a ON a.classroom_id=t.classroom_id "
    "JOIN exams e ON e.id=t.exam_id AND e.teacher_id=a.teacher_id WHERE m.student_id=%s "
)


class SupportService:
    @staticmethod
    def contexts(user):
        with DatabaseConnection() as db, db.cursor() as cur:
            if not _active_role(cur, user):
                return NO_ACCESS
            if user["role"] == "STUDENT":
                cur.execute(
                    "SELECT e.id AS exam_id, NULL AS classroom_id, e.title AS exam_title, "
                    "NULL AS classroom_name FROM exams e "
                    "JOIN (SELECT exam_id FROM exam_attempts WHERE student_id = %s UNION "
                    "SELECT exam_id FROM exam_results WHERE student_id = %s) own ON own.exam_id = e.id "
                    "UNION ALL SELECT e.id, c.id, e.title, c.name " + STUDENT_ASSIGNMENTS +
                    "ORDER BY exam_id DESC, classroom_id",
                    (user["id"], user["id"], user["id"]),
                )
            else:
                cur.execute(
                    "SELECT e.id AS exam_id, NULL AS classroom_id, e.title AS exam_title, NULL AS classroom_name "
                    "FROM exams e WHERE e.teacher_id = %s "
                    "UNION ALL SELECT NULL, c.id, NULL, c.name FROM classrooms c "
                    "JOIN classroom_access a ON a.classroom_id = c.id WHERE a.teacher_id = %s "
                    "UNION ALL SELECT e.id, c.id, e.title, c.name FROM classroom_exam_targets t "
                    "JOIN exams e ON e.id = t.exam_id JOIN classrooms c ON c.id = t.classroom_id "
                    "JOIN classroom_access a ON a.classroom_id = c.id "
                    "WHERE e.teacher_id = %s AND a.teacher_id = e.teacher_id ORDER BY exam_id DESC",
                    (user["id"], user["id"], user["id"]),
                )
            return True, "", cur.fetchall()

    @staticmethod
    def _valid_context(cur, user, exam_id, classroom_id):
        if user["role"] == "STUDENT":
            if classroom_id is not None:
                if exam_id is None:
                    return False
                cur.execute("SELECT 1 " + STUDENT_ASSIGNMENTS + "AND t.exam_id=%s AND t.classroom_id=%s",
                            (user["id"], exam_id, classroom_id))
                return cur.fetchone() is not None
            if exam_id is None:
                return True
            cur.execute(
                "SELECT 1 FROM exam_attempts WHERE exam_id=%s AND student_id=%s "
                "UNION ALL SELECT 1 FROM exam_results WHERE exam_id=%s AND student_id=%s LIMIT 1",
                (exam_id, user["id"], exam_id, user["id"]),
            )
            return cur.fetchone() is not None

        if exam_id is not None:
            cur.execute("SELECT 1 FROM exams WHERE id=%s AND teacher_id=%s", (exam_id, user["id"]))
            if not cur.fetchone():
                return False
        if classroom_id is not None:
            cur.execute("SELECT 1 FROM classroom_access WHERE classroom_id=%s AND teacher_id=%s",
                        (classroom_id, user["id"]))
            if not cur.fetchone():
                return False
        if exam_id is not None and classroom_id is not None:
            cur.execute("SELECT 1 FROM classroom_exam_targets WHERE exam_id=%s AND classroom_id=%s",
                        (exam_id, classroom_id))
            return cur.fetchone() is not None
        return True

    @staticmethod
    def create(data, user):
        title, description = _text(data.get("title")), _text(data.get("description"))
        if not 1 <= len(title) <= 120 or not 1 <= len(description) <= 3000:
            return False, "Nhập tiêu đề tối đa 120 ký tự và mô tả tối đa 3.000 ký tự.", None
        exam_id, classroom_id = data.get("exam_id"), data.get("classroom_id")
        if any(value is not None and not valid_id(value) for value in (exam_id, classroom_id)):
            return False, "Bài thi hoặc lớp được chọn không hợp lệ.", None
        try:
            request_key = str(UUID(data.get("request_key")))
        except (ValueError, TypeError, AttributeError):
            return False, "Mã gửi báo cáo không hợp lệ.", None
        with DatabaseConnection() as db, db.cursor() as cur:
            if not _active_role(cur, user) or not SupportService._valid_context(cur, user, exam_id, classroom_id):
                return NO_ACCESS
            cur.execute(
                "INSERT INTO support_reports (reporter_id, reporter_role, exam_id, classroom_id, request_key, "
                "title, description, created_at_utc, updated_at_utc) VALUES (%s,%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP(6),UTC_TIMESTAMP(6)) "
                "ON DUPLICATE KEY UPDATE id = LAST_INSERT_ID(id)",
                (user["id"], user["role"], exam_id, classroom_id, request_key, title, description),
            )
            return True, "Đã gửi báo cáo cho Admin.", {"id": cur.lastrowid}

    @staticmethod
    def list_reports(data, user):
        status, before = data.get("status"), data.get("before_id")
        if ((status is not None and (not isinstance(status, str) or status not in REPORT_STATUSES))
                or (before is not None and not _report_id(before))):
            return False, "Bộ lọc báo cáo không hợp lệ.", None
        reporter = None if user["role"] == "ADMIN" else user["id"]
        with DatabaseConnection() as db, db.cursor() as cur:
            if not _active_role(cur, user):
                return NO_ACCESS
            cur.execute(
                "SELECT " + REPORT_COLUMNS + " " + REPORT_JOINS +
                "WHERE (%s IS NULL OR r.reporter_id=%s) AND (%s IS NULL OR r.status=%s) "
                "AND (%s IS NULL OR r.id<%s) ORDER BY r.id DESC LIMIT %s",
                (reporter, reporter, status, status, before, before, PAGE_SIZE + 1),
            )
            rows = list(cur.fetchall())
        next_before = rows[PAGE_SIZE - 1]["id"] if len(rows) > PAGE_SIZE else None
        return True, "", {"rows": [_local_times(row, "created_at", "updated_at") for row in rows[:PAGE_SIZE]],
                          "next_before": next_before}

    @staticmethod
    def detail(data, user):
        report_id = data.get("report_id")
        if not _report_id(report_id):
            return False, "Chọn báo cáo cần xem.", None
        admin = user["role"] == "ADMIN"
        with DatabaseConnection() as db, db.cursor() as cur:
            if not _active_role(cur, user):
                return NO_ACCESS
            cur.execute(
                "SELECT " + REPORT_COLUMNS + ", r.reporter_id, r.exam_id, r.description, r.response, "
                "r.updated_at_utc AS revision, responder.username AS responder " + REPORT_JOINS +
                "LEFT JOIN users responder ON responder.id = r.responder_id "
                "WHERE r.id=%s AND (%s OR r.reporter_id=%s)",
                (report_id, admin, user["id"]),
            )
            report = cur.fetchone()
            if not report:
                return False, "Không tìm thấy báo cáo này.", None
            report["revision"] = report["revision"].isoformat(timespec="microseconds")
            if admin and report["exam_id"] and report["reporter_role"] == "STUDENT":
                cur.execute(
                    "SELECT a.id AS attempt_id, a.status AS attempt_status, "
                    "TIMESTAMPADD(SECOND, TIMESTAMPDIFF(SECOND, NOW(), UTC_TIMESTAMP()), a.last_heartbeat) "
                    "AS last_heartbeat_utc, "
                    "TIMESTAMPADD(SECOND, TIMESTAMPDIFF(SECOND, NOW(), UTC_TIMESTAMP()), r.submitted_at) "
                    "AS submitted_at_utc FROM exams e "
                    "LEFT JOIN exam_attempts a ON a.exam_id=e.id AND a.student_id=%s "
                    "LEFT JOIN exam_results r ON r.exam_id=e.id AND r.student_id=%s WHERE e.id=%s",
                    (report["reporter_id"], report["reporter_id"], report["exam_id"]),
                )
                attempt = cur.fetchone()
                if attempt:
                    report["attempt"] = _local_times(attempt, "last_heartbeat", "submitted_at")
        report.pop("reporter_id")
        return True, "", _local_times(report, "created_at", "updated_at")

    @staticmethod
    def update(data, user):
        if user["role"] != "ADMIN":
            return NO_ACCESS
        report_id, status, revision = data.get("report_id"), data.get("status"), data.get("revision")
        response = data.get("response")
        if (not _report_id(report_id) or not isinstance(status, str) or status not in REPORT_STATUSES
                or not isinstance(response, str) or len(response) > 3000 or not isinstance(revision, str)
                or len(revision) != 26):
            return False, "Trạng thái hoặc phản hồi không hợp lệ.", None
        try:
            expected = datetime.fromisoformat(revision)
        except ValueError:
            return False, "Phiên bản báo cáo không hợp lệ.", None
        if expected.tzinfo is not None:
            return False, "Phiên bản báo cáo không hợp lệ.", None
        message = response.strip()
        if status == "RESOLVED" and not message:
            return False, "Nhập phản hồi trước khi đánh dấu đã xử lý.", None
        with DatabaseConnection() as db, db.cursor() as cur:
            if not _active_role(cur, user):
                return NO_ACCESS
            cur.execute(
                "UPDATE support_reports SET status=%s, response=%s, responder_id=%s, "
                "updated_at_utc=UTC_TIMESTAMP(6) WHERE id=%s AND updated_at_utc=%s",
                (status, message or None, user["id"], report_id, expected),
            )
            if not cur.rowcount:
                return False, "Báo cáo đã thay đổi. Mở lại để xem thông tin mới nhất.", None
        return True, "Đã lưu phản hồi.", None

    @staticmethod
    def operations(user):
        if user["role"] != "ADMIN":
            return NO_ACCESS
        with DatabaseConnection() as db, db.cursor() as cur:
            if not _active_role(cur, user):
                return NO_ACCESS
            cur.execute(
                "SELECT COUNT(*) AS total FROM exams e LEFT JOIN classroom_exam_schedules sc ON sc.exam_id=e.id "
                "WHERE e.status='ACTIVE' AND (sc.exam_id IS NULL "
                "OR (sc.opens_at_utc <= UTC_TIMESTAMP(6) AND sc.closes_at_utc > UTC_TIMESTAMP(6)))"
            )
            active = cur.fetchone()["total"]
            cur.execute(
                "SELECT COUNT(*) AS total FROM exam_attempts a JOIN exams e ON e.id=a.exam_id "
                "LEFT JOIN classroom_exam_schedules sc ON sc.exam_id=e.id "
                "WHERE e.status='ACTIVE' AND (sc.exam_id IS NULL OR sc.closes_at_utc > UTC_TIMESTAMP(6)) "
                "AND a.deadline_at>NOW(6) AND a.status IN ('IN_PROGRESS','INTERRUPTED') "
                "AND a.last_heartbeat <= TIMESTAMPADD(SECOND,-%s,NOW(6))",
                (HEARTBEAT_TIMEOUT,),
            )
            disconnected = cur.fetchone()["total"]
            cur.execute("SELECT COUNT(*) AS total FROM exam_submission_failures "
                        "WHERE occurred_at_utc >= UTC_TIMESTAMP(6) - INTERVAL 24 HOUR")
            failed = cur.fetchone()["total"]
            cur.execute("SELECT status, COUNT(*) AS total FROM support_reports "
                        "WHERE status IN ('OPEN','IN_PROGRESS') GROUP BY status")
            open_counts = {row["status"]: row["total"] for row in cur.fetchall()}
            cur.execute("SELECT " + REPORT_COLUMNS + " " + REPORT_JOINS +
                        "WHERE r.status IN ('OPEN','IN_PROGRESS') ORDER BY r.id DESC LIMIT 8")
            recent_reports = [_local_times(row, "created_at", "updated_at") for row in cur.fetchall()]
        return True, "", {
            "active_exams": active, "disconnected_attempts": disconnected, "failed_submissions": failed,
            "open_reports": sum(open_counts.values()), "recent_reports": recent_reports,
        }
