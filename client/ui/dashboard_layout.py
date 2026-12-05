import customtkinter as ctk

from client.ui.utils import (
    ACCENT, ACCENT_GLOW, ACCENT_TEXT, BG_BORDER, BG_DARK, BG_DARKEST,
    BG_ELEVATED, BG_HOVER, DANGER, FONT, TEXT_MUTED, TEXT_PRIMARY, TEXT_SUBTLE,
)


def build_dashboard(parent, role, user, sections, on_select, on_logout):
    """Set up the navigation rail and the content area for a role dashboard."""
    parent.configure(fg_color=BG_DARKEST)
    parent.grid_rowconfigure(0, weight=1)
    parent.grid_columnconfigure(1, weight=1)

    sidebar = ctk.CTkFrame(parent, width=222, corner_radius=0, fg_color=BG_DARK)
    sidebar.grid(row=0, column=0, sticky="nsew")
    sidebar.grid_propagate(False)
    sidebar.grid_columnconfigure(0, weight=1)
    sidebar.grid_rowconfigure(len(sections) + 1, weight=1)

    brand = ctk.CTkFrame(sidebar, fg_color="transparent")
    brand.grid(row=0, column=0, padx=20, pady=(26, 30), sticky="ew")
    ctk.CTkLabel(
        brand, text="Q", width=37, height=37, corner_radius=11,
        fg_color=ACCENT, text_color=TEXT_PRIMARY, font=(FONT, 20, "bold"),
    ).pack(side="left", padx=(0, 10))
    ctk.CTkLabel(brand, text="QuizApp", font=(FONT, 20, "bold")).pack(side="left")

    buttons = {}
    for row, (key, symbol, label) in enumerate(sections, start=1):
        button = ctk.CTkButton(
            sidebar, text=f"{symbol}   {label}", height=44, corner_radius=9, anchor="w",
            font=(FONT, 13), fg_color="transparent", text_color=TEXT_SUBTLE,
            hover_color=BG_HOVER, command=lambda key=key: on_select(key),
        )
        button.grid(row=row, column=0, padx=12, pady=3, sticky="ew")
        buttons[key] = button

    account = ctk.CTkFrame(sidebar, fg_color=BG_ELEVATED, border_width=1, border_color=BG_BORDER)
    account.grid(row=len(sections) + 2, column=0, padx=12, pady=(12, 5), sticky="ew")
    account.grid_columnconfigure(1, weight=1)
    name = user.get("full_name") or user.get("username") or role
    ctk.CTkLabel(
        account, text=name[0].upper(), width=32, height=32, corner_radius=10,
        fg_color=ACCENT_GLOW, text_color=ACCENT_TEXT, font=(FONT, 14, "bold"),
    ).grid(row=0, column=0, rowspan=2, padx=(10, 8), pady=9)
    ctk.CTkLabel(
        account, text=name, font=(FONT, 12, "bold"), wraplength=128, justify="left",
    ).grid(row=0, column=1, sticky="sw", pady=(8, 0))
    ctk.CTkLabel(
        account, text=role, font=(FONT, 11), text_color=TEXT_MUTED,
    ).grid(row=1, column=1, sticky="nw", pady=(0, 7))

    ctk.CTkButton(
        sidebar, text="↪   Đăng xuất", height=40, anchor="w", font=(FONT, 13),
        fg_color="transparent", hover_color=BG_HOVER, text_color=DANGER, command=on_logout,
    ).grid(row=len(sections) + 3, column=0, sticky="ew", padx=12, pady=(4, 12))

    content = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0)
    content.grid(row=0, column=1, sticky="nsew")
    content.grid_rowconfigure(0, weight=1)
    content.grid_columnconfigure(0, weight=1)
    return sidebar, content, buttons


def select_section(buttons, selected):
    for key, button in buttons.items():
        active = key == selected
        button.configure(
            fg_color=ACCENT_GLOW if active else "transparent",
            text_color=ACCENT_TEXT if active else TEXT_SUBTLE,
        )
