from typing import Callable, Dict, Any, Optional
import customtkinter as ctk

from client.network import ServerConnection
from client.ui.dashboard_layout import build_dashboard, select_section
from client.ui.utils import ask_yes_no
from client.ui.admin.user_management import UserManagementPanel
from client.ui.admin.classroom_directory import ClassroomDirectoryPanel
from client.ui.admin.stats_panel import SystemStatsPanel
from client.ui.admin.server_journal import ServerJournalPanel
from client.ui.admin.operations_dashboard import OperationsDashboardPanel
from client.ui.support_reports import SupportReportsPanel


class AdminDashboard(ctk.CTkFrame):
    """
    Main Administration Dashboard frame containing sidebar menu and dynamic content area.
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
        self._show_panel("users")

    def _build_ui(self):
        sections = (
            ("users", "▤", "Người dùng"),
            ("classes", "▱", "Lớp học"),
            ("stats", "▥", "Thống kê"),
            ("operations", "◉", "Vận hành hệ thống"),
            ("support", "◇", "Báo cáo sự cố"),
            ("journal", "≡", "Nhật ký máy chủ"),
        )
        self.sidebar, self.content_container, self.menu_buttons = build_dashboard(
            self, "Quản trị viên", self.user_info, sections, self._show_panel, self._handle_logout,
        )

    def _show_panel(self, panel_name: str):
        select_section(self.menu_buttons, panel_name)

        if self.current_panel:
            self.current_panel.destroy()
            self.current_panel = None

        # Mount new panel
        if panel_name == "users":
            self.current_panel = UserManagementPanel(
                self.content_container,
                connection=self.connection,
                token=self.token
            )
        elif panel_name == "classes":
            self.current_panel = ClassroomDirectoryPanel(
                self.content_container,
                connection=self.connection,
                token=self.token
            )
        elif panel_name == "stats":
            self.current_panel = SystemStatsPanel(
                self.content_container,
                connection=self.connection,
                token=self.token
            )

        elif panel_name == "operations":
            self.current_panel = OperationsDashboardPanel(
                self.content_container, self.connection, self.token, self._open_reports,
            )
        elif panel_name == "support":
            self.current_panel = SupportReportsPanel(
                self.content_container, self.connection, self.token, admin=True,
            )
        elif panel_name == "journal":
            self.current_panel = ServerJournalPanel(self.content_container, self.connection, self.token)

        if self.current_panel:
            self.current_panel.grid(row=0, column=0, sticky="nsew")

    def _open_reports(self, report_id=None):
        self._show_panel("support")
        if report_id is not None:
            self.current_panel.open_report(report_id)

    def _handle_logout(self):
        confirm = ask_yes_no("Đăng xuất", "Bạn có chắc chắn muốn đăng xuất?", parent=self)
        if confirm:
            self.on_logout()
