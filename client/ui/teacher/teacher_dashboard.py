from typing import Callable, Dict, Any, Optional
import customtkinter as ctk

from client.network import ServerConnection
from client.ui.dashboard_layout import build_dashboard, select_section
from client.ui.support_reports import SupportReportsPanel
from client.ui.teacher.classroom_management import ClassroomManagementPanel
from client.ui.utils import ask_yes_no
from client.ui.teacher.question_bank import QuestionBankPanel
from client.ui.teacher.exam_creator import ExamCreatorPanel
from client.ui.teacher.exam_assignments import ExamAssignmentsPanel
from client.ui.teacher.result_viewer import ResultViewerPanel
from client.ui.teacher.monitoring_panel import MonitoringPanel


class TeacherDashboard(ctk.CTkFrame):
    """
    Main Teacher Dashboard frame containing sidebar navigation and workspace panels.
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

        self._build_ui()
        self._show_panel("questions")

    def _build_ui(self):
        sections = (
            ("classes", "▦", "Lớp học"),
            ("questions", "▤", "Ngân hàng câu hỏi"),
            ("exams", "▱", "Quản lý đề thi"),
            ("assignments", "▧", "Giao đề và tiến độ"),
            ("results", "▥", "Kết quả thi"),
            ("monitoring", "◉", "Giám sát kỳ thi"),
            ("support", "◇", "Báo cáo sự cố"),
        )
        self.sidebar, self.content_container, self.menu_buttons = build_dashboard(
            self, "Giáo viên", self.user_info, sections, self._show_panel, self._handle_logout,
        )

    def _show_panel(self, panel_name: str):
        select_section(self.menu_buttons, panel_name)

        if self.current_panel:
            self.current_panel.destroy()
            self.current_panel = None

        if panel_name == "classes":
            self.current_panel = ClassroomManagementPanel(self.content_container, self.connection, self.token)
        elif panel_name == "questions":
            self.current_panel = QuestionBankPanel(
                self.content_container,
                connection=self.connection,
                token=self.token
            )
        elif panel_name == "exams":
            self.current_panel = ExamCreatorPanel(
                self.content_container,
                connection=self.connection,
                token=self.token
            )
        elif panel_name == "assignments":
            self.current_panel = ExamAssignmentsPanel(self.content_container, self.connection, self.token)
        elif panel_name == "results":
            self.current_panel = ResultViewerPanel(
                self.content_container,
                connection=self.connection,
                token=self.token
            )

        elif panel_name == "monitoring":
            self.current_panel = MonitoringPanel(self.content_container, self.connection, self.token)

        elif panel_name == "support":
            self.current_panel = SupportReportsPanel(self.content_container, self.connection, self.token)

        if self.current_panel:
            self.current_panel.grid(row=0, column=0, sticky="nsew")

    def _handle_logout(self):
        confirm = ask_yes_no("Đăng xuất", "Bạn có chắc chắn muốn đăng xuất?", parent=self)
        if confirm:
            self.on_logout()
