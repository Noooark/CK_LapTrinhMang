from tkinter import TclError, ttk
from uuid import uuid4

import customtkinter as ctk

from client.request_worker import RequestWorker
from client.ui.classroom_widgets import make_table
from client.ui.utils import BG_DARK, BG_ELEVATED, BG_HOVER, DANGER, FONT, SUCCESS, TEXT_MUTED, WARNING, style_treeview


REPORT_LABELS = {"OPEN": "Chờ xử lý", "IN_PROGRESS": "Đang xử lý", "RESOLVED": "Đã xử lý"}


def show_dialog(dialog, parent, title, geometry):
    dialog.title(title)
    dialog.geometry(geometry)
    dialog.transient(parent.winfo_toplevel())
    dialog.update_idletasks()
    try:
        dialog.grab_set()
    except TclError:
        dialog.lift()


class SupportReportsPanel(ctk.CTkFrame):
    def __init__(self, master, connection, token, *, admin=False):
        super().__init__(master, fg_color="transparent")
        self.admin = admin
        self.worker = RequestWorker(connection, token)
        self.before = None
        self.next_before = None
        self.generation = 0
        self.detail_pending = False
        self.filters = {"Tất cả": None, **{value: key for key, value in REPORT_LABELS.items()}}
        self._build_ui()
        self._latest()
        self.poll_job = self.after(75, self._poll)

    def _build_ui(self):
        style_treeview(ttk.Style(self))
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=22, pady=(20, 12))
        title = "Xử lý báo cáo sự cố" if self.admin else "Báo cáo sự cố"
        ctk.CTkLabel(header, text=title, font=(FONT, 28, "bold")).pack(side="left")
        if not self.admin:
            ctk.CTkButton(header, text="+ Gửi báo cáo", width=112, height=36, command=self.open_new).pack(side="right")
        ctk.CTkButton(
            header, text="↻  Làm mới", width=94, height=36, fg_color=BG_ELEVATED,
            hover_color=BG_HOVER, command=self._latest,
        ).pack(side="right", padx=(0, 7))

        controls = ctk.CTkFrame(self, fg_color="transparent")
        controls.pack(fill="x", padx=22, pady=(0, 10))
        ctk.CTkLabel(controls, text="Trạng thái", text_color=TEXT_MUTED).pack(side="left", padx=(0, 8))
        self.status_filter = ctk.CTkOptionMenu(
            controls, width=146, values=list(self.filters), command=lambda _: self._latest(),
        )
        self.status_filter.pack(side="left")
        self.details = ctk.CTkButton(controls, text="Mở báo cáo", width=100, state="disabled", command=self._selected)
        self.details.pack(side="right")

        table = ctk.CTkFrame(self, fg_color=BG_DARK, border_width=1)
        table.pack(fill="both", expand=True, padx=22)
        columns = [("title", "Tiêu đề", 205, "w"), ("state", "Trạng thái", 112, "w")]
        if self.admin:
            columns.append(("reporter", "Tài khoản", 112, "w"))
        columns.extend((("context", "Đề / lớp", 152, "w"), ("created", "Thời gian gửi", 144, "w")))
        self.tree = make_table(table, columns)
        self.tree.bind("<<TreeviewSelect>>", lambda _: self._update_button())
        self.tree.bind("<Double-1>", self._selected)
        self.tree.bind("<Return>", self._selected)
        self.tree.tag_configure("RESOLVED", foreground=SUCCESS)
        self.tree.tag_configure("OPEN", foreground=WARNING)

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=22, pady=(7, 10))
        self.status = ctk.CTkLabel(footer, text="", anchor="w", text_color=TEXT_MUTED, wraplength=500)
        self.status.pack(side="left")
        self.older = ctk.CTkButton(footer, text="Xem cũ hơn", width=103, state="disabled", command=self._older)
        self.older.pack(side="right")

    def _poll(self):
        self.poll_job = self.after(75, self._poll)
        self.worker.dispatch()

    def _latest(self):
        self.before = None
        self._load()

    def _older(self):
        self.before = self.next_before
        self._load()

    def _load(self):
        self.generation += 1
        generation = self.generation
        self.older.configure(state="disabled")
        self.worker.request(
            "GET_SUPPORT_REPORTS", {"before_id": self.before, "status": self.filters[self.status_filter.get()]},
            lambda response: self._show(generation, response),
        )

    def _show(self, generation, response):
        if generation != self.generation:
            return
        if response["status"] != "SUCCESS":
            self.status.configure(text=response["message"], text_color=DANGER)
            return
        rows = response["data"]["rows"]
        self.next_before = response["data"]["next_before"]
        self.older.configure(state="normal" if self.next_before else "disabled")
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            values = [row["title"], REPORT_LABELS[row["status"]]]
            if self.admin:
                values.append(row["reporter"])
            context = " · ".join(filter(None, (row["exam_title"], row["classroom_name"])))
            values.extend((context or "—", row["created_at"]))
            self.tree.insert("", "end", iid=str(row["id"]), values=values, tags=(row["status"],))
        if selected and self.tree.exists(selected[0]):
            self.tree.selection_set(selected[0])
        self._update_button()
        self.status.configure(text=f"{len(rows)} báo cáo · Giờ Việt Nam" if rows else "Chưa có báo cáo phù hợp.",
                              text_color=TEXT_MUTED)

    def _update_button(self):
        self.details.configure(state="normal" if self.tree.selection() and not self.detail_pending else "disabled")

    def _selected(self, _event=None):
        if self.tree.selection():
            self.open_report(int(self.tree.selection()[0]))

    def open_report(self, report_id):
        if self.detail_pending:
            return
        self.detail_pending = True
        self._update_button()
        self.worker.request("GET_SUPPORT_REPORT_DETAIL", {"report_id": report_id}, self._show_detail)

    def _show_detail(self, response):
        self.detail_pending = False
        self._update_button()
        if response["status"] == "SUCCESS":
            ReportDetailDialog(self, response["data"])
        else:
            self.status.configure(text=response["message"], text_color=DANGER)

    def open_new(self, exam_id=None):
        if not self.admin:
            CreateReportDialog(self, exam_id)

    def destroy(self):
        self.after_cancel(self.poll_job)
        self.worker.stop()
        super().destroy()


