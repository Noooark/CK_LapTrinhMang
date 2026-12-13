"""Student selection and history isolation in the teacher monitoring panel."""
import os
import unittest
from unittest.mock import Mock, patch


def attempt(key, username, status="SUBMITTED", expired=False):
    return {"id": key, "username": username, "status": status, "expired": expired, "started_at": None,
            "last_heartbeat": None, "event_count": 1, "latest_event": "FOCUS_LOST", "latest_at": None}


def warning(key, student):
    return {"id": key, "attempt_id": student["id"], "username": student["username"],
            "event_type": "FOCUS_LOST", "duration_seconds": 3, "reviewed": False,
            "created_at": "2026-12-13 20:00:00"}


@unittest.skipUnless(os.getenv("QUIZ_TEST_DESKTOP") == "1", "requires an interactive Tk desktop")
class MonitoringPanelTests(unittest.TestCase):
    def setUp(self):
        import customtkinter as ctk
        from client.ui.teacher.monitoring_panel import MonitoringPanel
        from test_proctoring_client import destroy_test_root

        self.root = ctk.CTk()
        self.addCleanup(destroy_test_root, self.root)
        self.root.geometry("1100x700")
        with patch("client.ui.teacher.monitoring_panel.RequestWorker"):
            self.panel = MonitoringPanel(self.root, Mock(), "session")
        self.addCleanup(self.panel.destroy)
        self.panel.pack(fill="both", expand=True)
        self.panel.exams = {"Đề 1": 1, "Đề 2": 2}
        self.panel._select_exam("Đề 1")
        self.a, self.b = attempt(10, "student_a"), attempt(11, "student_b")
        self.click_time = 0
        self.root.update()

    def status(self, *students):
        panel = self.panel
        panel.worker.request.reset_mock()
        panel._on_status(panel.generation, {"status": "SUCCESS", "data": students})
        self.root.update()
        calls = [c.args for c in panel.worker.request.call_args_list if c.args[0] == "GET_EXAM_EVENTS"]
        if panel.attempt_id is None:
            self.assertFalse(calls)
            self.assertFalse(panel.history_panel.winfo_ismapped())
            return
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], {"exam_id": panel.exam_id, "attempt_id": panel.attempt_id,
                                      "before_id": panel.before_id})
        self.assertTrue(panel.history_panel.winfo_ismapped())
        return calls[0][2]

    def click(self, student):
        tree = self.panel.status
        x, y, width, height = tree.bbox(str(student["id"]), "#1")
        # Two polling cycles may put different students at the same coordinates.
        # Space synthetic clicks by a polling interval so Tk treats them as single clicks.
        self.click_time += self.panel.POLL_SECONDS * 1000
        for event in ("<ButtonPress-1>", "<ButtonRelease-1>"):
            tree.event_generate(event, x=x + width // 2, y=y + height // 2, time=self.click_time)
        self.root.update()
        self.assertEqual(self.panel.attempt_id, student["id"])
        self.assertIn(student["username"], self.panel.history_title.cget("text"))

    def test_single_student_and_all_submitted_default_to_first(self):
        panel = self.panel
        self.status()
        receive = self.status(self.a)
        self.assertEqual(panel.status.selection(), ("10",))
        receive({"status": "SUCCESS", "data": {"events": [warning(5, self.a)], "next_before_id": None}})
        self.assertEqual(panel.history.get_children(), ("5",))
        self.status(self.a, self.b)
        self.assertEqual(panel.status.selection(), ("10",))
        self.assertEqual(panel.history.get_children(), ("5",))
        self.assertIn("student_a", panel.history_title.cget("text"))
        self.status(self.b)
        self.assertEqual(panel.status.selection(), ("11",))
        self.status()
        self.assertIsNone(panel.attempt_id)

    def test_live_students_first_then_interrupted_then_finished(self):
        panel = self.panel
        interrupted = attempt(12, "student_c", "INTERRUPTED")
        expired = attempt(13, "student_d", "IN_PROGRESS", expired=True)
        live_e = attempt(14, "student_e", "IN_PROGRESS")
        live_f = attempt(15, "student_f", "IN_PROGRESS")
        receive = self.status(self.a, interrupted, expired, live_e, live_f)
        self.assertEqual(panel.status.get_children(), ("14", "15", "12", "10", "13"))
        self.assertEqual(panel.status.selection(), ("14",))
        self.assertEqual(panel.status.set("14", "Trạng thái"), "Đang thi")
        receive({"status": "SUCCESS", "data": {
            "events": [warning(1, self.a), warning(2, live_e)], "next_before_id": None}})
        self.assertEqual(panel.history.get_children(), ("2",))

        # An automatic selection follows the next active student after submission.
        live_e["status"] = "SUBMITTED"
        self.status(self.a, interrupted, expired, live_e, live_f)
        self.assertEqual(panel.status.selection(), ("15",))
        self.assertFalse(panel.history.get_children())
        self.assertIn("student_f", panel.history_title.cget("text"))

    def test_new_live_attempt_and_teacher_override(self):
        panel = self.panel
        live_b = attempt(11, "student_b", "IN_PROGRESS")
        live_c = attempt(12, "student_c", "IN_PROGRESS")
        self.status(self.a)
        self.status(self.a, live_b)
        self.assertEqual(panel.status.selection(), ("11",))
        self.click(self.a)
        self.status(self.a, live_b, live_c)
        self.assertEqual(panel.status.selection(), ("10",))
        self.assertEqual(panel.status.get_children(), ("11", "12", "10"))
        self.click(live_c)
        self.status(self.a, live_b, live_c)
        self.assertEqual(panel.status.selection(), ("12",))
        self.status(self.a, live_b)
        self.assertEqual(panel.status.selection(), ("11",))

    def test_switching_students_clears_pages_and_ignores_late_responses(self):
        panel = self.panel
        self.status(self.a, self.b)
        self.click(self.b)
        receive = self.status(self.a, self.b)
        receive({"status": "SUCCESS", "data": {
            "events": [warning(7, self.a), warning(6, self.b)], "next_before_id": 6}})
        self.assertEqual(panel.history.get_children(), ("6",))
        panel._older_page()
        late = self.status(self.a, self.b)
        self.assertEqual(panel.before_id, 6)
        self.click(self.a)
        self.assertIsNone(panel.before_id)
        self.assertIsNone(panel.next_before_id)
        late({"status": "SUCCESS", "data": {"events": [warning(4, self.b)], "next_before_id": None}})
        self.assertFalse(panel.history.get_children())
        receive = self.status(self.a, self.b)
        receive({"status": "SUCCESS", "data": {"events": [warning(9, self.a)], "next_before_id": None}})
        self.assertEqual(panel.history.get_children(), ("9",))
        self.assertEqual(panel.notice.cget("text"), "")
        self.status(self.a, self.b)
        self.assertEqual(panel.status.selection(), ("10",))
        panel._select_exam("Đề 2")
        self.status(self.a, attempt(11, "student_b", "IN_PROGRESS"))
        self.assertEqual(panel.attempt_id, 11)
        self.assertEqual(panel.status.selection(), ("11",))
        self.assertFalse(panel.history.get_children())
