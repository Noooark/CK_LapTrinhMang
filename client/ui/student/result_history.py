import threading
import tkinter as tk
from tkinter import ttk
from typing import Dict, Any, Optional, List
import customtkinter as ctk

from client.network import ServerConnection
from client.ui.utils import (
    FONT, PRIMARY_COLOR, PRIMARY_HOVER, SUCCESS_COLOR, WARNING_COLOR, DANGER_COLOR,
    BG_DARKEST, BG_DARK, BG_ELEVATED, BG_BORDER, BG_HOVER,
    TEXT_PRIMARY, TEXT_MUTED, TEXT_SUBTLE, CARD_LIGHT,
    style_treeview, show_error, show_info
)


class ResultHistoryPanel(ctk.CTkFrame):
    """
    Student panel displaying historical exam results, scores, and completion timestamps.
    Modern dashboard with prominent KPI metrics and color-coded results.
    """

    def __init__(self, master, connection: ServerConnection, token: str, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.connection = connection
        self.token = token
        self.results_cache: List[Dict[str, Any]] = []

        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # ── 1. Page Header ─────────────────────────────────────────────
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, padx=24, pady=(20, 10), sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text="Lịch sử bài thi",
            font=(FONT, 28, "bold"),
            text_color=(TEXT_PRIMARY, TEXT_PRIMARY)
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            header,
            text="Bấm đúp vào một bài thi để xem kết quả chi tiết.",
            font=(FONT, 12),
            text_color=("gray50", TEXT_MUTED)
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        self.refresh_btn = ctk.CTkButton(
            header,
            text="🔄  Làm mới",
            width=100,
            height=38,
            corner_radius=10,
            fg_color=(CARD_LIGHT, BG_ELEVATED),
            hover_color=("gray75", BG_HOVER),
            text_color=("gray10", TEXT_PRIMARY),
            font=(FONT, 12),
            command=self.refresh_data
        )
        self.refresh_btn.grid(row=0, column=1, rowspan=2, sticky="e")

        # ── 2. Summary KPI Metric Cards ───────────────────────────────
        stats_frame = ctk.CTkFrame(self, fg_color="transparent")
        stats_frame.grid(row=1, column=0, padx=24, pady=(0, 14), sticky="ew")
        stats_frame.grid_columnconfigure((0, 1, 2), weight=1)

        def make_stat_card(parent, col, icon, label_text, color):
            card = ctk.CTkFrame(
                parent,
                corner_radius=12,
                fg_color=(CARD_LIGHT, BG_DARK),
                border_width=1,
                border_color=(BG_BORDER, BG_BORDER)
            )
            card.grid(row=0, column=col, padx=(0 if col == 0 else 12, 0), sticky="ew")

            # Colored accent top strip
            ctk.CTkFrame(card, fg_color=color, height=4, corner_radius=0).pack(fill="x")

            content = ctk.CTkFrame(card, fg_color="transparent")
            content.pack(padx=16, pady=(12, 14), fill="both", expand=True)

            row_top = ctk.CTkFrame(content, fg_color="transparent")
            row_top.pack(fill="x", pady=(0, 4))

            ctk.CTkLabel(
                row_top,
                text=label_text,
                font=(FONT, 11),
                text_color=("gray50", TEXT_MUTED),
                anchor="w"
            ).pack(side="left")

            ctk.CTkLabel(
                row_top,
                text=icon,
                font=("Segoe UI Emoji", 16)
            ).pack(side="right")

            lbl = ctk.CTkLabel(
                content,
                text="—",
                font=(FONT, 24, "bold"),
                text_color=color,
                anchor="w"
            )
            lbl.pack(anchor="w")
            return lbl

        self.lbl_total = make_stat_card(stats_frame, 0, "🎯", "Đã hoàn thành", PRIMARY_COLOR)
        self.lbl_avg   = make_stat_card(stats_frame, 1, "⭐", "Điểm trung bình", SUCCESS_COLOR)
        self.lbl_pass  = make_stat_card(stats_frame, 2, "✅", "Tỉ lệ đạt (≥ 5.0)", WARNING_COLOR)

        # ── 3. Treeview Table ─────────────────────────────────────────
        table_frame = ctk.CTkFrame(
            self,
            corner_radius=12,
            fg_color=(CARD_LIGHT, BG_DARK),
            border_width=1,
            border_color=(BG_BORDER, BG_BORDER)
        )
        table_frame.grid(row=2, column=0, padx=24, pady=(0, 10), sticky="nsew")
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)

        cols = ("id", "title", "score", "correct", "total", "date", "status")
        self.tree = ttk.Treeview(
            table_frame,
            columns=cols,
            displaycolumns=cols[1:],
            show="headings",
            selectmode="browse"
        )
        style = ttk.Style()
        style_treeview(style)

        self.tree.heading("title", text="Tên bài thi")
        self.tree.heading("score", text="Điểm số")
        self.tree.heading("correct", text="Số câu đúng")
        self.tree.heading("total", text="Tổng câu hỏi")
        self.tree.heading("date", text="Ngày nộp bài")
        self.tree.heading("status", text="Đánh giá")

        self.tree.column("title", width=220, minwidth=130, anchor="w")
        self.tree.column("score", width=75, minwidth=65, anchor="center")
        self.tree.column("correct", width=104, minwidth=97, anchor="center")
        self.tree.column("total", width=100, minwidth=96, anchor="center")
        self.tree.column("date", width=155, minwidth=144, anchor="center")
        self.tree.column("status", width=96, minwidth=84, anchor="center")

        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=scrollbar.set, xscrollcommand=horizontal.set)

        self.tree.grid(row=0, column=0, sticky="nsew", padx=1, pady=1)
        scrollbar.grid(row=0, column=1, sticky="ns", pady=1)
        horizontal.grid(row=1, column=0, sticky="ew")

        self.tree.bind("<Double-1>", lambda e: self._view_details())
        self.tree.tag_configure("pass", foreground=SUCCESS_COLOR)
        self.tree.tag_configure("fail", foreground=DANGER_COLOR)

        # ── 4. Status Bar ─────────────────────────────────────────────
        self.status_label = ctk.CTkLabel(
            self,
            text="",
            font=(FONT, 11),
            text_color=("gray50", TEXT_MUTED)
        )
        self.status_label.grid(row=3, column=0, padx=26, pady=(0, 14), sticky="w")

    def refresh_data(self):
        self.status_label.configure(text="Đang tải lịch sử thi...")

        def worker():
            try:
                resp = self.connection.send_request("GET_MY_RESULTS", token=self.token)
                self.after(0, lambda: self._on_data_loaded(resp))
            except Exception as e:
                self.after(0, self._on_error, str(e))

        threading.Thread(target=worker, daemon=True).start()

    def _on_data_loaded(self, resp):
        for item in self.tree.get_children():
            self.tree.delete(item)

        if resp and resp.get("status") == "SUCCESS":
            self.results_cache = resp.get("data") or []
        else:
            self.results_cache = []

        scores = []
        pass_count = 0

        for r in self.results_cache:
            score = float(r.get("score", 0.0))
            scores.append(score)
            is_pass = (score >= 5.0)
            if is_pass:
                pass_count += 1

            status_str = "Đạt ✓" if is_pass else "Chưa đạt ✕"
            title = r.get("exam_title") or f"Bài thi #{r.get('exam_id')}"
            submitted_at = str(r.get("submitted_at", "") or "")[:19]

            self.tree.insert(
                "",
                "end",
                iid=str(r.get("id")),
                values=(
                    r.get("id"),
                    title,
                    f"{score:.1f}",
                    r.get("correct_count", 0),
                    r.get("total_questions", 0),
                    submitted_at or "-",
                    status_str
                ),
                tags=("pass" if is_pass else "fail",)
            )

        total = len(scores)
        self.lbl_total.configure(text=f"{total} bài")

        if total > 0:
            avg_score = sum(scores) / total
            pass_rate = (pass_count / total) * 100
            self.lbl_avg.configure(text=f"{avg_score:.1f}")
            self.lbl_pass.configure(text=f"{pass_rate:.0f}%")
        else:
            self.lbl_avg.configure(text="—")
            self.lbl_pass.configure(text="—")

        self.status_label.configure(text=f"Hiển thị {total} bài thi đã làm")

    def _view_details(self):
        selected = self.tree.selection()
        if not selected:
            return
        rid = int(selected[0])
        res = next((r for r in self.results_cache if r.get("id") == rid), None)
        if not res:
            return

        title = res.get("exam_title") or f"Bài thi #{res.get('exam_id')}"
        score = float(res.get("score", 0.0))
        correct = res.get("correct_count", 0)
        total = res.get("total_questions", 0)
        date = str(res.get("submitted_at", "") or "")[:19]

        msg = (
            f"Tên bài thi: {title}\n"
            f"Điểm số: {score:.1f} / 10\n"
            f"Số câu đúng: {correct} / {total}\n"
            f"Đánh giá: {'ĐẠT ✅' if score >= 5.0 else 'CHƯA ĐẠT ❌'}\n"
            f"Thời gian nộp: {date}"
        )
        show_info("Chi tiết kết quả thi", msg, parent=self)

    def _on_error(self, err):
        self.status_label.configure(text=f"Lỗi: {err}")
        show_error("Lỗi kết nối", err, parent=self)
