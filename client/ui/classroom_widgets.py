from tkinter import ttk

import customtkinter as ctk

from client.ui.utils import DANGER, FONT


def make_table(parent, columns):
    tree = ttk.Treeview(
        parent, columns=[key for key, _, _, _ in columns], show="headings", selectmode="browse",
    )
    for key, title, width, anchor in columns:
        tree.heading(key, text=title, anchor=anchor)
        tree.column(key, width=width, minwidth=width, anchor=anchor)
    vertical = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
    horizontal = ttk.Scrollbar(parent, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    tree.grid(row=0, column=0, sticky="nsew")
    vertical.grid(row=0, column=1, sticky="ns")
    horizontal.grid(row=1, column=0, sticky="ew")
    parent.grid_columnconfigure(0, weight=1)
    parent.grid_rowconfigure(0, weight=1)
    return tree


def prompt_text(parent, title, label, button_text, on_submit, *, initial="", limit):
    dialog = ctk.CTkToplevel(parent)
    dialog.title(title)
    root = parent.winfo_toplevel()
    dialog.transient(root)
    dialog.resizable(False, False)
    dialog.geometry(f"+{root.winfo_rootx() + 220}+{root.winfo_rooty() + 135}")
    ctk.CTkLabel(dialog, text=label, font=(FONT, 14, "bold")).pack(anchor="w", padx=20, pady=(14, 4))
    entry = ctk.CTkEntry(dialog, width=335, height=38)
    entry.pack(padx=20)
    if initial:
        entry.insert(0, initial)
        entry.select_range(0, "end")
    notice = ctk.CTkLabel(dialog, text="", text_color=DANGER, wraplength=335)
    notice.pack(anchor="w", padx=20)

    def submit(_event=None):
        value = entry.get().strip()
        if not 1 <= len(value) <= limit:
            notice.configure(text=f"Nhập từ 1 đến {limit} ký tự.")
            return
        dialog.destroy()
        on_submit(value)

    ctk.CTkButton(dialog, text=button_text, command=submit).pack(anchor="e", padx=20, pady=(0, 14))
    entry.bind("<Return>", submit)
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    dialog.update_idletasks()
    dialog.grab_set()
    entry.focus_set()
