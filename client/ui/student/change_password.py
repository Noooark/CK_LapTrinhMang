import threading
from typing import Dict, Any
import customtkinter as ctk

from client.network import ServerConnection
from client.ui.utils import (
    FONT, PRIMARY_COLOR, PRIMARY_HOVER, BG_DARK, BG_BORDER, BG_ELEVATED, BG_HOVER,
    TEXT_PRIMARY, TEXT_MUTED, TEXT_SUBTLE, CARD_LIGHT, show_error, show_info
)


class ChangePasswordPanel(ctk.CTkFrame):
    """
    Panel allowing students to update their account password.
    Modern centered card design with elevated inputs and feedback.
    """

    def __init__(self, master, connection: ServerConnection, token: str, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.connection = connection
        self.token = token

        self._build_ui()

    def _build_ui(self):
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # ── 1. Page Header ─────────────────────────────────────────────
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, padx=24, pady=(20, 10), sticky="ew")

        ctk.CTkLabel(
            header,
            text="Đổi mật khẩu",
            font=(FONT, 28, "bold"),
            text_color=(TEXT_PRIMARY, TEXT_PRIMARY)
        ).pack(anchor="w")

        ctk.CTkLabel(
            header,
            text="Nhập mật khẩu hiện tại để đặt mật khẩu mới.",
            font=(FONT, 12),
            text_color=("gray50", TEXT_MUTED)
        ).pack(anchor="w", pady=(2, 0))

        # ── 2. Centered Form Card ─────────────────────────────────────
        card_outer = ctk.CTkFrame(
            self,
            width=460,
            corner_radius=16,
            fg_color=(CARD_LIGHT, BG_DARK),
            border_width=1,
            border_color=(BG_BORDER, BG_BORDER)
        )
        card_outer.grid(row=1, column=0, padx=24, pady=20)
        card_outer.grid_columnconfigure(0, weight=1)

        card = ctk.CTkFrame(card_outer, fg_color="transparent")
        card.grid(row=0, column=0, padx=32, pady=(24, 28), sticky="nsew")
        card.grid_columnconfigure(0, weight=1)

        # Current password
        ctk.CTkLabel(
            card,
            text="Mật khẩu hiện tại",
            font=(FONT, 12, "bold"),
            text_color=("gray30", TEXT_SUBTLE)
        ).grid(row=1, column=0, sticky="w", pady=(0, 4))

        self.old_pwd_entry = ctk.CTkEntry(
            card,
            placeholder_text="Nhập mật khẩu đang dùng",
            show="*",
            width=360,
            height=44,
            corner_radius=10,
            border_width=1,
            border_color=(BG_BORDER, BG_BORDER),
            fg_color=(CARD_LIGHT, BG_ELEVATED),
            font=(FONT, 13)
        )
        self.old_pwd_entry.grid(row=2, column=0, sticky="ew", pady=(0, 14))

        # New password
        ctk.CTkLabel(
            card,
            text="Mật khẩu mới",
            font=(FONT, 12, "bold"),
            text_color=("gray30", TEXT_SUBTLE)
        ).grid(row=3, column=0, sticky="w", pady=(0, 4))

        self.new_pwd_entry = ctk.CTkEntry(
            card,
            placeholder_text="Tối thiểu 4 ký tự",
            show="*",
            width=360,
            height=44,
            corner_radius=10,
            border_width=1,
            border_color=(BG_BORDER, BG_BORDER),
            fg_color=(CARD_LIGHT, BG_ELEVATED),
            font=(FONT, 13)
        )
        self.new_pwd_entry.grid(row=4, column=0, sticky="ew", pady=(0, 14))

        # Confirm new password
        ctk.CTkLabel(
            card,
            text="Xác nhận mật khẩu mới",
            font=(FONT, 12, "bold"),
            text_color=("gray30", TEXT_SUBTLE)
        ).grid(row=5, column=0, sticky="w", pady=(0, 4))

        self.confirm_pwd_entry = ctk.CTkEntry(
            card,
            placeholder_text="Nhập lại mật khẩu mới",
            show="*",
            width=360,
            height=44,
            corner_radius=10,
            border_width=1,
            border_color=(BG_BORDER, BG_BORDER),
            fg_color=(CARD_LIGHT, BG_ELEVATED),
            font=(FONT, 13)
        )
        self.confirm_pwd_entry.grid(row=6, column=0, sticky="ew", pady=(0, 20))
        self.confirm_pwd_entry.bind("<Return>", lambda _: self._do_change_password())

        # Submit button
        self.submit_btn = ctk.CTkButton(
            card,
            text="Cập nhật mật khẩu",
            height=46,
            corner_radius=10,
            fg_color=PRIMARY_COLOR,
            hover_color=PRIMARY_HOVER,
            font=(FONT, 14, "bold"),
            command=self._do_change_password
        )
        self.submit_btn.grid(row=7, column=0, sticky="ew")

    def _do_change_password(self):
        old_pwd = self.old_pwd_entry.get().strip()
        new_pwd = self.new_pwd_entry.get().strip()
        confirm_pwd = self.confirm_pwd_entry.get().strip()

        if not old_pwd or not new_pwd:
            show_error("Thiếu thông tin", "Vui lòng nhập đầy đủ mật khẩu cũ và mới!", parent=self)
            return

        if new_pwd != confirm_pwd:
            show_error("Không khớp", "Mật khẩu xác nhận không khớp với mật khẩu mới!", parent=self)
            return

        if len(new_pwd) < 4:
            show_error("Mật khẩu yếu", "Mật khẩu mới phải có ít nhất 4 ký tự!", parent=self)
            return

        self.submit_btn.configure(state="disabled", text="⏳  Đang xử lý...")

        def worker():
            try:
                resp = self.connection.send_request(
                    "CHANGE_PASSWORD",
                    data={"old_password": old_pwd, "new_password": new_pwd},
                    token=self.token
                )
                self.after(0, lambda: self._handle_result(resp))
            except Exception as e:
                self.after(0, lambda: show_error("Lỗi", str(e), parent=self))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_result(self, resp):
        self.submit_btn.configure(state="normal", text="Cập nhật mật khẩu")
        if resp and resp.get("status") == "SUCCESS":
            show_info("Thành công", resp.get("message", "Đã đổi mật khẩu thành công!"), parent=self)
            self.old_pwd_entry.delete(0, "end")
            self.new_pwd_entry.delete(0, "end")
            self.confirm_pwd_entry.delete(0, "end")
        else:
            show_error("Thất bại", resp.get("message", "Đổi mật khẩu không thành công!"), parent=self)
