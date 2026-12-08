from tkinter import ttk

import customtkinter as ctk

from client.request_worker import RequestWorker
from client.ui.classroom_widgets import make_table
from client.ui.utils import BG_DARK, BG_ELEVATED, BG_HOVER, DANGER, FONT, SUCCESS, TEXT_MUTED, style_treeview


EVENT_LABELS = {
    "SERVER_START": "Máy chủ khởi động",
    "SERVER_STOP": "Máy chủ dừng",
    "SOCKET_OPENED": "Kết nối TCP",
    "SOCKET_CLOSED": "Đóng kết nối TCP",
    "LOGIN": "Đăng nhập",
    "RECONNECT": "Kết nối lại",
    "LOGOUT": "Đăng xuất",
    "DISCONNECT": "Mất kết nối",
    "TLS_ERROR": "Lỗi kết nối TLS",
    "CONNECTION_ERROR": "Lỗi xử lý kết nối",
    "CONNECTED": "Đang kết nối",
    "SERVER_INTERRUPTED": "Giờ ra chưa rõ",
}
VIEWS = {"Kết nối tài khoản": "accounts", "Sự kiện máy chủ": "events"}
ROLE_LABELS = {"ADMIN": "Quản trị viên", "TEACHER": "Giáo viên", "STUDENT": "Sinh viên"}


class ServerJournalPanel(ctk.CTkFrame):
    def __init__(self, master, connection, token):
        super().__init__(master, fg_color="transparent")
        self.worker = RequestWorker(connection, token)
        self.view = "accounts"
        self.before = None
        self.next_before = None
        self.query = ""
        self.pending = False
        self.generation = 0
        self._build_ui()
        self._load()
        self.poll_job = self.after(75, self._poll)
        self.refresh_job = self.after(5000, self._auto_refresh)

    def _build_ui(self):
        style = ttk.Style(self)
        style_treeview(style)
        style.configure("Journal.Treeview", rowheight=34)
        style.configure("Journal.Treeview.Heading", padding=(6, 7))

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=22, pady=(20, 10))
        ctk.CTkLabel(header, text="Nhật ký máy chủ", font=(FONT, 28, "bold")).pack(side="left")
        self.latest = ctk.CTkButton(header, text="↻  Mới nhất", width=100, height=36, command=self._latest)
        self.latest.pack(side="right")

        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.pack(fill="x", padx=22, pady=(0, 12))
        ctk.CTkSegmentedButton(
            toolbar, values=list(VIEWS), variable=ctk.StringVar(value=next(iter(VIEWS))),
            command=self._set_view, height=35,
        ).pack(side="left")
        self.search = ctk.CTkEntry(toolbar, placeholder_text="Tìm tài khoản hoặc địa chỉ IP", width=215, height=35)
        self.search.pack(side="right")
        self.search.bind("<Return>", lambda _: self._latest())
        ctk.CTkButton(toolbar, text="Tìm", width=52, height=35, fg_color=BG_ELEVATED,
                      hover_color=BG_HOVER, command=self._latest).pack(side="right", padx=(0, 6))

        tables = ctk.CTkFrame(self, fg_color="transparent")
        tables.pack(fill="both", expand=True, padx=22)
        tables.grid_rowconfigure(0, weight=1)
        tables.grid_columnconfigure(0, weight=1)
        self.tables = {}
        self.trees = {}
        for view, columns in (
            ("accounts", (
                ("user", "Tài khoản", 113, "w"), ("role", "Vai trò", 95, "w"),
                ("entered", "Thời gian vào", 145, "w"), ("exited", "Thời gian ra", 145, "w"),
                ("reason", "Trạng thái", 133, "w"), ("address", "IP / Cổng", 125, "w"),
            )),
            ("events", (
                ("time", "Thời gian", 146, "w"), ("event", "Sự kiện", 190, "w"),
                ("user", "Tài khoản", 125, "w"), ("address", "IP / Cổng", 136, "w"),
            )),
        ):
            frame = ctk.CTkFrame(tables, fg_color=BG_DARK, border_width=1)
            frame.grid(row=0, column=0, sticky="nsew")
            tree = make_table(frame, columns)
            tree.configure(style="Journal.Treeview")
            tree.tag_configure("CONNECTED", foreground=SUCCESS)
            self.tables[view] = frame
            self.trees[view] = tree
        self.tables["events"].grid_remove()

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=22, pady=(7, 12))
        self.status = ctk.CTkLabel(footer, text="", text_color=TEXT_MUTED, anchor="w", wraplength=500, justify="left")
        self.status.pack(side="left", fill="x", expand=True)
        self.older = ctk.CTkButton(
            footer, text="Xem cũ hơn", width=108, fg_color=BG_ELEVATED, hover_color=BG_HOVER,
            state="disabled", command=self._older,
        )
        self.older.pack(side="right")

    def _poll(self):
        self.poll_job = self.after(75, self._poll)
        self.worker.dispatch()

    def _auto_refresh(self):
        self.refresh_job = self.after(5000, self._auto_refresh)
        if self.before is None and not self.pending:
            self._load()

    def _set_view(self, label):
        self.tables[self.view].grid_remove()
        self.view = VIEWS[label]
        self.tables[self.view].grid()
        self._latest()

    def _latest(self):
        query = self.search.get().strip()
        if len(query) > 64:
            self.status.configure(text="Từ khóa tối đa 64 ký tự.", text_color=DANGER)
            return
        self.query = query
        self.before = None
        self._load()

    def _older(self):
        if self.next_before is not None:
            self.before = self.next_before
            self._load()

    def _load(self):
        self.pending = True
        self.generation += 1
        generation = self.generation
        self.older.configure(state="disabled")
        self.worker.request(
            "GET_SERVER_JOURNAL", {"view": self.view, "search": self.query, "before_id": self.before},
            lambda response: self._show(generation, response),
        )

    def _show(self, generation, response):
        if generation != self.generation:
            return
        self.pending = False
        tree = self.trees[self.view]
        if response["status"] != "SUCCESS":
            tree.delete(*tree.get_children())
            self.status.configure(text=response["message"], text_color=DANGER)
            return
        rows = response["data"]["rows"]
        self.next_before = response["data"]["next_before"]
        self.older.configure(state="normal" if self.next_before is not None else "disabled")
        selection = tree.selection()
        position = tree.yview()[0]
        tree.delete(*tree.get_children())
        for row in rows:
            if self.view == "accounts":
                state = row["exit_reason"]
                values = (row["username"], ROLE_LABELS.get(row["role"], row["role"]), row["entered_at"],
                          row["exited_at"], EVENT_LABELS[state], row["address"])
            else:
                state = row["event_type"]
                values = (row["occurred_at"], EVENT_LABELS[state], row["username"], row["address"])
            tree.insert("", "end", iid=str(row["id"]), values=tuple(value or "—" for value in values), tags=(state,))
        if selection and tree.exists(selection[0]):
            tree.selection_set(selection[0])
        tree.yview_moveto(position)
        total = f"{len(rows)} mục trên trang" if rows else "Chưa có mục phù hợp"
        self.status.configure(text=f"{total} · Giờ Việt Nam (UTC+7)", text_color=TEXT_MUTED)

    def destroy(self):
        self.after_cancel(self.poll_job)
        self.after_cancel(self.refresh_job)
        self.worker.stop()
        super().destroy()
