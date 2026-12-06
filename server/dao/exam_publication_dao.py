import json

from server.dao.exam_dao import ExamDAO
from server.dao.proctoring_dao import SUBMIT_GRACE
from server.database import DatabaseConnection


class ExamPublicationDAO:
    @staticmethod
    def _teacher_exam(cur, exam_id, teacher_id, *, lock=False):
        cur.execute(
            "SELECT e.id, e.title, UTC_TIMESTAMP(6) AS utc_now, "
            "TIMESTAMPADD(SECOND, %s, LEAST(sc.closes_at_utc, "
            "COALESCE(TIMESTAMPADD(MICROSECOND, TIMESTAMPDIFF(MICROSECOND, NOW(6), e.end_time), "
            "UTC_TIMESTAMP(6)), sc.closes_at_utc))) AS answers_from, "
            "p.scores_at_utc, p.answers_at_utc "
            "FROM exams e JOIN classroom_exam_schedules sc ON sc.exam_id = e.id "
            "LEFT JOIN classroom_exam_publications p ON p.exam_id = e.id "
            "WHERE e.id = %s AND e.teacher_id = %s" + (" FOR UPDATE" if lock else ""),
            (SUBMIT_GRACE, exam_id, teacher_id),
        )
        return cur.fetchone()

    @staticmethod
    def settings(exam_id, teacher_id):
        with DatabaseConnection() as conn, conn.cursor() as cur:
            exam = ExamPublicationDAO._teacher_exam(cur, exam_id, teacher_id)
            if not exam:
                return None
            cur.execute(
                "SELECT q.id, q.content, q.correct_answer, ex.explanation "
                "FROM exam_questions eq JOIN questions q ON q.id = eq.question_id "
                "LEFT JOIN classroom_exam_explanations ex ON ex.exam_id = eq.exam_id AND ex.question_id = q.id "
                "WHERE eq.exam_id = %s ORDER BY eq.order_number", (exam_id,),
            )
            exam["questions"] = cur.fetchall()
            return exam

    @staticmethod
    def save(exam_id, teacher_id, changes, explanations):
        with DatabaseConnection() as conn, conn.cursor() as cur:
            exam = ExamPublicationDAO._teacher_exam(cur, exam_id, teacher_id, lock=True)
            if not exam:
                return "Bạn không quản lý đề thi này."
            now = exam["utc_now"]
            for key, requested in changes.items():
                current = exam[key]
                if current and current <= now:
                    if requested is not None and requested != current:
                        return "Nội dung này đã công bố."
                    continue
                earliest = max(now, exam["answers_from"]) if key == "answers_at_utc" else now
                if requested is not None and requested < earliest:
                    return "Giờ công bố đã qua hoặc vẫn còn thời gian làm bài và gửi bài."
                exam[key] = requested or earliest

            if explanations:
                cur.execute("SELECT question_id FROM exam_questions WHERE exam_id = %s", (exam_id,))
                if not explanations.keys() <= {row["question_id"] for row in cur.fetchall()}:
                    return "Danh sách câu hỏi của đề đã thay đổi. Vui lòng mở lại cài đặt."

            if changes:
                cur.execute(
                    "INSERT INTO classroom_exam_publications (exam_id, scores_at_utc, answers_at_utc) "
                    "VALUES (%s, %s, %s) ON DUPLICATE KEY UPDATE "
                    "scores_at_utc = VALUES(scores_at_utc), answers_at_utc = VALUES(answers_at_utc)",
                    (exam_id, exam["scores_at_utc"], exam["answers_at_utc"]),
                )
            for question_id, text in explanations.items():
                if text:
                    cur.execute(
                        "INSERT INTO classroom_exam_explanations (exam_id, question_id, explanation) "
                        "VALUES (%s, %s, %s) ON DUPLICATE KEY UPDATE explanation = VALUES(explanation)",
                        (exam_id, question_id, text),
                    )
                else:
                    cur.execute(
                        "DELETE FROM classroom_exam_explanations WHERE exam_id = %s AND question_id = %s",
                        (exam_id, question_id),
                    )
            return None

    @staticmethod
    def mask_submission(cur, exam_id, result):
        cur.execute(
            "SELECT COALESCE(p.scores_at_utc <= UTC_TIMESTAMP(6), FALSE) AS visible "
            "FROM classroom_exam_schedules sc LEFT JOIN classroom_exam_publications p ON p.exam_id = sc.exam_id "
            "WHERE sc.exam_id = %s", (exam_id,),
        )
        policy = cur.fetchone()
        if policy and not policy["visible"]:
            return {**result, "score": None, "correct_count": None}
        return result

    @staticmethod
    def record_review(cur, exam_id, result_id, questions, answers):
        cur.execute("SELECT 1 FROM classroom_exam_schedules WHERE exam_id = %s", (exam_id,))
        if cur.fetchone():
            review = [
                {**{key: q[key] for key in ("id", "content", "correct_answer", "option_a", "option_b", "option_c", "option_d")},
                 "selected_answer": answers.get(str(q["id"]), "").upper()}
                for q in questions
            ]
            cur.execute(
                "INSERT INTO classroom_exam_reviews (result_id, answers_json) VALUES (%s, %s)",
                (result_id, json.dumps(review, ensure_ascii=False)),
            )

    @staticmethod
    def student_review(result_id, student_id):
        with DatabaseConnection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT r.exam_id, e.title, review.answers_json "
                "FROM exam_results r JOIN exams e ON e.id = r.exam_id "
                "JOIN classroom_exam_publications p ON p.exam_id = r.exam_id "
                "LEFT JOIN classroom_exam_reviews review ON review.result_id = r.id "
                "WHERE r.id = %s AND r.student_id = %s AND p.answers_at_utc <= UTC_TIMESTAMP(6)",
                (result_id, student_id),
            )
            result = cur.fetchone()
            if not result:
                return None
            exam_id = result["exam_id"]
            if result["answers_json"] is None:
                questions = ExamDAO.read_questions(cur, exam_id, include_answer=True)
                cur.execute("SELECT question_id, selected_answer FROM exam_answers WHERE result_id = %s", (result_id,))
                selected = {row["question_id"]: row["selected_answer"] for row in cur.fetchall()}
                rows = [{**q, "selected_answer": selected.get(q["id"], "")} for q in questions]
            else:
                rows = json.loads(result["answers_json"])
            cur.execute(
                "SELECT question_id, explanation FROM classroom_exam_explanations WHERE exam_id = %s", (exam_id,),
            )
            explanations = {row["question_id"]: row["explanation"] for row in cur.fetchall()}
            for row in rows:
                row["explanation"] = explanations.get(row["id"], "")
            return {"title": result["title"], "questions": rows}
