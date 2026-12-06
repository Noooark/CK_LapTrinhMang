from tkinter import TclError

import customtkinter as ctk

from client.ui.utils import DANGER, FONT, TEXT_MUTED


class ExamPublicationDialog(ctk.CTkToplevel):
    def __init__(self, master, worker, exam_id, on_saved):
        super().__init__(master)
        self.worker = worker
        self.exam_id = exam_id
        self.on_saved = on_saved
        self.questions = {}
        self.edits = {}
        self.current_question = None

        self.title("Công bố kết quả")
        self.geometry("615x625")
        self.transient(master.winfo_toplevel())
        self._build_ui()
        self.update_idletasks()
        try:
            self.grab_set()
        except TclError:
            self.lift()
        self.worker.request("GET_EXAM_PUBLICATION", {"exam_id": exam_id}, self._load)

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(6, weight=1)
        self.heading = ctk.CTkLabel(self, text="Công bố kết quả", font=(FONT, 21, "bold"), wraplength=565)
        self.heading.grid(row=0, column=0, sticky="w", padx=18, pady=(13, 5))
        ctk.CTkLabel(
            self, text="Lịch dùng giờ Việt Nam (YYYY-MM-DD HH:MM). Bỏ trống để công bố khi đủ điều kiện.",
            wraplength=565, justify="left", text_color=TEXT_MUTED,
        ).grid(row=1, column=0, sticky="w", padx=18)
        card = ctk.CTkFrame(self)
        card.grid(row=2, column=0, sticky="ew", padx=18, pady=7)
        card.grid_columnconfigure(1, weight=1)
        self.fields = {}
        for index, (key, label) in enumerate((
            ("scores", "Điểm và số câu đúng"), ("answers", "Đáp án và lời giải"),
        )):
            check = ctk.CTkCheckBox(card, text=label, state="disabled")
            check.grid(row=2*index, column=0, sticky="w", padx=10, pady=(9, 0))
            entry = ctk.CTkEntry(card, state="disabled")
            entry.grid(row=2*index, column=1, sticky="ew", padx=10, pady=(9, 0))
            state = ctk.CTkLabel(card, text="", text_color=TEXT_MUTED)
            state.grid(row=2*index+1, column=0, columnspan=2, sticky="w", padx=10, pady=(0, 3))
            self.fields[key] = check, entry, state

        ctk.CTkLabel(self, text="Lời giải theo câu", font=(FONT, 14, "bold")).grid(
            row=3, column=0, sticky="w", padx=18,
        )
        self.menu = ctk.CTkOptionMenu(self, values=["Đang tải…"], state="disabled", command=self._select_question)
        self.menu.grid(row=4, column=0, sticky="ew", padx=18, pady=4)
        self.question_text = ctk.CTkLabel(self, text="", justify="left", wraplength=565)
        self.question_text.grid(row=5, column=0, sticky="w", padx=18)
        self.explanation = ctk.CTkTextbox(self, height=110, state="disabled")
        self.explanation.grid(row=6, column=0, sticky="nsew", padx=18, pady=5)
        self.notice = ctk.CTkLabel(self, text="", text_color=DANGER, wraplength=565, justify="left")
        self.notice.grid(row=7, column=0, sticky="w", padx=18)
        self.save = ctk.CTkButton(self, text="Lưu cài đặt", state="disabled", command=self._save)
        self.save.grid(row=8, column=0, sticky="e", padx=18, pady=(4, 14))

    def _load(self, response):
        if not self.winfo_exists():
            return
        if response["status"] != "SUCCESS":
            self.notice.configure(text=response["message"])
            return
        exam = response["data"]
        self.heading.configure(text=f"Công bố · {exam['title']}")
        for key, (check, entry, state) in self.fields.items():
            published = exam[f"{key}_published"]
            date = exam[f"{key}_at_utc"]
            hint = f"Đã công bố · {date}" if published else f"Đã lên lịch · {date}" if date else "Chưa công bố"
            if key == "answers" and not published:
                hint += f" · Sớm nhất {exam['answers_from']}"
            state.configure(text=hint)
            if not published:
                check.configure(state="normal")
                entry.configure(state="normal")
        self.questions = {f"Câu {i}": row for i, row in enumerate(exam["questions"], 1)}
        if self.questions:
            labels = list(self.questions)
            self.menu.configure(values=labels, state="normal")
            self.menu.set(labels[0])
            self.explanation.configure(state="normal")
            self._select_question(labels[0])
        self.save.configure(state="normal")

    def _store_edit(self):
        if self.current_question is None:
            return
        question = self.questions[self.current_question]
        value = self.explanation.get("1.0", "end-1c").strip()
        if value == (question["explanation"] or ""):
            self.edits.pop(question["id"], None)
        else:
            self.edits[question["id"]] = value

    def _select_question(self, label):
        self._store_edit()
        self.current_question = label
        question = self.questions[label]
        self.question_text.configure(text=f"{question['content']}\nĐáp án: {question['correct_answer']}")
        self.explanation.delete("1.0", "end")
        self.explanation.insert("1.0", self.edits.get(question["id"], question["explanation"] or ""))

    def _save(self):
        self._store_edit()
        explanations = [{"question_id": key, "text": value} for key, value in self.edits.items()]
        payload = {"exam_id": self.exam_id, "explanations": explanations}
        for key, (check, entry, _) in self.fields.items():
            if check.get():
                payload[key + "_at"] = entry.get().strip()
        if not explanations and len(payload) == 2:
            self.notice.configure(text="Chọn nội dung cần công bố hoặc nhập lời giải.")
            return
        self.save.configure(state="disabled")
        self.worker.request("SAVE_EXAM_PUBLICATION", payload, self._on_saved)

    def _on_saved(self, response):
        if not self.winfo_exists():
            return
        if response["status"] == "SUCCESS":
            self.destroy()
            self.on_saved(response["message"])
        else:
            self.notice.configure(text=response["message"])
            self.save.configure(state="normal")
