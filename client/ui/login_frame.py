import threading
import tkinter as tk
from queue import Empty, SimpleQueue
from typing import Any, Callable, Dict

import customtkinter as ctk

from client.network import ServerConnection
from client.ui.utils import (
    ACCENT, ACCENT_GLOW, ACCENT_TEXT, BG_BORDER, BG_DARK, BG_DARKEST,
    BG_HOVER, DANGER, FONT, SUCCESS, TEXT_MUTED, TEXT_PRIMARY,
)


class LoginFrame(ctk.CTkFrame):
    """QuizApp sign-in screen."""

    def __init__(
        self,
        master: Any,
        connection: ServerConnection,
        on_login_success: Callable[[Dict[str, Any], str], None],
        **kwargs,
    ):
        super().__init__(master, fg_color=BG_DARKEST, **kwargs)
        self.connection = connection
        self.on_login_success = on_login_success
        self.show_pass_var = ctk.BooleanVar(value=False)
        self.login_responses = SimpleQueue()
        self.login_poll_job = None
        self._build_ui()

    def _build_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=5, minsize=360)
        self.grid_columnconfigure(1, weight=6, minsize=480)
        self._build_brand_panel()
        self._build_form()

    def _build_brand_panel(self):
        brand_color = "#221641"
        brand = ctk.CTkFrame(self, fg_color=brand_color, corner_radius=22)
        brand.grid(row=0, column=0, padx=(20, 0), pady=20, sticky="nsew")
        brand.grid_columnconfigure(0, weight=1)
        brand.grid_rowconfigure(2, weight=1)

        wordmark = ctk.CTkFrame(brand, fg_color="transparent")
        wordmark.grid(row=0, column=0, padx=34, pady=(30, 0), sticky="w")
        ctk.CTkLabel(
            wordmark, text="Q", width=39, height=39, corner_radius=11,
            fg_color=ACCENT, font=(FONT, 21, "bold"),
        ).pack(side="left", padx=(0, 11))
        ctk.CTkLabel(wordmark, text="QuizApp", font=(FONT, 21, "bold")).pack(side="left")

        ctk.CTkLabel(
            brand, text="Thi trắc nghiệm\ntrực tuyến", font=(FONT, 37, "bold"),
            text_color=TEXT_PRIMARY, anchor="w", justify="left",
        ).grid(row=1, column=0, padx=34, pady=(38, 0), sticky="w")

        artwork = tk.Canvas(brand, bg=brand_color, highlightthickness=0, width=1, height=1)
        artwork.grid(row=2, column=0, padx=24, pady=(6, 23), sticky="nsew")
        artwork.bind("<Configure>", self._draw_quiz_artwork)

    @staticmethod
    def _draw_quiz_artwork(event):
        canvas = event.widget
        canvas.delete("all")

        # Draw a stylized answer sheet at the scale of the available panel.
        for x in range(14, event.width, 24):
            for y in range(14, event.height, 24):
                canvas.create_oval(x, y, x + 2, y + 2, fill="#463167", outline="")

        scale = min(event.width / 410, event.height / 310, 1.6)
        canvas.create_oval(48, 22, 358, 288, outline="#624398", width=2)
        canvas.create_oval(66, 40, 340, 270, outline="#463167")
        canvas.create_polygon(69, 113, 238, 65, 294, 235, 122, 283,
                              fill="#513289", outline="#7654B6", width=2)
        canvas.create_rectangle(110, 55, 323, 254, fill="#31214F", outline="#8666CA", width=2)
        canvas.create_rectangle(111, 55, 322, 98, fill="#513289", outline="")
        for x, color in [(130, "#DECFFF"), (143, "#B293E8"), (156, "#8869C6")]:
            canvas.create_oval(x, 74, x + 6, 80, fill=color, outline="")
        canvas.create_line(130, 119, 279, 119, fill="#D4BFFF", width=4, capstyle="round")
        for y in (139, 174, 209):
            selected = y == 174
            canvas.create_rectangle(
                130, y, 302, y + 26, fill="#52338D" if selected else "#392758",
                outline="#A884FE" if selected else "#493369",
            )
            canvas.create_oval(141, y + 8, 151, y + 18, outline="#B994FC",
                               fill="#B994FC" if selected else "")
            canvas.create_line(164, y + 13, 232, y + 13, fill="#BB9EF3", width=3, capstyle="round")
        canvas.create_oval(282, 204, 352, 274, fill=SUCCESS, outline="#B5FFE8", width=2)
        canvas.create_line(303, 239, 313, 248, 331, 229, fill="#15392E", width=5,
                           joinstyle="round", capstyle="round")
        canvas.create_polygon(363, 104, 370, 120, 386, 127, 370, 134, 363, 150,
                              357, 134, 340, 127, 357, 120, fill="#C7A6FF", outline="")
        # The background pattern fills the canvas, so only scale the artwork.
        ids = canvas.find_all()
        dot_count = len(range(14, event.width, 24)) * len(range(14, event.height, 24))
        for item in ids[dot_count:]:
            canvas.scale(item, 0, 0, scale, scale)
            canvas.move(item, (event.width - 410 * scale) / 2, (event.height - 310 * scale) / 2)

    def _build_form(self):
        form_area = ctk.CTkFrame(self, fg_color="transparent")
        form_area.grid(row=0, column=1, sticky="nsew")
        form_area.grid_columnconfigure(0, weight=1)
        form_area.grid_rowconfigure(0, weight=1)

        self.card = ctk.CTkFrame(form_area, fg_color=BG_DARK, corner_radius=20,
                                 border_width=1, border_color=BG_BORDER)
        self.card.grid(row=0, column=0, padx=30, pady=20)
        self.card.grid_columnconfigure(0, weight=1, minsize=420)

        ctk.CTkLabel(
            self.card, text="Đăng nhập", font=(FONT, 32, "bold"),
        ).grid(row=0, column=0, padx=28, pady=(28, 3), sticky="w")
        ctk.CTkLabel(
            self.card, text="Sử dụng tài khoản do nhà trường cấp.", font=(FONT, 13),
            text_color=TEXT_MUTED,
        ).grid(row=1, column=0, padx=28, pady=(0, 24), sticky="w")

        for row, label in [(2, "Tên đăng nhập"), (4, "Mật khẩu")]:
            ctk.CTkLabel(self.card, text=label, font=(FONT, 13, "bold")).grid(
                row=row, column=0, padx=28, pady=(0, 5), sticky="w",
            )

        self.username_entry = ctk.CTkEntry(
            self.card, font=(FONT, 14), height=44, placeholder_text="Nhập tên đăng nhập",
        )
        self.username_entry.grid(row=3, column=0, padx=28, pady=(0, 14), sticky="ew")
        self.username_entry.bind("<Return>", lambda _: self.password_entry.focus())
        self.password_entry = ctk.CTkEntry(self.card, font=(FONT, 14), height=44, show="*")
        self.password_entry.grid(row=5, column=0, padx=28, sticky="ew")
        self.password_entry.bind("<Return>", lambda _: self._start_login())

        self._eye_btn = ctk.CTkButton(
            self.card, text="Hiển thị mật khẩu", font=(FONT, 12), width=1, height=28,
            fg_color="transparent", text_color=ACCENT_TEXT, hover_color=BG_HOVER,
            command=self._toggle_password_visibility,
        )
        self._eye_btn.grid(row=6, column=0, padx=28, pady=(5, 2), sticky="e")

        self.error_label = ctk.CTkLabel(
            self.card, text="", text_color=DANGER, font=(FONT, 12),
            wraplength=350, anchor="w", justify="left",
        )
        self.error_label.grid(row=7, column=0, padx=28, pady=(0, 6), sticky="ew")
        self.login_btn = ctk.CTkButton(
            self.card, text="Đăng nhập", font=(FONT, 14, "bold"), height=46,
            command=self._start_login,
        )
        self.login_btn.grid(row=8, column=0, padx=28, sticky="ew")

        self.status_label = ctk.CTkLabel(
            self.card, text=f"Máy chủ  ·  {self.connection.host}:{self.connection.port}",
            font=(FONT, 11), text_color=TEXT_MUTED, fg_color=ACCENT_GLOW,
            corner_radius=7, padx=10, pady=2,
        )
        self.status_label.grid(row=9, column=0, padx=28, pady=(19, 24), sticky="w")
        self.username_entry.focus()

    def _toggle_password_visibility(self):
        """Toggles password field between plaintext and masked."""
        self.show_pass_var.set(not self.show_pass_var.get())
        if self.show_pass_var.get():
            self.password_entry.configure(show="")
            self._eye_btn.configure(text="Ẩn mật khẩu")
        else:
            self.password_entry.configure(show="*")
            self._eye_btn.configure(text="Hiển thị mật khẩu")

    def _start_login(self):
        if self.login_btn.cget("state") == "disabled":
            return
        username = self.username_entry.get().strip()
        password = self.password_entry.get()

        if not username:
            self._show_error("Vui lòng nhập tên đăng nhập!")
            self.username_entry.focus()
            return

        if not password:
            self._show_error("Vui lòng nhập mật khẩu!")
            self.password_entry.focus()
            return

        self.error_label.configure(text="")
        self.login_btn.configure(state="disabled", text="Đang đăng nhập…")
        self.login_poll_job = self.after(50, self._poll_login)

        threading.Thread(
            target=self._login_worker,
            args=(self.connection, self.login_responses, username, password),
            daemon=True,
        ).start()

    @staticmethod
    def _login_worker(connection, responses, username: str, password: str):
        try:
            response = connection.send_request(
                command="LOGIN", data={"username": username, "password": password},
            )
        except Exception as exc:
            response = {"status": "ERROR", "message": f"Lỗi kết nối: {exc}"}
        responses.put(response)

    def _poll_login(self):
        self.login_poll_job = None
        try:
            response = self.login_responses.get_nowait()
        except Empty:
            self.login_poll_job = self.after(50, self._poll_login)
            return

        if response and response.get("status") == "SUCCESS":
            data = response.get("data") or {}
            self.on_login_success(data.get("user", {}), data.get("token", ""))
        else:
            message = response.get("message") if response else "Không nhận được phản hồi từ máy chủ."
            self._show_error(message or "Đăng nhập thất bại!")

    def _show_error(self, message: str):
        self.login_btn.configure(state="normal", text="Đăng nhập")
        self.error_label.configure(text=f"⚠  {message}")

    def reset_fields(self):
        """Clear the form when no login request is pending."""
        if self.login_poll_job is not None:
            return
        self.username_entry.delete(0, "end")
        self.password_entry.delete(0, "end")
        self.error_label.configure(text="")
        self.login_btn.configure(state="normal", text="Đăng nhập")
        # Reset password visibility
        self.show_pass_var.set(False)
        self.password_entry.configure(show="*")
        self._eye_btn.configure(text="Hiển thị mật khẩu")
        self.username_entry.focus()

    def destroy(self):
        if self.login_poll_job is not None:
            self.after_cancel(self.login_poll_job)
            self.login_poll_job = None
        super().destroy()
