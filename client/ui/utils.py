import sys
import tkinter as tk
from tkinter import ttk, messagebox
import customtkinter as ctk

# Shared palette for the dark desktop theme.
BG_DARKEST = "#11101B"
BG_DARK = "#191827"
BG_ELEVATED = "#242238"
BG_BORDER = "#343149"
BG_HOVER = "#2D2A43"

ACCENT = "#744FE3"
ACCENT_HOVER = "#6540D0"
ACCENT_GLOW = "#33275C"
ACCENT_TEXT = "#C6B7FF"

SUCCESS = "#5DE2BC"
DANGER = "#FF8D9F"
WARNING = "#F4C578"
INFO = "#7BCDEB"

TEXT_PRIMARY = "#F5F2FF"
TEXT_MUTED = "#A6A0BA"
TEXT_SUBTLE = "#C3BED5"

PRIMARY_COLOR = ACCENT
PRIMARY_HOVER = ACCENT_HOVER
SUCCESS_COLOR = SUCCESS
DANGER_COLOR = DANGER
WARNING_COLOR = WARNING
CARD_DARK = BG_DARK
BORDER_DARK = BG_BORDER
HOVER_DARK = BG_HOVER
CARD_LIGHT = "#F4F2FA"

FONT = (
    "Segoe UI" if sys.platform == "win32"
    else "Helvetica Neue" if sys.platform == "darwin"
    else "DejaVu Sans"
)


class ScrollableFrame(ctk.CTkScrollableFrame):
    def _check_if_valid_scroll(self, widget):
        # Tk uses a path string for widgets that have no Python wrapper.
        return isinstance(widget, tk.Misc) and super()._check_if_valid_scroll(widget)


def style_treeview(style: ttk.Style):
    """Apply the workspace palette to shared tables and scrollbars."""
    style.theme_use("clam")
    style.configure(
        "Treeview",
        background=BG_DARK,
        foreground=TEXT_PRIMARY,
        fieldbackground=BG_DARK,
        rowheight=40,
        font=(FONT, 10),
        borderwidth=0,
        bordercolor=BG_BORDER,
        lightcolor=BG_DARK,
        darkcolor=BG_DARK,
        relief="flat",
    )
    style.map(
        "Treeview",
        background=[("selected", ACCENT_GLOW)],
        foreground=[("selected", TEXT_PRIMARY)],
    )
    style.configure(
        "Treeview.Heading",
        background=BG_ELEVATED,
        foreground=TEXT_SUBTLE,
        font=(FONT, 10, "bold"),
        borderwidth=0,
        bordercolor=BG_BORDER,
        lightcolor=BG_DARK,
        darkcolor=BG_DARK,
        relief="flat",
        padding=(10, 9),
    )
    style.map("Treeview.Heading", background=[("active", BG_HOVER)])
    for orientation in ("Vertical", "Horizontal"):
        scrollbar = f"{orientation}.TScrollbar"
        style.configure(
            scrollbar, background=BG_BORDER, troughcolor=BG_DARK, borderwidth=0,
            bordercolor=BG_DARK, lightcolor=BG_BORDER, darkcolor=BG_BORDER,
            arrowcolor=TEXT_MUTED, arrowsize=12,
        )
        style.map(scrollbar, background=[("active", BG_HOVER), ("pressed", ACCENT_GLOW)])


# ─── Notice Dialog Helpers ────────────────────────────────────────────────────

def show_info(title: str, message: str, parent=None):
    """Show a modern informational dialog."""
    _notice(title, message, parent, ACCENT)


def show_error(title: str, message: str, parent=None):
    """Show a modern error dialog."""
    _notice(title, message, parent, DANGER, native=messagebox.showerror)


def show_warning(title: str, message: str, parent=None):
    """Show a modern warning dialog."""
    _notice(title, message, parent, WARNING, native=messagebox.showwarning)


def ask_yes_no(title: str, message: str, parent=None) -> bool:
    """Show a modern confirmation dialog; returns True if the user confirmed."""
    return _notice(title, message, parent, ACCENT, confirm=True)


# ── Icon map ──────────────────────────────────────────────────────────────────
_ICON_MAP = {
    ACCENT:   ("ℹ️",  "Info"),
    DANGER:   ("⛔",  "Error"),
    WARNING:  ("⚠️", "Warning"),
    SUCCESS:  ("✅",  "Success"),
    INFO:     ("💡",  "Info"),
}


