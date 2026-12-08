from typing import Callable, Dict, Any, Optional
import customtkinter as ctk

from client.network import ServerConnection
from client.ui.dashboard_layout import build_dashboard, select_section
from client.ui.support_reports import SupportReportsPanel
from client.ui.student.my_classrooms import MyClassroomsPanel
from client.ui.utils import ask_yes_no, show_error
from client.ui.student.camera_check_dialog import CameraCheckDialog
from client.ui.student.exam_list import ExamListPanel
from client.ui.student.result_history import ResultHistoryPanel
from client.ui.student.change_password import ChangePasswordPanel
from client.ui.student.exam_taking import ExamTakingPanel


class StudentDashboard(ctk.CTkFrame):
    """
    Main Student Dashboard managing available exams, test-taking view, history, and profile.
    """

    def __init__(
        self,
        master,
        connection: ServerConnection,
        user_info: Dict[str, Any],
        token: str,
        on_logout: Callable[[], None],
        **kwargs
    ):
        super().__init__(master, **kwargs)
        self.connection = connection
        self.user_info = user_info
        self.token = token
        self.on_logout = on_logout

        self.current_panel: Optional[ctk.CTkFrame] = None
        self.in_exam_mode = False

        self._build_ui()
        self._show_panel("exams")

    # ──────────────────────────────────────────────────────────────────────
    # UI Construction
    # ──────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        sections = (
            ("classes", "▱", "Lớp của tôi"),
            ("exams", "▤", "Bài thi có sẵn"),
            ("history", "◷", "Lịch sử bài thi"),
            ("password", "◇", "Đổi mật khẩu"),
            ("support", "◇", "Báo cáo sự cố"),
        )
        self.sidebar, self.content_container, self.menu_buttons = build_dashboard(
            self, "Sinh viên", self.user_info, sections, self._show_panel, self._handle_logout,
        )

    def _show_panel(self, panel_name: str):
        if self.in_exam_mode:
            return

        select_section(self.menu_buttons, panel_name)

        if self.current_panel:
            self.current_panel.destroy()
            self.current_panel = None

        if panel_name == "classes":
            self.current_panel = MyClassroomsPanel(
                self.content_container, self.connection, self.token, on_start_exam=self._start_exam_taking,
            )
        elif panel_name == "exams":
            self.current_panel = ExamListPanel(
                self.content_container,
                connection=self.connection,
                token=self.token,
                on_start_exam=self._start_exam_taking,
            )
        elif panel_name == "history":
            self.current_panel = ResultHistoryPanel(
                self.content_container,
                connection=self.connection,
                token=self.token,
                on_report_issue=self._report_exam_issue,
            )
        elif panel_name == "password":
            self.current_panel = ChangePasswordPanel(
                self.content_container,
                connection=self.connection,
                token=self.token,
            )

        elif panel_name == "support":
            self.current_panel = SupportReportsPanel(self.content_container, self.connection, self.token)

        if self.current_panel:
            self.current_panel.grid(row=0, column=0, sticky="nsew")

    # ──────────────────────────────────────────────────────────────────────
    # Exam Taking Flow
    # ──────────────────────────────────────────────────────────────────────

    def _report_exam_issue(self, exam_id):
        self._show_panel("support")
        self.current_panel.open_new(exam_id)

    def _start_exam_taking(self, exam_data: Dict[str, Any]):
        retention_days = exam_data.get("snapshot_retention_days")
        if exam_data.get("snapshot_enabled") and not retention_days:
            show_error(
                "Chưa thể vào thi",
                "Đề thi yêu cầu lưu ảnh bằng chứng nhưng kết nối bảo mật "
                "hoặc thư mục lưu ảnh chưa sẵn sàng. Vui lòng liên hệ giáo viên.",
                parent=self,
            )
            return
        if exam_data.get("camera_required"):
            CameraCheckDialog(
                self,
                lambda camera: self._open_exam(exam_data, camera),
                retention_days=retention_days,
            )
        else:
            self._open_exam(exam_data)

    def _open_exam(self, exam_data: Dict[str, Any], camera=None):
        """Switches content area to the interactive ExamTakingPanel."""
        self.exam_source_panel = "classes" if isinstance(self.current_panel, MyClassroomsPanel) else "exams"
        self.in_exam_mode = True
        self.sidebar.grid_remove()

        if self.current_panel:
            self.current_panel.destroy()
            self.current_panel = None

        self.current_panel = ExamTakingPanel(
            self.content_container,
            connection=self.connection,
            token=self.token,
            exam_data=exam_data,
            camera=camera,
            on_submitted=self._on_exam_submitted,
        )
        self.current_panel.grid(row=0, column=0, sticky="nsew")

    def _on_exam_submitted(self, result_data: Dict[str, Any]):
        """Callback when an exam has been submitted."""
        self.in_exam_mode = False
        if result_data.get("close_window"):
            self.winfo_toplevel().on_closing()
            return
        self.sidebar.grid()
        if result_data.get("status") == "ABORTED":
            self._show_panel(self.exam_source_panel)
        else:
            self._show_panel("history")

    # ──────────────────────────────────────────────────────────────────────
    # Window / Session Management
    # ──────────────────────────────────────────────────────────────────────

    def request_close(self):
        if self.in_exam_mode:
            self.current_panel.request_close()
            return True
        return False

    def _handle_logout(self):
        if self.in_exam_mode:
            return

        confirm = ask_yes_no("Đăng xuất", "Bạn có chắc chắn muốn đăng xuất?", parent=self)
        if confirm:
            self.on_logout()
