import csv
from collections import Counter
from datetime import datetime, timedelta, timezone
from textwrap import shorten
from tkinter import TclError, filedialog, ttk

import customtkinter as ctk

from client.request_worker import RequestWorker
from client.ui.classroom_widgets import make_table
from client.ui.exam_assignment_labels import PROGRESS_LABELS, WINDOW_LABELS
from client.ui.teacher.exam_publication import ExamPublicationDialog
from client.ui.utils import (
    ScrollableFrame,
    ACCENT_GLOW, ACCENT_TEXT, BG_BORDER, BG_DARK, BG_ELEVATED, BG_HOVER, DANGER,
    FONT, SUCCESS, TEXT_MUTED, TEXT_PRIMARY, WARNING, style_treeview,
)


class ExamAssignmentsPanel(ctk.CTkFrame):
    def __init__(self, master, connection, token):
        super().__init__(master, fg_color="transparent")
        self.worker = RequestWorker(connection, token)
        self.assignments = {}
        self.selected = None
        self.assignment_buttons = {}
        self.rows = []
        self.progress_loaded = False
        self.generation = 0
        self._build_ui()
        self._refresh()
        self.poll_job = self.after(75, self._poll)

    def _build_ui(self):
        style = ttk.Style(self)
        style_treeview(style)
        style.configure("Assignments.Treeview", rowheight=34)
        style.configure("Assignments.Treeview.Heading", padding=(5, 8))

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=22, pady=(18, 13))
        ctk.CTkLabel(header, text="Giao đề và tiến độ", font=(FONT, 27, "bold")).pack(side="left")
        self.create = ctk.CTkButton(header, text="+ Giao đề", width=102, height=36, command=self._open_assignment)
        self.create.pack(side="right")
        self.refresh = ctk.CTkButton(
            header, text="↻  Làm mới", width=94, height=36, fg_color=BG_ELEVATED,
            hover_color=BG_HOVER, command=self._refresh,
        )
        self.refresh.pack(side="right", padx=(0, 8))

        workspace = ctk.CTkFrame(self, fg_color="transparent")
        workspace.pack(fill="both", expand=True, padx=22)
        workspace.grid_columnconfigure(1, weight=1)
        workspace.grid_rowconfigure(0, weight=1)
        self._build_assignment_list(workspace)
        self._build_class_details(workspace)

        self.status = ctk.CTkLabel(self, text="", text_color=TEXT_MUTED, height=22, anchor="w")
        self.status.pack(fill="x", padx=22, pady=(3, 8))

    def _build_assignment_list(self, parent):
        panel = ctk.CTkFrame(parent, fg_color=BG_DARK, border_width=1, border_color=BG_BORDER)
        panel.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        ctk.CTkLabel(panel, text="Đề đã giao", font=(FONT, 15, "bold")).pack(
            anchor="w", padx=12, pady=(11, 1),
        )
        self.assignment_count = ctk.CTkLabel(panel, text="Đang tải…", font=(FONT, 11), text_color=TEXT_MUTED)
        self.assignment_count.pack(anchor="w", padx=12)
        self.assignment_list = ScrollableFrame(panel, width=168, fg_color="transparent", corner_radius=0)
        self.assignment_list.pack(fill="both", expand=True, padx=6, pady=(5, 8))

    def _build_class_details(self, parent):
        detail = ctk.CTkFrame(parent, fg_color="transparent")
        detail.grid(row=0, column=1, sticky="nsew")
        detail.grid_columnconfigure(0, weight=1)
        detail.grid_rowconfigure(3, weight=1)

        overview = ctk.CTkFrame(detail, fg_color=BG_DARK, border_width=1, border_color=BG_BORDER)
        overview.grid(row=0, column=0, sticky="ew", pady=(0, 9))
        overview.grid_columnconfigure(0, weight=1)
        self.progress_title = ctk.CTkLabel(
            overview, text="Chọn một đề đã giao", font=(FONT, 17, "bold"), anchor="w", justify="left", wraplength=430,
        )
        self.progress_title.grid(row=0, column=0, padx=(13, 6), pady=(10, 0), sticky="ew")
        self.window_label = ctk.CTkLabel(overview, text="", corner_radius=7, padx=9, font=(FONT, 11, "bold"))
        self.window_label.grid(row=0, column=1, padx=(6, 12), pady=(10, 0), sticky="ne")
        self.window_label.grid_remove()
        self.class_label = ctk.CTkLabel(
            overview, text="", text_color=ACCENT_TEXT, font=(FONT, 12, "bold"), wraplength=435, justify="left",
        )
        self.class_label.grid(row=1, column=0, columnspan=2, padx=13, sticky="w")
        self.schedule_label = ctk.CTkLabel(
            overview, text="Chọn một lớp ở danh sách bên trái để xem tiến độ.", text_color=TEXT_MUTED,
            justify="left", anchor="w", font=(FONT, 11), wraplength=435,
        )
        self.schedule_label.grid(row=2, column=0, columnspan=2, padx=13, pady=(0, 8), sticky="ew")

        metrics = ctk.CTkFrame(detail, fg_color="transparent")
        metrics.grid(row=1, column=0, sticky="ew", pady=(0, 9))
        metrics.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="progress")
        self.metrics = {}
        for col, (key, label, color) in enumerate((
            ("NOT_STARTED", "Chưa làm", TEXT_PRIMARY), ("IN_PROGRESS", "Đang làm", WARNING),
            ("SUBMITTED", "Đã nộp", SUCCESS), ("EXPIRED", "Hết giờ", DANGER),
        )):
            card = ctk.CTkFrame(metrics, fg_color=BG_DARK, border_width=1, border_color=BG_BORDER)
            card.grid(row=0, column=col, sticky="ew", padx=(0, 7 if col < 3 else 0))
            value = ctk.CTkLabel(card, text="—", text_color=color, font=(FONT, 21, "bold"))
            value.pack(anchor="w", padx=11, pady=(4, 0))
            ctk.CTkLabel(card, text=label, text_color=TEXT_MUTED, font=(FONT, 11)).pack(
                anchor="w", padx=11, pady=(0, 4),
            )
            self.metrics[key] = value

        toolbar = ctk.CTkFrame(detail, fg_color="transparent")
        toolbar.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        ctk.CTkLabel(toolbar, text="Bảng điểm", font=(FONT, 15, "bold")).pack(side="left")
        self.publication = ctk.CTkButton(
            toolbar, text="Công bố kết quả", width=120, height=30, state="disabled", command=self._publication,
        )
        self.publication.pack(side="right")
        self.export = ctk.CTkButton(
            toolbar, text="Xuất CSV", width=80, height=30, fg_color=BG_ELEVATED, hover_color=BG_HOVER,
            state="disabled", command=self._export,
        )
        self.export.pack(side="right", padx=7)
        self.filter = ctk.CTkOptionMenu(
            toolbar, width=125, height=30, values=["Tất cả", *PROGRESS_LABELS.values()],
            command=lambda _: self._render_progress(),
        )
        self.filter.pack(side="right")

        table = ctk.CTkFrame(detail, fg_color=BG_DARK, border_width=1, border_color=BG_BORDER)
        table.grid(row=3, column=0, sticky="nsew")
        self.progress_tree = make_table(table, (
            ("student", "Họ và tên", 110, "w"), ("username", "Tài khoản", 112, "w"),
            ("progress", "Tiến độ", 88, "w"), ("score", "Điểm", 46, "center"),
            ("correct", "Đúng", 63, "center"), ("submitted", "Thời điểm nộp", 134, "w"),
        ))
        self.progress_tree.configure(height=3, style="Assignments.Treeview")
        for key, color in (("IN_PROGRESS", WARNING), ("SUBMITTED", SUCCESS), ("EXPIRED", DANGER)):
            self.progress_tree.tag_configure(key, foreground=color)
        self.table_notice = ctk.CTkLabel(
            table, text="Chọn đề để xem bảng điểm.", text_color=TEXT_MUTED, fg_color=BG_DARK,
        )
        self.table_notice.place(relx=0.5, rely=0.55, anchor="center")

        self.progress_status = ctk.CTkLabel(detail, text="", text_color=TEXT_MUTED, height=23, anchor="w")
        self.progress_status.grid(row=4, column=0, sticky="ew")

    def _poll(self):
        self.poll_job = self.after(75, self._poll)
        self.worker.dispatch()

    def _refresh(self):
        self.refresh.configure(state="disabled")
        self.worker.request("GET_TEACHER_EXAM_ASSIGNMENTS", {}, self._show_assignments)

    def _show_assignments(self, response):
        self.refresh.configure(state="normal")
        if response["status"] != "SUCCESS":
            self.status.configure(text=response["message"], text_color=DANGER)
            return
        selected = self.selected
        self.assignments = {f"{row['id']}:{row['classroom_id']}": row for row in response["data"]}
        for child in self.assignment_list.winfo_children():
            child.destroy()
        self.assignment_buttons.clear()
        count = len(self.assignments)
        self.assignment_count.configure(text=f"{count} lịch thi" if count else "Chưa có lịch thi")
        for key, row in self.assignments.items():
            title = shorten(row["title"], width=23, placeholder="…")
            classroom = shorten(row["classroom_name"], width=23, placeholder="…")
            button = ctk.CTkButton(
                self.assignment_list, text=f"{title}\n{classroom}", height=58,
                anchor="w", corner_radius=8, font=(FONT, 12),
                border_width=1, border_color=BG_BORDER,
                fg_color=BG_DARK, hover_color=BG_HOVER,
                command=lambda key=key: self._select_assignment(key),
            )
            button.pack(fill="x", padx=2, pady=(0, 6))
            self.assignment_buttons[key] = button
        if not count:
            ctk.CTkLabel(
                self.assignment_list, text="Bấm Giao đề để thêm lịch thi cho lớp.", wraplength=150,
                text_color=TEXT_MUTED, justify="left",
            ).pack(anchor="w", padx=5, pady=5)
        self._select_assignment(selected if selected in self.assignments else next(iter(self.assignments), None))

    def _select_assignment(self, key):
        if key != self.selected:
            self.filter.set("Tất cả")
        self.selected = key
        self.generation += 1
        generation = self.generation
        self.rows = []
        self.progress_loaded = False
        self.export.configure(state="disabled")
        self.progress_tree.delete(*self.progress_tree.get_children())
        self.progress_status.configure(text="", text_color=TEXT_MUTED)
        for value in self.metrics.values():
            value.configure(text="—")
        for item, button in self.assignment_buttons.items():
            button.configure(
                fg_color=ACCENT_GLOW if item == key else BG_DARK,
                border_color=ACCENT_TEXT if item == key else BG_BORDER,
            )
        row = self.assignments.get(key)
        self.publication.configure(state="normal" if row else "disabled")
        self.filter.configure(state="normal" if row else "disabled")
        if not row:
            self.progress_title.configure(text="Chọn một đề đã giao")
            self.class_label.configure(text="")
            self.schedule_label.configure(text="Chọn một lớp ở danh sách bên trái để xem tiến độ.")
            self.window_label.grid_remove()
            self._show_table_notice("Chọn đề để xem bảng điểm.")
            return
        self.progress_title.configure(text=row["title"])
        self.class_label.configure(text=row["classroom_name"])
        self.schedule_label.configure(
            text=f"Mở {row['opens_at']}   ·   Hạn nộp {row['closes_at']}   ·   UTC+7",
        )
        window = row["window_status"]
        self.window_label.configure(
            text=WINDOW_LABELS[window],
            text_color={"OPEN": SUCCESS, "SCHEDULED": ACCENT_TEXT, "CLOSED": TEXT_MUTED}[window],
            fg_color=BG_ELEVATED,
        )
        self.window_label.grid()
        self._show_table_notice("Đang tải bảng điểm…")
        self.worker.request(
            "GET_CLASSROOM_EXAM_PROGRESS", {"exam_id": row["id"], "classroom_id": row["classroom_id"]},
            lambda response: self._show_progress(generation, response),
        )

    def _show_table_notice(self, message):
        self.table_notice.configure(text=message)
        self.table_notice.place(relx=0.5, rely=0.55, anchor="center")

    def _show_progress(self, generation, response):
        if generation != self.generation:
            return
        if response["status"] != "SUCCESS":
            self._show_table_notice("Không tải được bảng điểm.")
            self.progress_status.configure(text=response["message"], text_color=DANGER)
            return
        self.rows = response["data"]
        self.progress_loaded = True
        self.export.configure(state="normal" if self.rows else "disabled")
        counts = Counter(row["progress"] for row in self.rows)
        for key, value in self.metrics.items():
            value.configure(text=str(counts[key]))
        self._render_progress()

    def _render_progress(self):
        if not self.progress_loaded:
            return
        choice = self.filter.get()
        self.progress_tree.delete(*self.progress_tree.get_children())
        for row in self.rows:
            label = PROGRESS_LABELS[row["progress"]]
            if choice in ("Tất cả", label):
                self.progress_tree.insert("", "end", iid=str(row["id"]), tags=(row["progress"],), values=(
                    row["full_name"], row["username"], "Hết giờ" if row["progress"] == "EXPIRED" else label,
                    f"{row['score']:g}" if row["score"] is not None else "—",
                    f"{row['correct_count']}/{row['total_questions']}" if row["correct_count"] is not None else "—",
                    (row["submitted_at"] or "")[:16] or "—",
                ))
        visible = len(self.progress_tree.get_children())
        if visible:
            self.table_notice.place_forget()
        else:
            self._show_table_notice("Không có sinh viên ở trạng thái này." if self.rows else "Lớp chưa có sinh viên.")
        self.progress_status.configure(text=f"Hiển thị {visible}/{len(self.rows)} sinh viên", text_color=TEXT_MUTED)

    def _publication(self):
        row = self.assignments.get(self.selected)
        if row:
            ExamPublicationDialog(self, self.worker, row["id"], self._publication_saved)

    def _publication_saved(self, message):
        self.status.configure(text=message, text_color=SUCCESS)

    @staticmethod
    def _safe_csv_text(value):
        if value and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    def _export(self):
        assignment = self.assignments.get(self.selected)
        if not assignment or not self.rows:
            return
        rows = self.rows.copy()
        target = filedialog.asksaveasfilename(
            parent=self, defaultextension=".csv", filetypes=[("CSV", "*.csv")],
            initialfile=f"bang-diem-lop-{assignment['classroom_id']}-de-{assignment['id']}.csv",
        )
        if not target:
            return
        try:
            with open(target, "w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file)
                writer.writerow(("Lớp", "Đề thi", "Họ và tên", "Tên đăng nhập", "Tiến độ",
                                 "Điểm / 10", "Số câu đúng", "Tổng số câu", "Thời điểm nộp"))
                for row in rows:
                    writer.writerow((
                        self._safe_csv_text(assignment["classroom_name"]), self._safe_csv_text(assignment["title"]),
                        self._safe_csv_text(row["full_name"]), self._safe_csv_text(row["username"]),
                        PROGRESS_LABELS[row["progress"]], row["score"], row["correct_count"],
                        row["total_questions"], row["submitted_at"],
                    ))
        except OSError as exc:
            self.status.configure(text=f"Không thể lưu bảng điểm: {exc}", text_color=DANGER)
            return
        self.status.configure(text=f"Đã xuất bảng điểm lớp {assignment['classroom_name']}.", text_color=SUCCESS)

    def _open_assignment(self):
        AssignmentDialog(self, self._assignment_saved)

    def _assignment_saved(self, message):
        self.status.configure(text=message, text_color=SUCCESS)
        self._refresh()

    def destroy(self):
        self.after_cancel(self.poll_job)
        self.worker.stop()
        super().destroy()


class AssignmentDialog(ctk.CTkToplevel):
    WAIT_FOR_TEACHER = "Chờ giáo viên công bố"
    PUBLISH_ON_SUBMIT = "Hiện điểm ngay khi nộp bài"

    def __init__(self, master, on_saved):
        super().__init__(master)
        self.worker = master.worker
        self.on_saved = on_saved
        self.exams = {}
        self.classes = {}
        self.saving = False
        self.title("Giao đề cho lớp")
        self.geometry("560x565")
        self.transient(master.winfo_toplevel())
        self._build_ui()
        self.update_idletasks()
        try:
            self.grab_set()
        except TclError:
            self.lift()
        self.worker.request("GET_EXAMS", {}, self._load_exams)
        self.worker.request("GET_CLASSROOMS", {}, self._load_classes)

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(5, weight=1)
        ctk.CTkLabel(self, text="Giao đề cho lớp", font=(FONT, 21, "bold")).grid(
            row=0, column=0, sticky="w", padx=18, pady=(12, 3),
        )
        self.exam = ctk.CTkOptionMenu(self, values=["Đang tải đề thi…"], state="disabled")
        self.exam.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 9))

        timing = ctk.CTkFrame(self, fg_color="transparent")
        timing.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 8))
        timing.grid_columnconfigure((0, 1), weight=1)
        now = datetime.now(timezone(timedelta(hours=7))).replace(second=0, microsecond=0)
        self.opens, self.closes = ctk.CTkEntry(timing, height=34), ctk.CTkEntry(timing, height=34)
        for column, (label, entry, value) in enumerate((
            ("Giờ mở", self.opens, now), ("Hạn nộp", self.closes, now + timedelta(hours=1)),
        )):
            ctk.CTkLabel(timing, text=label).grid(row=0, column=column, sticky="w", padx=(0, 8))
            entry.grid(row=1, column=column, sticky="ew", padx=(0, 8))
            entry.insert(0, value.strftime("%Y-%m-%d %H:%M"))
        ctk.CTkLabel(timing, text="YYYY-MM-DD HH:MM · Giờ Việt Nam (UTC+7)", text_color=TEXT_MUTED).grid(
            row=2, column=0, columnspan=2, sticky="w",
        )

        publication = ctk.CTkFrame(self, fg_color="transparent")
        publication.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 8))
        ctk.CTkLabel(publication, text="Công bố điểm").pack(side="left")
        self.score_policy = ctk.CTkOptionMenu(
            publication, values=[self.WAIT_FOR_TEACHER, self.PUBLISH_ON_SUBMIT],
        )
        self.score_policy.set(self.WAIT_FOR_TEACHER)
        self.score_policy.pack(side="left", fill="x", expand=True, padx=(10, 8))

        ctk.CTkLabel(self, text="Chọn một hoặc nhiều lớp").grid(row=4, column=0, sticky="w", padx=18)
        self.class_list = ScrollableFrame(self, height=130)
        self.class_list.grid(row=5, column=0, sticky="nsew", padx=18)
        self.notice = ctk.CTkLabel(self, text="", wraplength=510, text_color=DANGER, justify="left")
        self.notice.grid(row=6, column=0, sticky="w", padx=18)
        self.save = ctk.CTkButton(self, text="Giao đề", state="disabled", height=36, command=self._save)
        self.save.grid(row=7, column=0, sticky="e", padx=18, pady=(3, 12))

    def _load_exams(self, response):
        if not self.winfo_exists():
            return
        if response["status"] != "SUCCESS":
            self.notice.configure(text=response["message"])
            return
        self.exams = {f"{row['id']} · {row['title']}": row["id"]
                      for row in response["data"] if row["status"] == "DRAFT"}
        labels = list(self.exams) or ["Chưa có đề nháp. Tạo đề ở Quản lý đề thi."]
        self.exam.configure(values=labels, state="normal" if self.exams else "disabled")
        self.exam.set(labels[0])
        self._update_save()

    def _load_classes(self, response):
        if not self.winfo_exists():
            return
        if response["status"] != "SUCCESS":
            self.notice.configure(text=response["message"])
            return
        for row in response["data"]:
            value = ctk.BooleanVar(value=False)
            self.classes[row["id"]] = value
            ctk.CTkCheckBox(
                self.class_list, text=row["name"], variable=value, command=self._update_save,
            ).pack(anchor="w", padx=7, pady=4)
        if not self.classes:
            self.notice.configure(text="Tạo lớp học trước khi giao đề.")

    def _update_save(self):
        self.save.configure(state="normal" if not self.saving and self.exams and any(v.get() for v in self.classes.values())
                            else "disabled")

    def _save(self):
        data = {
            "exam_id": self.exams.get(self.exam.get()),
            "classroom_ids": [key for key, var in self.classes.items() if var.get()],
            "opens_at": self.opens.get().strip(),
            "closes_at": self.closes.get().strip(),
            "publish_scores_on_submit": self.score_policy.get() == self.PUBLISH_ON_SUBMIT,
        }
        self.saving = True
        self._update_save()
        self.worker.request("ASSIGN_CLASSROOM_EXAM", data, self._on_saved)

    def _on_saved(self, response):
        self.saving = False
        if response["status"] == "SUCCESS":
            if self.winfo_exists():
                self.destroy()
            self.on_saved(response["message"])
        elif self.winfo_exists():
            self.notice.configure(text=response["message"])
            self._update_save()
