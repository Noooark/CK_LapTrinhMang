"""Shared overlay for exam consent and monitoring notices."""

import customtkinter as ctk

from client.ui.utils import ACCENT, ACCENT_TEXT, BG_DARK, BG_DARKEST, FONT, TEXT_SUBTLE


def exam_notice(parent, title, message, color):
    overlay = ctk.CTkFrame(parent, corner_radius=0, fg_color=BG_DARKEST)
    overlay.place(relwidth=1, relheight=1)

    card = ctk.CTkFrame(overlay, corner_radius=16, fg_color=BG_DARK,
                        border_width=1, border_color=color)
    card.place(relx=0.5, rely=0.5, anchor="center")
    ctk.CTkLabel(
        card, text=title, text_color=ACCENT_TEXT if color == ACCENT else color,
        font=(FONT, 22, "bold"), wraplength=420, justify="center",
    ).pack(padx=29, pady=(24, 8))
    ctk.CTkLabel(
        card, text=message, font=(FONT, 14), text_color=TEXT_SUBTLE,
        wraplength=420, justify="center",
    ).pack(padx=29, pady=(0, 13))

    overlay.focus_set()
    return overlay, card
