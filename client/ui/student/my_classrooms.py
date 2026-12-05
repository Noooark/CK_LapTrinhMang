from tkinter import ttk

import customtkinter as ctk

from client.request_worker import RequestWorker
from client.ui.classroom_widgets import make_table
from client.ui.utils import BG_DARK, BG_ELEVATED, BG_HOVER, DANGER, FONT, SUCCESS, TEXT_MUTED, style_treeview


class MyClassroomsPanel(ctk.CTkFrame):
    def __init__(self, master, connection, token):
        super().__init__(master, fg_color="transparent")
        self.worker = RequestWorker(connection, token)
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
        table.pack(fill="both", expand=True, padx=24)
        self.tree = make_table(table, (("name", "Tên lớp", 240, "w"), ("teacher", "Giáo viên phụ trách", 215, "w")))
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
        self.tree.delete(*self.tree.get_children())
        for row in response["data"]:
            self.tree.insert("", "end", iid=str(row["id"]), values=(row["name"], row["teacher_name"] or "Chưa phân công"))
        count = len(response["data"])
        fallback = f"{count} lớp đã tham gia" if count else "Bạn chưa tham gia lớp nào."
        self.status.configure(text=joined_message or fallback, text_color=SUCCESS if joined_message else TEXT_MUTED)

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
