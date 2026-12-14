from server.database import DatabaseConnection


SCHEDULE_COLUMNS = (
    "sc.opens_at_utc, sc.closes_at_utc, "
    "CASE WHEN sc.exam_id IS NULL THEN NULL "
    "WHEN e.status = 'ENDED' OR UTC_TIMESTAMP(6) >= sc.closes_at_utc THEN 'CLOSED' "
    "WHEN UTC_TIMESTAMP(6) < sc.opens_at_utc THEN 'SCHEDULED' ELSE 'OPEN' END AS window_status"
)


class ClassroomExamDAO:
    @staticmethod
    def close_due():
        """Persist the scheduled cutoff even if the server was offline when it passed."""
        with DatabaseConnection() as connection, connection.cursor() as cursor:
            cursor.execute(
                "UPDATE exams e JOIN classroom_exam_schedules sc ON sc.exam_id = e.id "
                "SET e.status = 'ENDED', e.end_time = "
                "TIMESTAMPADD(SECOND, TIMESTAMPDIFF(SECOND, UTC_TIMESTAMP(), sc.closes_at_utc), NOW()) "
                "WHERE e.status = 'ACTIVE' AND sc.closes_at_utc <= UTC_TIMESTAMP()"
            )
            return cursor.rowcount

    @staticmethod
    def assign(teacher_id, exam_id, classroom_ids, opens, closes, *, publish_scores_on_submit=False):
        with DatabaseConnection() as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT status, duration_minutes FROM exams WHERE id = %s AND teacher_id = %s FOR UPDATE",
                (exam_id, teacher_id),
            )
            exam = cursor.fetchone()
            if not exam:
                return "Bạn không quản lý đề thi này."
            if exam["status"] != "DRAFT":
                return "Chỉ có thể giao đề đang ở trạng thái nháp."
            cursor.execute("SELECT 1 FROM exam_questions WHERE exam_id = %s LIMIT 1", (exam_id,))
            if not cursor.fetchone() or not exam["duration_minutes"] or exam["duration_minutes"] <= 0:
                return "Đề thi cần có câu hỏi và thời lượng hợp lệ."
            placeholders = ", ".join(["%s"] * len(classroom_ids))
            cursor.execute(
                "SELECT classroom_id FROM classroom_access "
                f"WHERE teacher_id = %s AND classroom_id IN ({placeholders}) ORDER BY classroom_id FOR UPDATE",
                (teacher_id, *classroom_ids),
            )
            if len(cursor.fetchall()) != len(classroom_ids):
                return "Bạn chỉ có thể giao đề cho các lớp mình phụ trách."
            cursor.execute(
                "INSERT INTO classroom_exam_schedules (exam_id, opens_at_utc, closes_at_utc) "
                "SELECT %s, %s, %s WHERE %s > UTC_TIMESTAMP(6)",
                (exam_id, opens, closes, closes),
            )
            if not cursor.rowcount:
                return "Hạn nộp phải ở sau thời điểm hiện tại."
            cursor.executemany(
                "INSERT INTO classroom_exam_targets (exam_id, classroom_id) VALUES (%s, %s)",
                [(exam_id, classroom_id) for classroom_id in classroom_ids],
            )
            if publish_scores_on_submit:
                cursor.execute(
                    "INSERT INTO classroom_exam_publications (exam_id, scores_at_utc) VALUES (%s, %s)",
                    (exam_id, opens),
                )
            cursor.execute("UPDATE exams SET status = 'ACTIVE' WHERE id = %s", (exam_id,))
            return None

    @staticmethod
    def teacher_assignments(teacher_id):
        with DatabaseConnection() as connection, connection.cursor() as cursor:
            cursor.execute(
                f"SELECT e.id, e.title, c.id AS classroom_id, c.name AS classroom_name, {SCHEDULE_COLUMNS} "
                "FROM classroom_exam_schedules sc JOIN exams e ON e.id = sc.exam_id "
                "JOIN classroom_exam_targets target ON target.exam_id = e.id "
                "JOIN classrooms c ON c.id = target.classroom_id "
                "JOIN classroom_access access ON access.classroom_id = c.id "
                "WHERE e.teacher_id = %s AND access.teacher_id = e.teacher_id "
                "ORDER BY sc.opens_at_utc DESC, c.name, c.id",
                (teacher_id,),
            )
            return cursor.fetchall()

    @staticmethod
    def teacher_progress(teacher_id, exam_id, classroom_id):
        with DatabaseConnection() as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM classroom_exam_targets target JOIN exams e ON e.id = target.exam_id "
                "JOIN classroom_access access ON access.classroom_id = target.classroom_id "
                "WHERE e.id = %s AND target.classroom_id = %s AND e.teacher_id = %s "
                "AND access.teacher_id = e.teacher_id",
                (exam_id, classroom_id, teacher_id),
            )
            if not cursor.fetchone():
                return None
            cursor.execute(
                "SELECT u.id, u.full_name, u.username, a.started_at, r.score, r.correct_count, r.total_questions, "
                "COALESCE(r.submitted_at, a.submitted_at) AS submitted_at, "
                "CASE WHEN r.id IS NOT NULL OR a.status = 'SUBMITTED' THEN 'SUBMITTED' "
                "WHEN a.id IS NULL THEN 'NOT_STARTED' "
                "WHEN NOW(6) >= a.deadline_at OR (e.status = 'ENDED' AND NOW(6) >= e.end_time) THEN 'EXPIRED' "
                "ELSE 'IN_PROGRESS' END AS progress "
                "FROM classroom_students m JOIN users u ON u.id = m.student_id "
                "JOIN exams e ON e.id = %s "
                "LEFT JOIN exam_attempts a ON a.exam_id = e.id AND a.student_id = u.id "
                "LEFT JOIN exam_results r ON r.exam_id = e.id AND r.student_id = u.id "
                "WHERE m.classroom_id = %s AND u.role = 'STUDENT' ORDER BY u.full_name, u.id",
                (exam_id, classroom_id),
            )
            return cursor.fetchall()

    @staticmethod
    def student_assignments(student_id, classroom_id):
        with DatabaseConnection() as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM classroom_students WHERE classroom_id = %s AND student_id = %s",
                (classroom_id, student_id),
            )
            if not cursor.fetchone():
                return None
            cursor.execute(
                f"SELECT e.id, e.title, e.duration_minutes, e.camera_required, e.snapshot_enabled, {SCHEDULE_COLUMNS}, "
                "CASE WHEN r.id IS NOT NULL OR a.status = 'SUBMITTED' THEN 'SUBMITTED' "
                "WHEN a.id IS NULL THEN 'NOT_STARTED' "
                "WHEN NOW(6) >= a.deadline_at OR e.status = 'ENDED' THEN 'EXPIRED' "
                "ELSE 'IN_PROGRESS' END AS progress "
                "FROM classroom_exam_targets target JOIN classroom_exam_schedules sc ON sc.exam_id = target.exam_id "
                "JOIN exams e ON e.id = target.exam_id "
                "JOIN classroom_access access ON access.classroom_id = target.classroom_id AND access.teacher_id = e.teacher_id "
                "LEFT JOIN exam_attempts a ON a.exam_id = e.id AND a.student_id = %s "
                "LEFT JOIN exam_results r ON r.exam_id = e.id AND r.student_id = %s "
                "WHERE target.classroom_id = %s ORDER BY sc.opens_at_utc DESC, e.id DESC",
                (student_id, student_id, classroom_id),
            )
            return cursor.fetchall()

    @staticmethod
    def student_window(cursor, exam_id, student_id):
        # Convert to the time base used by existing attempt timestamps.
        cursor.execute(
            "SELECT EXISTS (SELECT 1 FROM classroom_exam_targets target "
            "JOIN classroom_students m ON m.classroom_id = target.classroom_id "
            "JOIN classroom_access access ON access.classroom_id = target.classroom_id "
            "JOIN exams e ON e.id = target.exam_id AND e.teacher_id = access.teacher_id "
            "WHERE target.exam_id = sc.exam_id AND m.student_id = %s) AS is_member, "
            "UTC_TIMESTAMP(6) >= sc.opens_at_utc AS is_open, "
            "UTC_TIMESTAMP(6) < sc.closes_at_utc AS before_close, "
            "TIMESTAMPADD(MICROSECOND, TIMESTAMPDIFF(MICROSECOND, UTC_TIMESTAMP(6), sc.closes_at_utc), "
            "NOW(6)) AS local_deadline "
            "FROM classroom_exam_schedules sc WHERE sc.exam_id = %s",
            (student_id, exam_id),
        )
        return cursor.fetchone()
