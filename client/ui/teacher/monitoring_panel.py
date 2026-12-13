"""Teacher workspace for live attempts and reviewing alerts."""
import base64
from io import BytesIO
from time import monotonic
from tkinter import ttk

import customtkinter as ctk
from PIL import Image

from common.camera import CAMERA_EVENTS
from common.snapshots import MAX_BASE64_CHARS, MAX_HEIGHT, MAX_WIDTH
from client.request_worker import RequestWorker
from client.ui.utils import ACCENT_TEXT, BG_ELEVATED, BG_HOVER, FONT, WARNING_COLOR, style_treeview


EVENT_LABELS = {
    "FOCUS_LOST": "Rời cửa sổ",
    "FULLSCREEN_EXIT": "Thoát toàn màn hình",
    "EXAM_EXIT_REQUESTED": "Yêu cầu đóng cửa sổ",
    "HEARTBEAT_TIMEOUT": "Mất kết nối",
    "CAMERA_NO_FACE": "Không thấy khuôn mặt",
    "CAMERA_MULTIPLE_FACES": "Nhiều khuôn mặt",
    "CAMERA_PHONE_DETECTED": "Phát hiện điện thoại",
    "CAMERA_HEAD_TURNED": "Nghiêng hoặc quay đầu sang bên kéo dài",
    "CAMERA_DISCONNECTED": "Camera mất tín hiệu / đã tắt",
    "CAMERA_OBSTRUCTED": "Hình ảnh khó quan sát",
    "CAMERA_RECOVERED": "Camera hoạt động",
}


