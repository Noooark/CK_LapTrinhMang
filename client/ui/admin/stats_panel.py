import threading
from typing import Dict, Any
import customtkinter as ctk

from client.network import ServerConnection
from client.ui.utils import (
    ACCENT_TEXT, BG_BORDER, BG_DARK, BG_ELEVATED, BG_HOVER,
    DANGER, FONT, INFO, SUCCESS, TEXT_MUTED, WARNING, show_error,
)


class StatsCard(ctk.CTkFrame):
    """A labeled metric card."""

    def __init__(self, master, title: str, value: str, color: str):
        super().__init__(master, fg_color=BG_DARK, border_width=1, border_color=BG_BORDER)
        ctk.CTkLabel(self, text=title, font=(FONT, 13), text_color=TEXT_MUTED).pack(
            anchor="w", padx=18, pady=(17, 2),
        )
        self.val_label = ctk.CTkLabel(self, text=value, font=(FONT, 32, "bold"), text_color=color)
        self.val_label.pack(anchor="w", padx=18, pady=(0, 16))

    def update_value(self, val: Any):
        self.val_label.configure(text=str(val))


class SystemStatsPanel(ctk.CTkFrame):
    """
    Overview statistics panel for system administrators.
    """

    def __init__(self, master, connection: ServerConnection, token: str, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.connection = connection
        self.token = token

        self._build_ui()
        self.refresh_stats()

    def _build_ui(self):
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, padx=20, pady=(15, 10), sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text="Thống kê hệ thống",
            font=(FONT, 28, "bold")
        ).grid(row=0, column=0, sticky="w")

        self.refresh_btn = ctk.CTkButton(
            header,
            text="↻  Làm mới",
            width=90,
            height=34,
            fg_color=BG_ELEVATED,
            hover_color=BG_HOVER,
            command=self.refresh_stats
        )
        self.refresh_btn.grid(row=0, column=1, sticky="e")

        # Grid of Cards
        cards_container = ctk.CTkFrame(self, fg_color="transparent")
        cards_container.grid(row=1, column=0, padx=20, pady=10, sticky="ew")
        cards_container.grid_columnconfigure((0, 1, 2), weight=1, uniform="stats")

        self.card_users = StatsCard(cards_container, "Tổng tài khoản", "0", ACCENT_TEXT)
        self.card_users.grid(row=0, column=0, padx=10, pady=10, sticky="ew")

        self.card_teachers = StatsCard(cards_container, "Giáo viên", "0", SUCCESS)
        self.card_teachers.grid(row=0, column=1, padx=10, pady=10, sticky="ew")

        self.card_students = StatsCard(cards_container, "Học sinh / Sinh viên", "0", WARNING)
        self.card_students.grid(row=0, column=2, padx=10, pady=10, sticky="ew")

        self.card_subjects = StatsCard(cards_container, "Môn học", "0", INFO)
        self.card_subjects.grid(row=1, column=0, padx=10, pady=10, sticky="ew")

        self.card_questions = StatsCard(cards_container, "Ngân hàng câu hỏi", "0", ACCENT_TEXT)
        self.card_questions.grid(row=1, column=1, padx=10, pady=10, sticky="ew")

        self.card_exams = StatsCard(cards_container, "Đề thi đã tạo", "0", DANGER)
        self.card_exams.grid(row=1, column=2, padx=10, pady=10, sticky="ew")

    def refresh_stats(self):
        def worker():
            try:
                resp = self.connection.send_request("GET_STATS", token=self.token)
                self.after(0, lambda: self._on_stats_loaded(resp))
            except Exception as e:
                self.after(0, show_error, "Lỗi", str(e), self)

        threading.Thread(target=worker, daemon=True).start()

    def _on_stats_loaded(self, resp):
        if resp and resp.get("status") == "SUCCESS":
            data = resp.get("data") or {}
            self.card_users.update_value(data.get("total_users", 0))
            self.card_teachers.update_value(data.get("total_teachers", 0))
            self.card_students.update_value(data.get("total_students", 0))
            self.card_subjects.update_value(data.get("total_subjects", 0))
            self.card_questions.update_value(data.get("total_questions", 0))
            self.card_exams.update_value(data.get("total_exams", 0))
