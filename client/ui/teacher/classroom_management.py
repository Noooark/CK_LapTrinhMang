from tkinter import ttk

import customtkinter as ctk

from client.request_worker import RequestWorker
from client.ui.classroom_widgets import make_table, prompt_text
from client.ui.utils import (
    ACCENT_TEXT, BG_BORDER, BG_DARK, BG_ELEVATED, BG_HOVER, DANGER, FONT, TEXT_MUTED,
    ask_yes_no, style_treeview,
)


class ClassroomManagementPanel(ctk.CTkFrame):
    def __init__(self, master, connection, token):
        super().__init__(master, fg_color="transparent")
        self.worker = RequestWorker(connection, token)
        self.classes = {}
        self.classroom_id = None
        self.roster_generation = 0
        self.roster_loaded = False
        self.busy = False

        self._build_ui()
        self._refresh()
        self.poll_job = self.after(75, self._poll)

    def _build_ui(self):
        style_treeview(ttk.Style(self))
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(22, 16))
        ctk.CTkLabel(header, text="Quản lý lớp học", font=(FONT, 28, "bold")).pack(side="left")
        self.create_button = ctk.CTkButton(
            header, text="+ Thêm lớp", height=38, command=lambda: self._edit_class(create=True),
        )
        self.create_button.pack(side="right")
        self.refresh_button = ctk.CTkButton(
            header, text="↻  Làm mới", width=100, height=38, fg_color=BG_ELEVATED,
            hover_color=BG_HOVER, command=self._refresh,
        )
        self.refresh_button.pack(side="right", padx=(0, 8))

        workspace = ctk.CTkFrame(self, fg_color="transparent")
        workspace.grid(row=1, column=0, sticky="nsew", padx=24)
        workspace.grid_columnconfigure(1, weight=1)
        workspace.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(workspace, fg_color=BG_DARK, border_width=1, border_color=BG_BORDER)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(left, text="Danh sách lớp", font=(FONT, 15, "bold")).grid(
            row=0, column=0, sticky="w", padx=13, pady=(12, 9),
        )
        table = ctk.CTkFrame(left, fg_color="transparent")
        table.grid(row=1, column=0, sticky="nsew", padx=8)
        self.class_tree = make_table(table, (
            ("name", "Tên lớp", 151, "w"), ("count", "Sĩ số", 64, "center"),
        ))
        self.class_tree.bind("<<TreeviewSelect>>", self._select_class)

        class_actions = ctk.CTkFrame(left, fg_color="transparent")
        class_actions.grid(row=2, column=0, sticky="ew", padx=10, pady=10)
        self.edit_button = ctk.CTkButton(
            class_actions, text="Đổi tên", width=92, fg_color=BG_ELEVATED, hover_color=BG_HOVER,
            command=lambda: self._edit_class(create=False),
        )
        self.edit_button.pack(side="left")
        self.delete_button = ctk.CTkButton(
            class_actions, text="Xóa lớp", width=92, fg_color="#472A39", hover_color="#5B3245",
            text_color=DANGER, command=self._delete_class,
        )
        self.delete_button.pack(side="right")

        right = ctk.CTkFrame(workspace, fg_color=BG_DARK, border_width=1, border_color=BG_BORDER)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(3, weight=1)
        self.roster_title = ctk.CTkLabel(
            right, text="Học sinh trong lớp", font=(FONT, 17, "bold"), wraplength=430, justify="left",
        )
        self.roster_title.grid(row=0, column=0, sticky="w", padx=14, pady=(12, 2))
        self.roster_status = ctk.CTkLabel(
            right, text="Chọn một lớp để xem danh sách học sinh.", font=(FONT, 12), text_color=TEXT_MUTED,
        )
        self.roster_status.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 8))

        code_bar = ctk.CTkFrame(right, fg_color=BG_ELEVATED)
        code_bar.grid(row=2, column=0, sticky="ew", padx=9, pady=(0, 7))
        self.code_label = ctk.CTkLabel(
            code_bar, text="Mã tham gia: —", font=(FONT, 13, "bold"), text_color=ACCENT_TEXT,
        )
        self.code_label.pack(side="left", padx=10, pady=6)
        self.copy_code_button = ctk.CTkButton(
            code_bar, text="Sao chép mã", width=112, command=self._copy_code,
        )
        self.copy_code_button.pack(side="right", padx=6, pady=5)

        roster = ctk.CTkFrame(right, fg_color="transparent")
        roster.grid(row=3, column=0, sticky="nsew", padx=8)
        self.student_tree = make_table(roster, (
            ("name", "Họ và tên", 175, "w"), ("username", "Tên đăng nhập", 152, "w"),
        ))
        self.student_tree.bind("<<TreeviewSelect>>", lambda _: self._update_actions())

        roster_actions = ctk.CTkFrame(right, fg_color="transparent")
        roster_actions.grid(row=4, column=0, sticky="ew", padx=10, pady=10)
        self.add_student_button = ctk.CTkButton(
            roster_actions, text="+ Thêm học sinh", width=128, command=self._add_student,
        )
        self.add_student_button.pack(side="left")
        self.remove_student_button = ctk.CTkButton(
            roster_actions, text="Gỡ khỏi lớp", width=112, fg_color=BG_ELEVATED,
            hover_color=BG_HOVER, command=self._remove_student,
        )
        self.remove_student_button.pack(side="left", padx=(8, 0))

        self.status = ctk.CTkLabel(self, text="", text_color=TEXT_MUTED, font=(FONT, 12))
        self.status.grid(row=2, column=0, sticky="w", padx=24, pady=(6, 12))

    def _poll(self):
        self.poll_job = self.after(75, self._poll)
        self.worker.dispatch()

    def _update_actions(self):
        can_edit = self.classroom_id is not None and not self.busy
        for button in (self.edit_button, self.delete_button, self.copy_code_button):
            button.configure(state="normal" if can_edit else "disabled")
        for button in (self.create_button, self.refresh_button):
            button.configure(state="disabled" if self.busy else "normal")
        can_change_roster = can_edit and self.roster_loaded
        self.add_student_button.configure(state="normal" if can_change_roster else "disabled")
        self.remove_student_button.configure(
            state="normal" if can_change_roster and self.student_tree.selection() else "disabled",
        )

    def _set_busy(self, busy):
        self.busy = busy
        self._update_actions()

    def _refresh(self, select_id=None):
        self._set_busy(True)
        self.status.configure(text="Đang tải lớp học…", text_color=TEXT_MUTED)
        self.worker.request("GET_CLASSROOMS", {}, lambda response: self._show_classes(response, select_id))

    def _show_classes(self, response, select_id):
        if response["status"] != "SUCCESS":
            self._set_busy(False)
            self.status.configure(text=response["message"], text_color=DANGER)
            return
        self.classes = {row["id"]: row for row in response["data"]}
        self.class_tree.delete(*self.class_tree.get_children())
        for row in self.classes.values():
            self.class_tree.insert("", "end", iid=str(row["id"]), values=(row["name"], row["student_count"]))

        selected = self.classroom_id if select_id is None else select_id
        self.classroom_id = selected if selected in self.classes else None
        if self.classroom_id is not None:
            self.class_tree.selection_set(str(self.classroom_id))
            self.class_tree.see(str(self.classroom_id))
        self._load_roster()
        self._set_busy(False)
        self.status.configure(
            text=f"{len(self.classes)} lớp học" if self.classes else "Chưa có lớp học. Bấm Thêm lớp để bắt đầu.",
            text_color=TEXT_MUTED,
        )

    def _select_class(self, _event):
        selected = self.class_tree.selection()
        classroom_id = int(selected[0]) if selected else None
        if classroom_id != self.classroom_id:
            self.classroom_id = classroom_id
            self._load_roster()

    def _load_roster(self):
        self.roster_generation += 1
        generation = self.roster_generation
        self.roster_loaded = False
        self.student_tree.delete(*self.student_tree.get_children())
        classroom_id = self.classroom_id
        if classroom_id is None:
            self.code_label.configure(text="Mã tham gia: —")
            self.roster_title.configure(text="Học sinh trong lớp")
            self.roster_status.configure(text="Chọn một lớp để xem danh sách học sinh.", text_color=TEXT_MUTED)
        else:
            row = self.classes[classroom_id]
            self.code_label.configure(text=f"Mã tham gia: {row['join_code']}")
            self.roster_title.configure(text=f"Học sinh lớp {row['name']}")
            self.roster_status.configure(text="Đang tải học sinh…", text_color=TEXT_MUTED)
            self.worker.request(
                "GET_CLASSROOM_STUDENTS", {"classroom_id": classroom_id},
                lambda response: self._show_roster(generation, response),
            )
        self._update_actions()

    def _show_roster(self, generation, response):
        if generation != self.roster_generation:
            return
        if response["status"] != "SUCCESS":
            self.roster_status.configure(text=response["message"], text_color=DANGER)
            return
        rows = response["data"]
        for student in rows:
            self.student_tree.insert(
                "", "end", iid=str(student["id"]),
                values=(student["full_name"], student["username"]),
            )
        self.roster_loaded = True
        self.roster_status.configure(text=f"{len(rows)} học sinh" if rows else "Lớp này chưa có học sinh.")
        self._update_actions()

    def _edit_class(self, *, create):
        classroom_id = self.classroom_id
        command = "CREATE_CLASSROOM" if create else "UPDATE_CLASSROOM"
        prompt_text(
            self, "Thêm lớp" if create else "Đổi tên lớp", "Tên lớp", "Lưu lớp",
            lambda name: self._change(command, {"classroom_id": classroom_id, "name": name}),
            initial="" if create else self.classes[classroom_id]["name"], limit=100,
        )

    def _copy_code(self):
        code = self.classes[self.classroom_id]["join_code"]
        self.clipboard_clear()
        self.clipboard_append(code)
        self.status.configure(text="Đã sao chép mã tham gia.", text_color=TEXT_MUTED)

    def _delete_class(self):
        classroom_id = self.classroom_id
        name = self.classes[classroom_id]["name"]
        if ask_yes_no("Xóa lớp", f"Xóa lớp “{name}” và danh sách thành viên của lớp này?", parent=self):
            self._change("DELETE_CLASSROOM", {"classroom_id": classroom_id})

    def _add_student(self):
        classroom_id = self.classroom_id
        prompt_text(
            self, "Thêm học sinh", "Tên đăng nhập của học sinh", "Thêm vào lớp",
            lambda username: self._change(
                "ADD_CLASSROOM_STUDENT", {"classroom_id": classroom_id, "username": username},
            ),
            limit=50,
        )

    def _remove_student(self):
        selected = self.student_tree.selection()
        if selected:
            name = self.student_tree.set(selected[0], "name")
            classroom_id = self.classroom_id
            if ask_yes_no("Gỡ học sinh", f"Gỡ “{name}” khỏi lớp này?", parent=self):
                self._change(
                    "REMOVE_CLASSROOM_STUDENT", {"classroom_id": classroom_id, "student_id": int(selected[0])},
                )

    def _change(self, command, data):
        self._set_busy(True)
        self.status.configure(text="Đang lưu thay đổi…", text_color=TEXT_MUTED)
        self.worker.request(command, data, self._on_change)

    def _on_change(self, response):
        if response["status"] == "SUCCESS":
            result = response["data"] or {}
            self._refresh(select_id=result.get("id"))
        else:
            self._set_busy(False)
            self.status.configure(text=response["message"], text_color=DANGER)

    def destroy(self):
        self.after_cancel(self.poll_job)
        self.worker.stop()
        super().destroy()
