from tkinter import ttk

import customtkinter as ctk

from client.request_worker import RequestWorker
from client.ui.classroom_widgets import make_table
from client.ui.support_reports import REPORT_LABELS
from client.ui.utils import ACCENT_TEXT, BG_BORDER, BG_DARK, DANGER, FONT, SUCCESS, TEXT_MUTED, WARNING, style_treeview


METRICS = (
    ("active_exams", "Kỳ thi đang mở", SUCCESS),
    ("disconnected_attempts", "Lượt thi mất kết nối", WARNING),
    ("failed_submissions", "Lượt nộp lỗi · 24 giờ", DANGER),
    ("open_reports", "Báo cáo chưa xử lý", ACCENT_TEXT),
)


class OperationsDashboardPanel(ctk.CTkFrame):
    def __init__(self, master, connection, token, on_reports):
        super().__init__(master, fg_color="transparent")
        self.worker = RequestWorker(connection, token)
        self.on_reports = on_reports
        self.pending = False
        self.metrics = {}
        self._build_ui()
        self._refresh()
        self.poll_job = self.after(75, self._poll)
        self.refresh_job = self.after(5000, self._auto_refresh)

    def _build_ui(self):
        style_treeview(ttk.Style(self))
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=22, pady=(20, 13))
        ctk.CTkLabel(header, text="Vận hành hệ thống", font=(FONT, 28, "bold")).pack(side="left")
        self.refresh = ctk.CTkButton(header, text="↻  Làm mới", width=94, height=36, command=self._refresh)
        self.refresh.pack(side="right")

        metrics = ctk.CTkFrame(self, fg_color="transparent")
        metrics.pack(fill="x", padx=22, pady=(0, 14))
        metrics.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="operations")
        for index, (key, label, color) in enumerate(METRICS):
            card = ctk.CTkFrame(metrics, fg_color=BG_DARK, border_width=1, border_color=BG_BORDER)
            card.grid(row=0, column=index, sticky="ew", padx=(0, 8 if index < 3 else 0))
            value = ctk.CTkLabel(card, text="—", font=(FONT, 26, "bold"), text_color=color)
            value.pack(anchor="w", padx=12, pady=(6, 0))
            self.metrics[key] = value
            ctk.CTkLabel(card, text=label, font=(FONT, 11), text_color=TEXT_MUTED).pack(
                anchor="w", padx=12, pady=(0, 7),
            )

        queue_header = ctk.CTkFrame(self, fg_color="transparent")
        queue_header.pack(fill="x", padx=22, pady=(0, 7))
        ctk.CTkLabel(queue_header, text="Báo cáo chưa xử lý", font=(FONT, 17, "bold")).pack(side="left")
        ctk.CTkButton(queue_header, text="Xem tất cả báo cáo", width=125,
                      command=lambda: self.on_reports()).pack(side="right")

        table = ctk.CTkFrame(self, fg_color=BG_DARK, border_width=1)
        table.pack(fill="both", expand=True, padx=22)
        self.tree = make_table(table, (
            ("title", "Tiêu đề", 205, "w"), ("reporter", "Tài khoản", 110, "w"),
            ("context", "Đề / lớp", 150, "w"), ("state", "Trạng thái", 117, "w"),
            ("created", "Thời gian gửi", 144, "w"),
        ))
        self.tree.bind("<Double-1>", self._open_report)
        self.tree.bind("<Return>", self._open_report)
        self.status = ctk.CTkLabel(self, text="", text_color=TEXT_MUTED, anchor="w")
        self.status.pack(fill="x", padx=22, pady=(6, 11))

    def _open_report(self, _event=None):
        if self.tree.selection():
            self.on_reports(int(self.tree.selection()[0]))

    def _poll(self):
        self.poll_job = self.after(75, self._poll)
        self.worker.dispatch()

    def _auto_refresh(self):
        self.refresh_job = self.after(5000, self._auto_refresh)
        self._refresh()

    def _refresh(self):
        if not self.pending:
            self.pending = True
            self.refresh.configure(state="disabled")
            self.worker.request("GET_ADMIN_OPERATIONS", {}, self._show)

    def _show(self, response):
        self.pending = False
        self.refresh.configure(state="normal")
        if response["status"] != "SUCCESS":
            self.status.configure(text=response["message"], text_color=DANGER)
            return
        data = response["data"]
        for key, metric in self.metrics.items():
            metric.configure(text=str(data[key]))
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for row in data["recent_reports"]:
            context = " · ".join(filter(None, (row["exam_title"], row["classroom_name"])))
            self.tree.insert("", "end", iid=str(row["id"]), values=(
                row["title"], row["reporter"], context or "—", REPORT_LABELS[row["status"]], row["created_at"],
            ))
        if selected and self.tree.exists(selected[0]):
            self.tree.selection_set(selected[0])
        message = "Bấm đúp một báo cáo để xử lý." if data["recent_reports"] else "Không có báo cáo chờ xử lý."
        self.status.configure(text=message, text_color=TEXT_MUTED)

    def destroy(self):
        self.after_cancel(self.poll_job)
        self.after_cancel(self.refresh_job)
        self.worker.stop()
        super().destroy()
