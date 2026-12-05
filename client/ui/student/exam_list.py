from tkinter import ttk
from typing import Dict, Any, Optional, List, Callable
import customtkinter as ctk

from client.network import ServerConnection
from client.request_worker import RequestWorker
from client.ui.student.exam_notice import exam_notice
from client.ui.utils import (
    PRIMARY_COLOR, PRIMARY_HOVER, SUCCESS_COLOR, WARNING_COLOR, DANGER_COLOR,
    ACCENT_GLOW, ACCENT_TEXT, BG_DARK, BG_ELEVATED, BG_BORDER, BG_HOVER, FONT,
    TEXT_PRIMARY, TEXT_MUTED, TEXT_SUBTLE, CARD_LIGHT,
    style_treeview, show_warning
)


class ExamListPanel(ctk.CTkFrame):
    """
    Panel listing all available and active exams that students can take.
    Modern SaaS layout with filter pills, quick summary statistics, and styled table.
    """

    def __init__(
        self,
        master,
        connection: ServerConnection,
        token: str,
        on_start_exam: Callable[[Dict[str, Any]], None],
        **kwargs
    ):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.connection = connection
        self.token = token
        self.worker = RequestWorker(connection, token)
        self.on_start_exam = on_start_exam

        self.exams_cache: List[Dict[str, Any]] = []
        self.taken_exam_ids = set()
        self.start_notice = None
        self.filter_status = "ALL"  # ALL, PENDING, DONE

        self._build_ui()
        self.refresh_data()
        self.poll_job = self.after(75, self._poll)

    def _build_ui(self):
        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, padx=24, pady=(26, 20), sticky="ew")
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text="Bài thi có sẵn", font=(FONT, 28, "bold")).grid(
            row=0, column=0, sticky="w",
        )
        ctk.CTkLabel(
            header, text="Chọn một đề trong danh sách để bắt đầu.", font=(FONT, 13),
            text_color=TEXT_MUTED,
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.take_exam_btn = ctk.CTkButton(
            header, text="Vào thi  →", width=124, height=42, font=(FONT, 13, "bold"),
            command=self._start_exam_action,
        )
        self.take_exam_btn.grid(row=0, column=1, rowspan=2, sticky="e", padx=(12, 0))

        stats = ctk.CTkFrame(self, fg_color="transparent")
        stats.grid(row=1, column=0, padx=24, pady=(0, 18), sticky="ew")
        stats.grid_columnconfigure((0, 1, 2), weight=1, uniform="stats")
        self.lbl_stat_total = self._stat(stats, 0, "Tổng số đề", ACCENT_TEXT)
        self.lbl_stat_pending = self._stat(stats, 1, "Chưa làm", WARNING_COLOR)
        self.lbl_stat_done = self._stat(stats, 2, "Đã hoàn thành", SUCCESS_COLOR)

        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.grid(row=2, column=0, padx=24, pady=(0, 12), sticky="ew")
        toolbar.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(toolbar, text="Tìm đề", font=(FONT, 12), text_color=TEXT_MUTED).grid(
            row=0, column=0, padx=(0, 9), sticky="w",
        )
        self.search_entry = ctk.CTkEntry(
            toolbar, placeholder_text="Tìm theo tên đề hoặc môn học", width=220,
            height=40, font=(FONT, 12),
        )
        self.search_entry.grid(row=0, column=1, padx=(0, 10), sticky="ew")
        self.search_entry.bind("<KeyRelease>", lambda _: self._apply_filter())

        filter_box = ctk.CTkFrame(toolbar, border_width=1)
        filter_box.grid(row=0, column=2, padx=(0, 10))
        self.filter_buttons = {}
        for key, label in [("ALL", "Tất cả"), ("PENDING", "Chưa làm"), ("DONE", "Đã làm")]:
            button = ctk.CTkButton(
                filter_box, text=label, width=74, height=32, font=(FONT, 12),
                fg_color=ACCENT_GLOW if key == "ALL" else "transparent",
                text_color=ACCENT_TEXT if key == "ALL" else TEXT_SUBTLE,
                hover_color=BG_HOVER, command=lambda key=key: self._set_filter(key),
            )
            button.pack(side="left", padx=3, pady=4)
            self.filter_buttons[key] = button

        self.refresh_btn = ctk.CTkButton(
            toolbar, text="↻  Làm mới", width=109, height=40, font=(FONT, 12),
            fg_color=BG_ELEVATED, hover_color=BG_HOVER, command=self.refresh_data,
        )
        self.refresh_btn.grid(row=0, column=3)

        # ── 4. Treeview Table ─────────────────────────────────────────
        table_frame = ctk.CTkFrame(
            self,
            corner_radius=12,
            fg_color=(CARD_LIGHT, BG_DARK),
            border_width=1,
            border_color=(BG_BORDER, BG_BORDER)
        )
        table_frame.grid(row=3, column=0, padx=24, pady=(0, 10), sticky="nsew")
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)

        cols = ("id", "title", "subject", "duration", "questions", "status", "user_status")
        self.tree = ttk.Treeview(
            table_frame,
            columns=cols,
            show="headings",
            displaycolumns=cols[1:],
            selectmode="browse"
        )
        style = ttk.Style()
        style_treeview(style)

        self.tree.heading("id", text="ID")
        self.tree.heading("title", text="Tên đề thi")
        self.tree.heading("subject", text="Môn học")
        self.tree.heading("duration", text="Thời gian")
        self.tree.heading("questions", text="Số câu")
        self.tree.heading("status", text="Trạng thái")
        self.tree.heading("user_status", text="Tiến độ")

        self.tree.column("title", width=249, minwidth=130, anchor="w")
        self.tree.column("subject", width=126, minwidth=92, anchor="w")
        self.tree.column("duration", width=92, minwidth=87, anchor="center")
        self.tree.column("questions", width=70, minwidth=65, anchor="center")
        self.tree.column("status", width=98, minwidth=92, anchor="center")
        self.tree.column("user_status", width=140, minwidth=125, anchor="center")

        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.grid(row=0, column=0, sticky="nsew", padx=1, pady=1)
        scrollbar.grid(row=0, column=1, sticky="ns", pady=1)

        self.tree.bind("<Double-1>", lambda e: self._start_exam_action())
        self.tree.tag_configure("done", foreground=SUCCESS_COLOR)
        self.tree.tag_configure("pending", foreground=TEXT_PRIMARY)

        # ── 5. Status Bar ─────────────────────────────────────────────
        self.status_label = ctk.CTkLabel(
            self,
            text="",
            font=(FONT, 11),
            text_color=("gray50", TEXT_MUTED)
        )
        self.status_label.grid(row=4, column=0, padx=26, pady=(0, 14), sticky="w")

    @staticmethod
    def _stat(parent, column, title, color):
        card = ctk.CTkFrame(parent, border_width=1, border_color=BG_BORDER)
        card.grid(row=0, column=column, padx=(0 if column == 0 else 10, 0), sticky="ew")
        ctk.CTkLabel(
            card, text=title, text_color=TEXT_MUTED, font=(FONT, 12),
        ).pack(anchor="w", padx=16, pady=(11, 0))
        value = ctk.CTkLabel(card, text="—", text_color=color, font=(FONT, 25, "bold"))
        value.pack(anchor="w", padx=16, pady=(1, 10))
        return value

    def _set_filter(self, key: str):
        self.filter_status = key
        for k, btn in self.filter_buttons.items():
            if k == key:
                btn.configure(fg_color=ACCENT_GLOW, text_color=ACCENT_TEXT, hover_color=BG_HOVER)
            else:
                btn.configure(fg_color="transparent", text_color=TEXT_SUBTLE, hover_color=BG_HOVER)
        self._apply_filter()

    def _poll(self):
        self.poll_job = self.after(75, self._poll)
        self.worker.dispatch()

    def refresh_data(self):
        if self.refresh_btn.cget("state") == "disabled":
            return
        self.refresh_btn.configure(state="disabled")
        self.status_label.configure(text="Đang tải danh sách bài thi…")
        self.worker.request("GET_AVAILABLE_EXAMS", {}, self._load_related_data)

    def _load_related_data(self, response):
        self.worker.request(
            "GET_MY_RESULTS", {}, lambda related: self._on_data_loaded(response, related),
        )

    def _on_data_loaded(self, avail_resp, res_resp):
        self.refresh_btn.configure(state="normal")
        if avail_resp and avail_resp.get("status") == "SUCCESS":
            self.exams_cache = avail_resp.get("data") or []
        else:
            self.exams_cache = []

        self.taken_exam_ids.clear()
        if res_resp and res_resp.get("status") == "SUCCESS":
            results = res_resp.get("data") or []
            for r in results:
                self.taken_exam_ids.add(r.get("exam_id"))

        # Update mini stats
        total = len(self.exams_cache)
        done = sum(1 for e in self.exams_cache if e.get("id") in self.taken_exam_ids)
        pending = total - done

        self.lbl_stat_total.configure(text=str(total))
        self.lbl_stat_pending.configure(text=str(pending))
        self.lbl_stat_done.configure(text=str(done))

        self._apply_filter()

    def _apply_filter(self):
        query = self.search_entry.get().strip().lower()

        for item in self.tree.get_children():
            self.tree.delete(item)

        count = 0
        for exam in self.exams_cache:
            eid = exam.get("id")
            is_taken = eid in self.taken_exam_ids

            if self.filter_status == "PENDING" and is_taken:
                continue
            if self.filter_status == "DONE" and not is_taken:
                continue

            title = str(exam.get("title", "")).lower()
            subj = str(exam.get("subject_name", "")).lower()

            if query and (query not in title and query not in subj):
                continue

            user_status_str = "Đã hoàn thành ✓" if is_taken else "Chưa làm"

            status = exam.get("status", "ACTIVE")
            status_label = {"ACTIVE": "Đang mở", "DRAFT": "Bản nháp", "ENDED": "Đã đóng"}.get(status, status)
            self.tree.insert(
                "",
                "end",
                iid=str(eid),
                values=(
                    eid,
                    exam.get("title"),
                    exam.get("subject_name") or "-",
                    f"{exam.get('duration_minutes', 30)} phút",
                    exam.get("total_questions", 0),
                    status_label,
                    user_status_str
                ),
                tags=("done" if is_taken else "pending",)
            )
            count += 1

        self.status_label.configure(text=f"Hiển thị {count} bài thi")

    def _get_selected_exam(self) -> Optional[Dict[str, Any]]:
        selected = self.tree.selection()
        if not selected:
            return None
        eid = int(selected[0])
        for e in self.exams_cache:
            if e.get("id") == eid:
                return e
        return None

    def _start_exam_action(self):
        if self.start_notice is not None:
            return
        exam = self._get_selected_exam()
        if not exam:
            show_warning("Chưa chọn bài thi", "Vui lòng chọn bài thi bạn muốn tham gia!", parent=self)
            return

        eid = exam.get("id")
        if eid in self.taken_exam_ids:
            show_warning(
                "Đã thi",
                "Bạn đã làm và nộp bài thi này rồi!\nVui lòng vào mục 'Lịch sử bài thi' để xem kết quả chi tiết.",
                parent=self
            )
            return

        status = exam.get("status", "ACTIVE")
        if status != "ACTIVE":
            show_warning("Chưa mở", f"Bài thi này hiện đang ở trạng thái {status}, chưa thể vào thi!", parent=self)
            return

        dur = exam.get("duration_minutes", 30)
        camera = "\nĐề thi này yêu cầu kiểm tra camera trước khi bắt đầu." if exam.get("camera_required") else ""
        self.start_notice, card = exam_notice(
            self, "Xác nhận vào thi",
            f"{exam.get('title')}\nThời gian làm bài: {dur} phút.{camera}\n\n"
            "Hệ thống ghi nhận việc rời cửa sổ, yêu cầu đóng cửa sổ và mất kết nối trong lúc thi. "
            "Giáo viên phụ trách có thể xem các cảnh báo.",
            PRIMARY_COLOR,
        )
        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.pack(pady=(4, 20))
        ctk.CTkButton(actions, text="Quay lại", fg_color=BG_ELEVATED, hover_color=BG_HOVER,
                      text_color=TEXT_PRIMARY, corner_radius=8,
                      command=self._dismiss_start_notice).pack(side="left", padx=6)
        ctk.CTkButton(actions, text="Đồng ý vào thi", fg_color=PRIMARY_COLOR, hover_color=PRIMARY_HOVER,
                      corner_radius=8,
                      command=lambda: self._confirm_start(exam)).pack(side="left", padx=6)

    def _dismiss_start_notice(self):
        if self.start_notice:
            self.start_notice.destroy()
            self.start_notice = None

    def _confirm_start(self, exam):
        self._dismiss_start_notice()
        self.on_start_exam(exam)

    def destroy(self):
        self.after_cancel(self.poll_job)
        self.worker.stop()
        super().destroy()
