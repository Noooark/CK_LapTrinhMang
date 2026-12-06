from tkinter import ttk

import customtkinter as ctk

from client.request_worker import RequestWorker
from client.ui.classroom_widgets import make_table
from client.ui.exam_assignment_labels import PROGRESS_LABELS, WINDOW_LABELS
from client.ui.student.exam_notice import exam_start_notice
from client.ui.utils import BG_DARK, BG_ELEVATED, BG_HOVER, DANGER, FONT, SUCCESS, TEXT_MUTED, style_treeview


class MyClassroomsPanel(ctk.CTkFrame):
    def __init__(self, master, connection, token, on_start_exam):
        super().__init__(master, fg_color="transparent")
        self.worker = RequestWorker(connection, token)
        self.on_start_exam = on_start_exam
        self.selected_class = None
        self.exam_generation = 0
        self.exams = {}
        self.start_notice = None
        self._build_ui()
        self._refresh()
        self.poll_job = self.after(75, self._poll)

    def _build_ui(self):
        style_treeview(ttk.Style(self))
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(22, 15))
        ctk.CTkLabel(header, text="Lớp của tôi", font=(FONT, 28, "bold")).pack(side="left")
        self.refresh = ctk.CTkButton(
            header, text="↻  Làm mới", width=100, fg_color=BG_ELEVATED,
            hover_color=BG_HOVER, command=self._refresh,
        )
        self.refresh.pack(side="right")

        join_card = ctk.CTkFrame(self, fg_color=BG_DARK, border_width=1)
        join_card.pack(fill="x", padx=24, pady=(0, 12))
        ctk.CTkLabel(join_card, text="Mã lớp", font=(FONT, 13, "bold")).pack(side="left", padx=(14, 8))
        self.code = ctk.CTkEntry(join_card, width=190, height=38, placeholder_text="8 ký tự từ giáo viên")
        self.code.pack(side="left", padx=(0, 8), pady=11)
        self.code.bind("<Return>", lambda _: self._join())
        self.join = ctk.CTkButton(join_card, text="Tham gia lớp", width=122, height=38, command=self._join)
        self.join.pack(side="left", padx=(0, 14))

        table = ctk.CTkFrame(self, fg_color=BG_DARK, border_width=1)
        table.pack(fill="x", padx=24)
        self.tree = make_table(table, (("name", "Tên lớp", 240, "w"), ("teacher", "Giáo viên phụ trách", 215, "w")))
        self.tree.configure(height=3)
        self.tree.bind("<<TreeviewSelect>>", self._select_class)

        exam_header = ctk.CTkFrame(self, fg_color="transparent")
        exam_header.pack(fill="x", padx=24, pady=(12, 5))
        self.exam_title = ctk.CTkLabel(
            exam_header, text="Đề thi được giao", font=(FONT, 17, "bold"), anchor="w",
        )
        self.exam_title.pack(side="left")
        self.start_button = ctk.CTkButton(
            exam_header, text="Vào thi", state="disabled", command=self._start_selected_exam,
        )
        self.start_button.pack(side="right")
        exams = ctk.CTkFrame(self, fg_color=BG_DARK, border_width=1)
        exams.pack(fill="both", expand=True, padx=24)
        self.exam_tree = make_table(exams, (
            ("title", "Đề thi", 145, "w"), ("open", "Giờ mở", 137, "w"),
            ("close", "Hạn nộp", 137, "w"), ("window", "Lịch thi", 95, "w"),
            ("progress", "Tiến độ", 115, "w"),
        ))
        self.exam_tree.configure(height=3)
        self.exam_tree.bind("<<TreeviewSelect>>", self._update_start_button)
        self.exam_tree.bind("<Double-1>", self._start_selected_exam)
        self.exam_tree.bind("<Return>", self._start_selected_exam)
        self.exam_status = ctk.CTkLabel(self, text="Chọn một lớp để xem đề được giao.", text_color=TEXT_MUTED)
        self.exam_status.pack(anchor="w", padx=24, pady=(3, 0))
        self.status = ctk.CTkLabel(self, text="", text_color=TEXT_MUTED, font=(FONT, 12))
        self.status.pack(anchor="w", padx=24, pady=(7, 12))

    def _poll(self):
        self.poll_job = self.after(75, self._poll)
        self.worker.dispatch()

    def _set_busy(self, busy):
        state = "disabled" if busy else "normal"
        self.join.configure(state=state)
        self.refresh.configure(state=state)
        self.code.configure(state=state)

    def _refresh(self, joined_message=None):
        self._set_busy(True)
        self.worker.request("GET_CLASSROOMS", {}, lambda response: self._show_classes(response, joined_message))

    def _show_classes(self, response, joined_message):
        self._set_busy(False)
        if response["status"] != "SUCCESS":
            message = response["message"]
            if joined_message:
                message = f"{joined_message} Chưa tải được danh sách lớp."
            self.status.configure(text=message, text_color=DANGER)
            return
        selected = self.selected_class
        self.tree.delete(*self.tree.get_children())
        for row in response["data"]:
            self.tree.insert("", "end", iid=str(row["id"]), values=(row["name"], row["teacher_name"] or "Chưa phân công"))
        count = len(response["data"])
        fallback = f"{count} lớp đã tham gia" if count else "Bạn chưa tham gia lớp nào."
        self.status.configure(text=joined_message or fallback, text_color=SUCCESS if joined_message else TEXT_MUTED)

        if selected is not None and self.tree.exists(str(selected)):
            self.tree.selection_set(str(selected))
        elif self.tree.get_children():
            self.tree.selection_set(self.tree.get_children()[0])
        self._select_class()

    def _select_class(self, _event=None):
        selected = self.tree.selection()
        classroom_id = int(selected[0]) if selected else None
        if _event is not None and classroom_id == self.selected_class:
            return
        self.selected_class = classroom_id
        self.exam_generation += 1
        generation = self.exam_generation
        self.exams.clear()
        self.exam_tree.delete(*self.exam_tree.get_children())
        self._update_start_button()
        if classroom_id is None:
            self.exam_status.configure(text="Chọn một lớp để xem đề được giao.", text_color=TEXT_MUTED)
            return
        self.exam_status.configure(text="Đang tải đề thi…", text_color=TEXT_MUTED)
        self.worker.request(
            "GET_STUDENT_CLASSROOM_EXAMS", {"classroom_id": classroom_id},
            lambda response: self._show_exams(generation, response),
        )

    def _show_exams(self, generation, response):
        if generation != self.exam_generation:
            return
        if response["status"] != "SUCCESS":
            self.exam_status.configure(text=response["message"], text_color=DANGER)
            return
        self.exams = {str(row["id"]): row for row in response["data"]}
        for key, exam in self.exams.items():
            self.exam_tree.insert("", "end", iid=key, values=(
                exam["title"], exam["opens_at"], exam["closes_at"],
                WINDOW_LABELS[exam["window_status"]], PROGRESS_LABELS[exam["progress"]],
            ))
        message = "Giờ mở và hạn nộp theo giờ Việt Nam (UTC+7)." if self.exams else "Lớp này chưa có đề được giao."
        self.exam_status.configure(text=message, text_color=TEXT_MUTED)

    def _selected_exam(self):
        selected = self.exam_tree.selection()
        return self.exams.get(selected[0]) if selected else None

    def _update_start_button(self, _event=None):
        exam = self._selected_exam()
        can_start = (exam and exam["window_status"] == "OPEN"
                     and exam["progress"] in ("NOT_STARTED", "IN_PROGRESS"))
        self.start_button.configure(state="normal" if can_start else "disabled")

    def _start_selected_exam(self, _event=None):
        if self.start_notice is not None or self.start_button.cget("state") == "disabled":
            return
        exam = self._selected_exam()
        if exam:
            self.start_notice = exam_start_notice(
                self, exam, lambda: self._confirm_start(exam), self._dismiss_start,
            )

    def _dismiss_start(self):
        self.start_notice.destroy()
        self.start_notice = None

    def _confirm_start(self, exam):
        self._dismiss_start()
        self.on_start_exam(exam)

    def _join(self):
        if self.join.cget("state") == "disabled":
            return
        code = self.code.get().strip()
        if len(code) != 8:
            self.status.configure(text="Nhập mã lớp gồm 8 ký tự do giáo viên gửi.", text_color=DANGER)
            return
        self._set_busy(True)
        self.worker.request("JOIN_CLASSROOM", {"code": code}, self._on_join)

    def _on_join(self, response):
        self._set_busy(False)
        if response["status"] != "SUCCESS":
            self.status.configure(text=response["message"], text_color=DANGER)
            return
        self.code.delete(0, "end")
        self._refresh(joined_message=response["message"])

    def destroy(self):
        self.after_cancel(self.poll_job)
        self.worker.stop()
        super().destroy()
