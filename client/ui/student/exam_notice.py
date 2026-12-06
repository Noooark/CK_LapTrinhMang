"""Shared overlay for exam consent and monitoring notices."""

import customtkinter as ctk

from client.ui.utils import ACCENT, ACCENT_TEXT, BG_DARK, BG_DARKEST, BG_ELEVATED, BG_HOVER, FONT, TEXT_SUBTLE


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


def exam_start_notice(parent, exam, on_confirm, on_cancel):
    duration = exam.get("duration_minutes", 30)
    schedule = f"\nHạn nộp: {exam['closes_at']} (giờ Việt Nam)." if exam.get("closes_at") else ""
    camera = "\nĐề thi này yêu cầu kiểm tra camera trước khi bắt đầu." if exam.get("camera_required") else ""
    overlay, card = exam_notice(
        parent, "Xác nhận vào thi",
        f"{exam.get('title')}\nThời gian làm bài: tối đa {duration} phút.{schedule}{camera}\n\n"
        "Hệ thống ghi nhận việc rời cửa sổ, yêu cầu đóng cửa sổ và mất kết nối trong lúc thi. "
        "Giáo viên phụ trách có thể xem các cảnh báo.",
        ACCENT,
    )
    actions = ctk.CTkFrame(card, fg_color="transparent")
    actions.pack(pady=(4, 20))
    ctk.CTkButton(actions, text="Quay lại", fg_color=BG_ELEVATED, hover_color=BG_HOVER,
                  command=on_cancel).pack(side="left", padx=6)
    ctk.CTkButton(actions, text="Đồng ý vào thi", command=on_confirm).pack(side="left", padx=6)
    return overlay