class CreateReportDialog(ctk.CTkToplevel):
    def __init__(self, parent, exam_id):
        super().__init__(parent)
        self.parent_panel = parent
        self.request_key = str(uuid4())
        self.contexts = {"Sự cố chung": {}}
        self.title_entry = ctk.CTkEntry(self, placeholder_text="Tiêu đề sự cố", height=37)
        self.title_entry.pack(fill="x", padx=16, pady=(15, 8))
        self.context = ctk.CTkOptionMenu(self, values=list(self.contexts))
        self.context.pack(fill="x", padx=16, pady=(0, 9))
        ctk.CTkLabel(self, text="Mô tả sự cố", font=(FONT, 13, "bold")).pack(anchor="w", padx=16)
        self.description = ctk.CTkTextbox(self, wrap="word")
        self.description.pack(fill="both", expand=True, padx=16, pady=(2, 8))
        self.notice = ctk.CTkLabel(self, text="", text_color=DANGER, wraplength=515, anchor="w")
        self.notice.pack(fill="x", padx=16)
        self.send = ctk.CTkButton(self, text="Gửi báo cáo", state="disabled", command=self._send)
        self.send.pack(anchor="e", padx=16, pady=(4, 12))
        show_dialog(self, parent, "Gửi báo cáo sự cố", "560x425")
        parent.worker.request("GET_SUPPORT_CONTEXTS", {}, lambda response: self._contexts_loaded(exam_id, response))

    def _contexts_loaded(self, exam_id, response):
        if not self.winfo_exists():
            return
        self.send.configure(state="normal")
        if response["status"] != "SUCCESS":
            self.notice.configure(text=response["message"])
            return
        selected = None
        for row in response["data"]:
            context = {}
            labels = []
            for key, label_key, prefix in (("exam_id", "exam_title", "Đề"), ("classroom_id", "classroom_name", "Lớp")):
                if row[key]:
                    context[key] = row[key]
                    labels.append(f"{prefix} {row[label_key]} (#{row[key]})")
            label = " · ".join(labels)
            self.contexts[label] = context
            if exam_id and row["exam_id"] == exam_id and (selected is None or not row["classroom_id"]):
                selected = label
        self.context.configure(values=list(self.contexts))
        if selected:
            self.context.set(selected)

    def _send(self):
        title = self.title_entry.get().strip()
        description = self.description.get("1.0", "end-1c").strip()
        if not 1 <= len(title) <= 120 or not 1 <= len(description) <= 3000:
            self.notice.configure(text="Tiêu đề tối đa 120 ký tự, mô tả tối đa 3.000 ký tự.")
            return
        self.send.configure(state="disabled")
        self.parent_panel.worker.request("CREATE_SUPPORT_REPORT", {
            "title": title, "description": description, "request_key": self.request_key,
            **self.contexts[self.context.get()],
        }, self._finished)

    def _finished(self, response):
        if response["status"] == "SUCCESS":
            if self.winfo_exists():
                self.destroy()
            self.parent_panel._latest()
        elif self.winfo_exists():
            self.notice.configure(text=response["message"])
            self.send.configure(state="normal")