class MonitoringPanel(ctk.CTkFrame):
    POLL_SECONDS = 2

    def __init__(self, master, connection, token):
        super().__init__(master)
        self.worker = RequestWorker(connection, token)
        self.exams = {}
        self.exam_id = None
        self.attempt_id = None
        self.manual_selection = False
        self.before_id = None
        self.next_before_id = None
        self.latest_seen = {}
        self.pending = False
        self.generation = 0
        self.next_poll = 0
        self.snapshot_rows = set()
        self.snapshot_pending = False
        self.snapshot_window = None

        ctk.CTkLabel(self, text="Giám sát kỳ thi", font=(FONT, 28, "bold")).pack(
            anchor="w", padx=20, pady=(18, 3),
        )
        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.pack(fill="x", padx=14, pady=12)
        self.exam_menu = ctk.CTkComboBox(toolbar, width=370, values=["Đang tải đề thi…"],
                                        state="readonly", command=self._select_exam)
        self.exam_menu.set("Đang tải đề thi…")
        self.exam_menu.pack(side="left")
        ctk.CTkButton(toolbar, text="Tải lại đề thi", fg_color=BG_ELEVATED, hover_color=BG_HOVER, command=self._load_exams).pack(side="left", padx=10)
        self.notice = ctk.CTkLabel(self, text="", text_color=WARNING_COLOR,
                                   font=(FONT, 15, "bold"), anchor="w")
        self.notice.pack(fill="x", padx=14)
        ctk.CTkLabel(self, text="Lượt thi", font=(FONT, 13, "bold")).pack(anchor="w", padx=20)
        self.status = self._tree(self, ("Sinh viên", "Bắt đầu", "Trạng thái", "Camera", "Heartbeat cuối",
                                  "Số cảnh báo", "Cảnh báo gần nhất", "Thời điểm"))
        self.status.bind("<<TreeviewSelect>>", self._select_attempt)
        self.history_panel = ctk.CTkFrame(self, fg_color="transparent")
        self.history_title = ctk.CTkLabel(self.history_panel, text="", font=(FONT, 13, "bold"))
        self.history_title.pack(anchor="w", padx=20)
        self.history = self._tree(self.history_panel, ("Thời gian", "Sinh viên", "Sự kiện", "Thời lượng", "Trạng thái"))
        self.history.bind("<ButtonRelease-1>", self._open_history_status, add="+")
        self.snapshot_hint = ctk.CTkLabel(self.history_panel, text="", anchor="w", font=(FONT, 12))
        self.snapshot_hint.pack(fill="x", padx=14)

        actions = ctk.CTkFrame(self.history_panel, fg_color="transparent")
        actions.pack(fill="x", padx=14, pady=(4, 12))
        self.review = ctk.CTkButton(actions, text="Đánh dấu đã xem", command=self._acknowledge)
        self.review.pack(side="left")
        ctk.CTkButton(actions, text="Mới nhất", command=lambda: self._show_page(None)).pack(side="right")
        self.older = ctk.CTkButton(actions, text="Cảnh báo cũ hơn", command=self._older_page, state="disabled")
        self.older.pack(side="right", padx=10)

        self.loading_exams = False
        self.reviewing = False
        self._load_exams()
        self.poll_job = self.after(100, self._poll)

    def _tree(self, parent, headings):
        frame = ctk.CTkFrame(parent)
        frame.pack(fill="both", expand=True, padx=14, pady=5)
        style = ttk.Style(self)
        style_treeview(style)
        style.configure("Monitoring.Treeview", font=(FONT, 10),
                        rowheight=round(self._apply_widget_scaling(27)))
        style.configure("Monitoring.Treeview.Heading", font=(FONT, 10, "bold"))
        tree = ttk.Treeview(frame, columns=headings, show="headings", selectmode="browse", height=4,
                            style="Monitoring.Treeview")
        for heading in headings:
            tree.heading(heading, text=heading)
            tree.column(heading, width=215 if heading == "Sự kiện" else 110, minwidth=70, anchor="center")
        frame.grid_rowconfigure(0, weight=1)
        frame.grid_columnconfigure(0, weight=1)
        vertical = ttk.Scrollbar(frame, command=tree.yview)
        horizontal = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        tree.tag_configure("unreviewed", background="#3C2D27", foreground=WARNING_COLOR)
        return tree

    def _load_exams(self):
        if not self.loading_exams:
            self.loading_exams = True
            self.worker.request("GET_EXAMS", {}, self._on_exams)

    def _on_exams(self, response):
        self.loading_exams = False
        if response["status"] != "SUCCESS":
            self.notice.configure(text=response["message"])
            return
        self.exams = {f"{row['id']} · {row['title']}": row["id"] for row in response["data"]}
        self.exam_menu.configure(values=list(self.exams))
        label = next((key for key, value in self.exams.items() if value == self.exam_id),
                     next(iter(self.exams), "Chưa có đề thi"))
        self.exam_menu.set(label)
        self._select_exam(label)

    def _select_exam(self, label):
        self.exam_id = self.exams.get(label)
        self._replace(self.status, [])
        self._set_attempt(None)

    def _select_attempt(self, _event):
        selected = self.status.selection()
        if selected and int(selected[0]) != self.attempt_id:
            self._set_attempt(int(selected[0]), manual=True)

    def _set_attempt(self, attempt_id, *, manual=False):
        self.attempt_id = attempt_id
        self.manual_selection = manual
        self._close_snapshot()
        self._show_page(None)
        self.notice.configure(text="")
        if attempt_id is None:
            self.history_panel.pack_forget()
            selected = self.status.selection()
            if selected:
                self.status.selection_remove(*selected)
            return
        key = str(attempt_id)
        if self.status.selection() != (key,):
            self.status.selection_set(key)
        self.status.focus(key)
        self.status.see(key)
        name = self.status.set(key, "Sinh viên")
        self.history_title.configure(text=f"Lịch sử cảnh báo · {name}")
        self.history_panel.pack(fill="both", expand=True)

    def _show_page(self, before_id):
        self.generation += 1
        self.before_id = before_id
        self.snapshot_rows.clear()
        self.snapshot_hint.configure(text="")
        self.next_before_id = None
        self.older.configure(state="disabled")
        self._replace(self.history, [])
        self.next_poll = 0

    def _older_page(self):
        if self.next_before_id is not None:
            self._show_page(self.next_before_id)

    def _poll(self):
        self.worker.dispatch()
        if self.exam_id is not None and not self.pending and monotonic() >= self.next_poll:
            self.pending = True
            generation = self.generation
            query = {"exam_id": self.exam_id}
            self.worker.request("GET_MONITORING_STATUS", query, lambda r: self._on_status(generation, r))
        self.poll_job = self.after(100, self._poll)

    @staticmethod
    def _attempt_priority(row):
        # Preserve the server's username order within each group.
        if row["status"] == "SUBMITTED" or row["expired"]:
            return 2
        return 1 if row["status"] == "INTERRUPTED" else 0

    def _on_status(self, generation, response):
        self.pending = False
        if generation != self.generation:
            return
        self.next_poll = monotonic() + self.POLL_SECONDS
        if response["status"] != "SUCCESS":
            self.notice.configure(text=response["message"])
            return
        rows = []
        for row in sorted(response["data"], key=self._attempt_priority):
            if row["status"] == "SUBMITTED":
                status = "Đã nộp"
            elif row["expired"]:
                status = "Hết hạn"
            else:
                status = "Mất liên lạc" if row["status"] == "INTERRUPTED" else "Đang thi"
            camera = EVENT_LABELS.get(row.get("camera_status"), "Không yêu cầu camera")
            if row.get("camera_status") and (row["status"] == "SUBMITTED" or row["expired"]):
                camera = "Đã dừng"
            elif row.get("camera_status") and row["status"] == "INTERRUPTED":
                camera = "Chưa xác nhận · mất TCP"
            rows.append((row["id"], (row["username"], self._time(row["started_at"]), status, camera,
                                     self._time(row["last_heartbeat"]), row["event_count"],
                                     EVENT_LABELS.get(row["latest_event"], "—"), self._time(row["latest_at"])), ""))
        self._replace(self.status, rows)

        if not rows:
            if self.attempt_id is not None:
                self._set_attempt(None)
            self.notice.configure(text="Chưa có sinh viên tham gia kỳ thi.")
            self.next_poll = monotonic() + self.POLL_SECONDS
            return

        # Follow the first live attempt until the teacher chooses a student.
        if not self.manual_selection or not self.status.exists(str(self.attempt_id)):
            first_id = rows[0][0]
            if self.attempt_id != first_id:
                self._set_attempt(first_id)

        self.pending = True
        generation = self.generation
        query = {"exam_id": self.exam_id, "attempt_id": self.attempt_id, "before_id": self.before_id}
        self.worker.request("GET_EXAM_EVENTS", query, lambda r: self._on_history(generation, r))

    def _on_history(self, generation, response):
        self.pending = False
        self.next_poll = monotonic() + self.POLL_SECONDS
        if generation != self.generation or self.attempt_id is None:
            self.next_poll = 0
            return
        if response["status"] != "SUCCESS":
            self.notice.configure(text=response["message"])
            return
        data = response["data"]
        # Older servers can return an exam-wide page without attempt IDs.
        name = self.status.set(str(self.attempt_id), "Sinh viên")
        rows = [row for row in data["events"] if row["username"] == name
                and row.get("attempt_id", self.attempt_id) == self.attempt_id]
        self.snapshot_rows = {str(row["id"]) for row in rows if row.get("has_snapshot")}
        if not rows and data["next_before_id"] is None:
            hint = f"{name} chưa có cảnh báo."
        elif data.get("snapshot_access") is False:
            hint = "Xem ảnh bằng chứng cần kết nối TLS và thư mục lưu ảnh được cấu hình trên Server."
        else:
            hint = "Bấm 👁 trên dòng cảnh báo camera để xem ảnh của sự kiện đó."
        self.snapshot_hint.configure(text=hint)
        self.next_before_id = data["next_before_id"]
        self.older.configure(state="normal" if self.next_before_id is not None else "disabled")
        if self.before_id is None:
            key = (self.exam_id, self.attempt_id)
            latest = next((row["id"] for row in rows if row.get("severity") != "INFO"),
                          self.latest_seen.get(key, 0))
            previous = self.latest_seen.get(key, latest)
            if latest > previous:
                self.notice.configure(text=f"{name} có cảnh báo mới.")
            self.latest_seen[key] = latest
        self._replace(self.history, [
            (row["id"], (self._time(row["created_at"]), row["username"], self._event_label(row),
                         "—" if row["duration_seconds"] is None else f"{row['duration_seconds']:.1f} s",
                         self._status_label(row)),
             "" if row["reviewed"] or row.get("severity") == "INFO" else "unreviewed") for row in rows
        ])

    @staticmethod
    def _status_label(row):
        if row.get("severity") == "INFO":
            return "Thông tin"
        if row["event_type"] in CAMERA_EVENTS:
            return "👁" if row.get("has_snapshot") else "Không có ảnh"
        return "Đã xem" if row["reviewed"] else "Chưa xem"

    def _open_history_status(self, event):
        if self.snapshot_pending or self.history.identify_region(event.x, event.y) != "cell":
            return
        column = self.history.identify_column(event.x)
        row = self.history.identify_row(event.y)
        if row in self.snapshot_rows and column and self.history.column(column, "id") == "Trạng thái":
            self.snapshot_pending = True
            generation = self.generation
            self.worker.request("GET_EXAM_SNAPSHOT", {"event_id": int(row)},
                                lambda result: self._show_snapshot(generation, result))

    def _show_snapshot(self, generation, response):
        self.snapshot_pending = False
        if generation != self.generation:
            return
        data = response.get("data") or {}
        encoded = data.get("image_base64", "")
        try:
            if (response["status"] != "SUCCESS" or not isinstance(encoded, str)
                    or not 0 < len(encoded) <= MAX_BASE64_CHARS):
                raise ValueError
            with Image.open(BytesIO(base64.b64decode(encoded, validate=True)), formats=["JPEG"]) as jpeg:
                if not 0 < jpeg.width <= MAX_WIDTH or not 0 < jpeg.height <= MAX_HEIGHT:
                    raise ValueError
                jpeg.thumbnail((580, 370))
                image = jpeg.copy()
        except (OSError, ValueError, Image.DecompressionBombError):
            dialog = self._snapshot_dialog()
            ctk.CTkLabel(dialog, text="Ảnh bằng chứng không còn khả dụng",
                         font=(FONT, 18, "bold"), text_color=WARNING_COLOR).pack(padx=24, pady=20)
            ctk.CTkButton(dialog, text="Đóng", command=self._close_snapshot).pack(pady=(0, 16))
            return

        dialog = self._snapshot_dialog()
        ctk.CTkLabel(dialog, text="Ảnh bằng chứng camera", text_color=ACCENT_TEXT,
                     font=(FONT, 22, "bold")).pack(padx=24, pady=(18, 6))
        ctk.CTkLabel(dialog, text=self._event_label(data), font=(FONT, 17, "bold"),
                     wraplength=580).pack(padx=24)
        text = (f"Sinh viên: {data['username']} · Đề thi: {data['title']}\n"
                f"Thời điểm: {self._time(data['captured_at'])}")
        ctk.CTkLabel(dialog, text=text, font=(FONT, 14), wraplength=580).pack(padx=24, pady=8)
        ctk.CTkLabel(dialog, text="", image=ctk.CTkImage(image, size=image.size)).pack(padx=24, pady=6)
        ctk.CTkButton(dialog, text="Đóng", command=self._close_snapshot).pack(pady=(8, 18))

    def _snapshot_dialog(self):
        self._close_snapshot()
        dialog = ctk.CTkToplevel(self)
        self.snapshot_window = dialog
        dialog.title("Ảnh bằng chứng camera")
        dialog.transient(self.winfo_toplevel())
        dialog.protocol("WM_DELETE_WINDOW", self._close_snapshot)
        return dialog

    def _close_snapshot(self):
        if self.snapshot_window is not None:
            self.snapshot_window.destroy()
            self.snapshot_window = None

    @staticmethod
    def _event_label(row):
        if row.get("face_count"):
            return f"Camera: Phát hiện {row['face_count']} khuôn mặt"
        if row["event_type"] == "CAMERA_DISCONNECTED" and row["duration_seconds"] == 0:
            return "Camera: Đã rút quyền"
        return EVENT_LABELS.get(row["event_type"], row["event_type"])

    @staticmethod
    def _time(value):
        return str(value).split(".")[0] if value else "—"

    @staticmethod
    def _replace(tree, rows):
        # Update in place so polling doesn't reset selection or scroll position.
        stale = set(tree.get_children())
        for index, (key, values, tag) in enumerate(rows):
            key = str(key)
            tags = (tag,) if tag else ()
            if key in stale:
                tree.item(key, values=values, tags=tags)
                tree.move(key, "", index)
                stale.remove(key)
            else:
                tree.insert("", index, iid=key, values=values, tags=tags)
        if stale:
            tree.delete(*stale)

    def _acknowledge(self):
        selected = self.history.selection()
        if selected and not self.reviewing:
            self.reviewing = True
            generation = self.generation
            self.worker.request("ACKNOWLEDGE_EXAM_EVENT",
                                {"exam_id": self.exam_id, "id": int(selected[0])},
                                lambda response: self._on_acknowledged(generation, response))

    def _on_acknowledged(self, generation, response):
        self.reviewing = False
        if generation != self.generation:
            return
        self.notice.configure(text=response["message"])
        self.next_poll = 0

    def destroy(self):
        self._close_snapshot()
        self.after_cancel(self.poll_job)
        self.worker.stop()
        super().destroy()