def _notice(title, message, parent, color, confirm=False, native=messagebox.showinfo):
    """
    Beautiful centered modal dialog with:
    - 5 px colored accent bar on top
    - Large emoji icon (36 pt)
    - Bold 18 pt title in accent color
    - 13 pt muted body text
    - Horizontal divider
    - Rounded action buttons (corner_radius=10)
    - Minimum width 440 px
    """
    parent = parent if parent is not None else tk._default_root
    if parent is None:
        fallback = messagebox.askyesno if confirm else native
        return fallback(title, message)

    owner = parent.winfo_toplevel()
    previous_grab = owner.grab_current()
    accepted = False

    # ── Build Toplevel ────────────────────────────────────────────────────────
    dialog = ctk.CTkToplevel(owner)
    dialog.withdraw()
    dialog.title(title)
    dialog.transient(owner)
    dialog.resizable(False, False)
    dialog.minsize(440, 1)

    def close(result=False):
        nonlocal accepted
        accepted = result
        dialog.destroy()

    dialog.protocol("WM_DELETE_WINDOW", close)
    dialog.bind("<Escape>", lambda _: close())

    # ── Outer shell ───────────────────────────────────────────────────────────
    outer = ctk.CTkFrame(
        dialog,
        fg_color=(CARD_LIGHT, BG_DARK),
        corner_radius=16,
    )
    outer.pack(padx=2, pady=2, fill="both", expand=True)

    # ── 5 px accent bar across the very top ───────────────────────────────────
    accent_bar = ctk.CTkFrame(outer, fg_color=color, height=5, corner_radius=0)
    accent_bar.pack(fill="x")

    # ── Content area ─────────────────────────────────────────────────────────
    card = ctk.CTkFrame(outer, fg_color="transparent")
    card.pack(padx=28, pady=(20, 20), fill="both", expand=True)

    # Icon (36 pt emoji)
    icon_text, _ = _ICON_MAP.get(color, ("📋", "Notice"))
    ctk.CTkLabel(
        card,
        text=icon_text,
        font=("Segoe UI Emoji", 36),
    ).pack(pady=(0, 10))

    # Bold title in accent color
    ctk.CTkLabel(
        card,
        text=title,
        font=(FONT, 18, "bold"),
        text_color=color,
        wraplength=380,
        justify="center",
    ).pack(padx=10, pady=(0, 10))

    # Muted body text
    ctk.CTkLabel(
        card,
        text=message,
        font=(FONT, 13),
        wraplength=380,
        justify="center",
        text_color=("gray30", TEXT_SUBTLE),
    ).pack(padx=10, pady=(0, 18))

    # Horizontal divider
    ctk.CTkFrame(
        card,
        fg_color=(BG_BORDER, BG_BORDER),
        height=1,
    ).pack(fill="x", padx=0, pady=(0, 16))

    # ── Action buttons ────────────────────────────────────────────────────────
    actions = ctk.CTkFrame(card, fg_color="transparent")
    actions.pack(pady=(0, 4))

    if confirm:
        ctk.CTkButton(
            actions,
            text="Quay lại",
            height=40,
            width=120,
            font=(FONT, 13),
            fg_color=("gray80", BG_ELEVATED),
            hover_color=("gray70", BG_HOVER),
            text_color=("gray10", TEXT_PRIMARY),
            corner_radius=10,
            command=close,
        ).pack(side="left", padx=8)

    ctk.CTkButton(
        actions,
        text="Đồng ý" if confirm else "Đóng",
        height=40,
        width=120,
        font=(FONT, 13, "bold"),
        fg_color=color,
        hover_color=ACCENT_HOVER if color == ACCENT else color,
        text_color=TEXT_PRIMARY if color == ACCENT else BG_DARKEST,
        corner_radius=10,
        command=lambda: close(True),
    ).pack(side="left", padx=8)

    # ── Position dialog centered on owner ─────────────────────────────────────
    dialog.update_idletasks()
    dw = max(dialog.winfo_reqwidth(), 440)
    dh = dialog.winfo_reqheight()
    x = owner.winfo_rootx() + (owner.winfo_width() - dw) // 2
    y = owner.winfo_rooty() + (owner.winfo_height() - dh) // 2
    dialog.geometry(f"{dw}x{dh}+{x}+{y}")

    dialog.deiconify()
    dialog.wait_visibility()
    dialog.grab_set()
    dialog.focus_set()
    owner.wait_window(dialog)

    if previous_grab is not None and previous_grab.winfo_exists():
        previous_grab.grab_set()

    return accepted
