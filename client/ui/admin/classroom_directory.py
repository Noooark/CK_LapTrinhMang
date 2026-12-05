from tkinter import ttk

import customtkinter as ctk

from client.request_worker import RequestWorker
from client.ui.classroom_widgets import make_table, prompt_text
from client.ui.utils import BG_DARK, BG_ELEVATED, BG_HOVER, DANGER, FONT, TEXT_MUTED, style_treeview


class ClassroomDirectoryPanel(ctk.CTkFrame):
    def __init__(self, master, connection, token):
        super().__init__(master, fg_color="transparent")
        self.worker = RequestWorker(connection, token)
        self.classes = {}
        self.busy = False
        self._build_ui()
        self._refresh()
        self.poll_job = self.after(75, self._poll)

    def _build_ui(self):
        style_treeview(ttk.Style(self))
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(22, 16))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text="Tra cứu lớp học", font=(FONT, 28, "bold")).grid(row=0, column=0, sticky="w")
        self.assign = ctk.CTkButton(header, text="Phân công giáo viên", width=175, command=self._assign_teacher)
        self.assign.grid(row=0, column=2, padx=(8, 0))
        self.assign.grid_remove()
        self.refresh = ctk.CTkButton(
            header, text="↻  Làm mới", width=100, fg_color=BG_ELEVATED,
            hover_color=BG_HOVER, command=self._refresh,
        )
        self.refresh.grid(row=0, column=1)

        filter_bar = ctk.CTkFrame(self, fg_color="transparent")
        filter_bar.pack(fill="x", padx=24, pady=(0, 12))
        ctk.CTkLabel(filter_bar, text="Tìm theo tên lớp hoặc giáo viên", text_color=TEXT_MUTED).pack(
            side="left", padx=(0, 10),
        )
        self.search = ctk.CTkEntry(filter_bar, width=300, height=38)
        self.search.pack(side="left")
        self.search.bind("<KeyRelease>", lambda _: self._render())
        table = ctk.CTkFrame(self, fg_color=BG_DARK, border_width=1)
        table.pack(fill="both", expand=True, padx=24)
        self.tree = make_table(table, (
            ("name", "Tên lớp", 205, "w"), ("teacher", "Giáo viên phụ trách", 190, "w"),
            ("username", "Tên đăng nhập", 145, "w"), ("count", "Sĩ số", 70, "center"),
        ))
        self.tree.bind("<<TreeviewSelect>>", lambda _: self._update_actions())
        self.status = ctk.CTkLabel(self, text="", text_color=TEXT_MUTED, font=(FONT, 12))
        self.status.pack(anchor="w", padx=24, pady=(7, 12))

    def _poll(self):
        self.poll_job = self.after(75, self._poll)
        self.worker.dispatch()

    def _update_actions(self):
        selected = self.tree.selection()
        row = self.classes.get(selected[0]) if selected else None
        if row and not row["teacher_username"]:
            self.assign.grid()
            self.assign.configure(state="disabled" if self.busy else "normal")
        else:
            self.assign.grid_remove()
        self.refresh.configure(state="disabled" if self.busy else "normal")

    def _refresh(self):
        self.busy = True
        self._update_actions()
        self.status.configure(text="Đang tải lớp học…", text_color=TEXT_MUTED)
        self.worker.request("GET_CLASSROOMS", {}, self._on_classes)

    def _on_classes(self, response):
        self.busy = False
        if response["status"] != "SUCCESS":
            self.status.configure(text=response["message"], text_color=DANGER)
            self._update_actions()
            return
        self.classes = {str(row["id"]): row for row in response["data"]}
        self._render()

    def _render(self):
        selection = self.tree.selection()
        query = self.search.get().strip().casefold()
        self.tree.delete(*self.tree.get_children())
        count = 0
        for key, row in self.classes.items():
            teacher = row["teacher_name"] or "Chưa phân công"
            username = row["teacher_username"] or ""
            if not any(query in value.casefold() for value in (row["name"], teacher, username)):
                continue
            self.tree.insert("", "end", iid=key, values=(row["name"], teacher, username or "—", row["student_count"]))
            count += 1
        if selection and self.tree.exists(selection[0]):
            self.tree.selection_set(selection[0])
        if not self.busy:
            self.status.configure(text=f"{count} lớp học", text_color=TEXT_MUTED)
        self._update_actions()

    def _assign_teacher(self):
        selection = self.tree.selection()
        if selection:
            row = self.classes[selection[0]]
            prompt_text(
                self, f"Phân công lớp {row['name']}", "Tên đăng nhập của giáo viên", "Phân công",
                lambda username: self._send_assignment(row["id"], username), limit=50,
            )

    def _send_assignment(self, classroom_id, username):
        self.busy = True
        self._update_actions()
        self.status.configure(text="Đang phân công giáo viên…", text_color=TEXT_MUTED)
        data = {"classroom_id": classroom_id, "username": username}
        self.worker.request("ASSIGN_CLASSROOM_TEACHER", data, self._on_assignment)

    def _on_assignment(self, response):
        if response["status"] == "SUCCESS":
            self._refresh()
        else:
            self.busy = False
            self._update_actions()
            self.status.configure(text=response["message"], text_color=DANGER)

    def destroy(self):
        self.after_cancel(self.poll_job)
        self.worker.stop()
        super().destroy()