class ReportDetailDialog(ctk.CTkToplevel):
    def __init__(self, parent, report):
        super().__init__(parent)
        self.parent_panel = parent
        self.report = report
        self.status_values = {label: state for state, label in REPORT_LABELS.items()}
        heading = f"#{report['id']} · {report['title']}"
        ctk.CTkLabel(self, text=heading, font=(FONT, 19, "bold"), wraplength=565, justify="left").pack(
            anchor="w", padx=16, pady=(12, 4),
        )
        context = " · ".join(f for f in (report["exam_title"], report["classroom_name"]) if f)
        who = f" · {report['reporter']}" if parent.admin else ""
        ctk.CTkLabel(self, text=f"{REPORT_LABELS[report['status']]} · {report['created_at']}{who}",
                     text_color=TEXT_MUTED, anchor="w").pack(fill="x", padx=16)
        if context:
            ctk.CTkLabel(self, text=context, text_color=TEXT_MUTED, justify="left", wraplength=565).pack(
                anchor="w", padx=16,
            )
        if report.get("attempt"):
            attempt = report["attempt"]
            if attempt["submitted_at"]:
                state = f"Server đã nhận bài · {attempt['submitted_at']}"
            elif attempt["attempt_id"]:
                state = f"Chưa nhận bài · Tín hiệu cuối {attempt['last_heartbeat'] or '—'}"
            else:
                state = "Chưa có lượt thi hoặc bài nộp."
            if attempt["attempt_id"]:
                state = f"Lượt #{attempt['attempt_id']} · {state}"
            ctk.CTkLabel(self, text=state, wraplength=565, justify="left").pack(anchor="w", padx=16)
        description = ctk.CTkTextbox(self, height=125, wrap="word")
        description.pack(fill="both", expand=True, padx=16, pady=(8, 6))
        description.insert("1.0", report["description"])
        description.configure(state="disabled")
        label = "Phản hồi của Admin"
        if report["responder"]:
            label += f" · {report['responder']}"
        ctk.CTkLabel(self, text=label, font=(FONT, 13, "bold")).pack(anchor="w", padx=16)
        self.response = ctk.CTkTextbox(self, height=107, wrap="word")
        self.response.pack(fill="both", expand=True, padx=16, pady=(2, 8))
        self.response.insert("1.0", report["response"] or ("" if parent.admin else "Chưa có phản hồi."))
        if parent.admin:
            actions = ctk.CTkFrame(self, fg_color="transparent")
            actions.pack(fill="x", padx=16, pady=(0, 8))
            self.state_menu = ctk.CTkOptionMenu(actions, width=140, values=list(self.status_values))
            self.state_menu.set(REPORT_LABELS[report["status"]])
            self.state_menu.pack(side="left")
            self.save = ctk.CTkButton(actions, text="Lưu phản hồi", command=self._save)
            self.save.pack(side="right")
            self.notice = ctk.CTkLabel(self, text="", wraplength=550, text_color=DANGER)
            self.notice.pack(anchor="w", padx=16, pady=(0, 6))
        else:
            self.response.configure(state="disabled")
            ctk.CTkButton(self, text="Đóng", command=self.destroy).pack(anchor="e", padx=16, pady=(0, 10))
        show_dialog(self, parent, "Chi tiết báo cáo", "610x565")

    def _save(self):
        response = self.response.get("1.0", "end-1c").strip()
        if len(response) > 3000:
            self.notice.configure(text="Phản hồi tối đa 3.000 ký tự.")
            return
        self.save.configure(state="disabled")
        self.parent_panel.worker.request("UPDATE_SUPPORT_REPORT", {
            "report_id": self.report["id"], "revision": self.report["revision"],
            "status": self.status_values[self.state_menu.get()], "response": response,
        }, self._finished)

    def _finished(self, response):
        if response["status"] == "SUCCESS":
            if self.winfo_exists():
                self.destroy()
            self.parent_panel._latest()
        elif self.winfo_exists():
            self.notice.configure(text=response["message"])
            self.save.configure(state="normal")
