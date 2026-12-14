"""Реестр оценок риска гидропланирования."""
import tkinter as tk
from tkinter import messagebox, ttk

from config import (
    ASSESSMENT_STATUS_LABELS,
    COLORS,
    DECISION_LABELS,
    LEVEL_TAGS,
    format_date_ru,
)
from gui.dialogs import AssessmentCardDialog, AssessmentDialog, CancelDialog
from gui.styles import FONT_SMALL, make_tree, stat_card


class AssessmentsFrame(ttk.Frame):
    """Реестр оценок со статистикой, поиском и фильтрами."""

    def __init__(self, parent, db, user):
        super().__init__(parent)
        self.db = db
        self.user = user
        self.rows = {}
        self.refresh_job = None
        self.levels = db.list_reference("risk_levels")

        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        cards = ttk.Frame(self)
        cards.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        for column in range(4):
            cards.columnconfigure(column, weight=1)
        self.stat_values = {}
        for column, (key, title) in enumerate((
                ("total", "Всего оценок"),
                ("high", "Высокий и критический риск"),
                ("confirmed", "Подтверждено"),
                ("closed", "Закрытых ВПП"))):
            frame, value = stat_card(cards, title)
            frame.grid(row=0, column=column, sticky="ew",
                       padx=(0 if column == 0 else 8, 0))
            self.stat_values[key] = value

        toolbar = ttk.Frame(self)
        toolbar.grid(row=1, column=0, sticky="ew", pady=(0, 10))

        filters = ttk.Frame(toolbar)
        filters.pack(fill="x")

        tk.Label(filters, text="Поиск", bg=COLORS["bg"],
                 fg=COLORS["muted"], font=FONT_SMALL).pack(side="left")
        self.search_var = tk.StringVar(value="")
        search_entry = ttk.Entry(filters, textvariable=self.search_var, width=24)
        search_entry.pack(side="left", padx=(8, 12))
        search_entry.bind("<KeyRelease>", self._schedule_refresh)

        tk.Label(filters, text="Уровень", bg=COLORS["bg"], fg=COLORS["muted"],
                 font=FONT_SMALL).pack(side="left")
        self.level_var = tk.StringVar(value="Все уровни")
        self.level_box = ttk.Combobox(
            filters, textvariable=self.level_var, state="readonly", width=15,
            values=["Все уровни"] + [row["name"] for row in self.levels])
        self.level_box.pack(side="left", padx=(8, 12))
        self.level_box.bind("<<ComboboxSelected>>", lambda _event: self.refresh())

        tk.Label(filters, text="Решение", bg=COLORS["bg"], fg=COLORS["muted"],
                 font=FONT_SMALL).pack(side="left")
        self.decision_var = tk.StringVar(value="Все решения")
        self.decision_box = ttk.Combobox(
            filters, textvariable=self.decision_var, state="readonly", width=15,
            values=["Все решения", "допущено", "ограничено", "запрещено"])
        self.decision_box.pack(side="left", padx=(8, 12))
        self.decision_box.bind("<<ComboboxSelected>>", lambda _event: self.refresh())

        tk.Label(filters, text="Статус", bg=COLORS["bg"], fg=COLORS["muted"],
                 font=FONT_SMALL).pack(side="left")
        self.status_var = tk.StringVar(value="Все статусы")
        self.status_box = ttk.Combobox(
            filters, textvariable=self.status_var, state="readonly", width=15,
            values=["Все статусы"] + list(ASSESSMENT_STATUS_LABELS.values()))
        self.status_box.pack(side="left", padx=(8, 12))
        self.status_box.bind("<<ComboboxSelected>>", lambda _event: self.refresh())

        actions = ttk.Frame(toolbar)
        actions.pack(fill="x", pady=(8, 0))
        self.new_button = ttk.Button(actions, text="Новая оценка", style="Accent.TButton",
                                     command=self.create_assessment)
        self.new_button.pack(side="right")
        self.confirm_button = ttk.Button(actions, text="Подтвердить",
                                         style="Secondary.TButton", command=self.confirm)
        self.confirm_button.pack(side="right", padx=8)
        self.cancel_button = ttk.Button(actions, text="Отменить", style="Danger.TButton",
                                        command=self.cancel)
        self.cancel_button.pack(side="right")
        ttk.Button(actions, text="Обновить", style="Secondary.TButton",
                   command=self.refresh).pack(side="right", padx=8)

        container, self.tree = make_tree(
            self,
            ("number", "date", "runway", "aircraft", "score", "level", "decision", "status"),
            ("Номер", "Дата", "ВПП", "Тип ВС", "Балл", "Уровень", "Решение", "Статус"),
            (130, 110, 100, 190, 65, 110, 120, 110),
            height=14,
        )
        container.grid(row=2, column=0, sticky="nsew")
        for code, (background, foreground) in LEVEL_TAGS.items():
            self.tree.tag_configure(code, background=background, foreground=foreground)
        self.tree.bind("<Double-1>", self.open_card)

        self.footer_var = tk.StringVar(value="")
        tk.Label(self, textvariable=self.footer_var, bg=COLORS["bg"], fg=COLORS["muted"],
                 font=FONT_SMALL, anchor="w").grid(row=3, column=0, sticky="w", pady=(6, 0))

        if self.user["role"] != "specialist":
            for button in (self.new_button, self.confirm_button, self.cancel_button):
                button.configure(state="disabled")

        self.refresh()

    def _schedule_refresh(self, _event=None):
        if self.refresh_job is not None:
            self.after_cancel(self.refresh_job)
        self.refresh_job = self.after(250, self.refresh)

    def _level_id(self):
        name = self.level_var.get()
        if name == "Все уровни":
            return None
        return next((row["id"] for row in self.levels if row["name"] == name), None)

    def _status_code(self):
        label = self.status_var.get()
        if label == "Все статусы":
            return None
        return next((code for code, text in ASSESSMENT_STATUS_LABELS.items()
                     if text == label), None)

    def _decision_code(self):
        value = self.decision_var.get()
        return None if value == "Все решения" else value

    def refresh(self):
        self.refresh_job = None
        stats = self.db.get_dashboard_stats()
        self.stat_values["total"].configure(text=str(stats["assessments_total"]))
        self.stat_values["high"].configure(text=str(stats["high_risk_total"]))
        self.stat_values["confirmed"].configure(text=str(stats["confirmed_total"]))
        self.stat_values["closed"].configure(text=str(stats["runways_closed"]))

        rows = self.db.list_assessments(
            search=self.search_var.get().strip(),
            level_id=self._level_id(),
            status=self._status_code(),
            decision=self._decision_code(),
        )
        self.rows = {row["assessment_id"]: row for row in rows}
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            item = self.tree.insert("", "end", iid=str(row["assessment_id"]), values=(
                row["assessment_number"],
                format_date_ru(row["assessed_at"]),
                row["runway_code"],
                "{} {}".format(row["aircraft_icao"], row["aircraft_name"]),
                row["total_score"],
                row["level_name"],
                DECISION_LABELS.get(row["decision"], row["decision"]),
                ASSESSMENT_STATUS_LABELS.get(row["status"], row["status"]),
            ))
            if row["level_code"] in LEVEL_TAGS:
                self.tree.item(item, tags=(row["level_code"],))
        self.footer_var.set("Показано записей: {}".format(len(rows)))

    def _selected(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo("Оценки", "Выберите оценку в таблице.", parent=self)
            return None
        return self.rows.get(int(selection[0]))

    def open_card(self, _event=None):
        row = self._selected()
        if row is None:
            return
        dialog = AssessmentCardDialog(
            self, self.db, self.user, row["assessment_id"], on_change=self.refresh)
        self.wait_window(dialog)

    def create_assessment(self):
        if self.user["role"] != "specialist":
            return
        dialog = AssessmentDialog(self, self.db, self.user)
        self.wait_window(dialog)
        if dialog.result:
            self.refresh()

    def confirm(self):
        row = self._selected()
        if row is None:
            return
        if row["status"] != "draft":
            messagebox.showinfo("Подтверждение",
                                "Подтвердить можно только черновик.", parent=self)
            return
        if not messagebox.askyesno(
                "Подтверждение",
                "Подтвердить оценку {}?".format(row["assessment_number"]), parent=self):
            return
        try:
            self.db.confirm_assessment(row["assessment_id"], self.user["id"])
        except ValueError as error:
            messagebox.showerror("Ошибка", str(error), parent=self)
            return
        messagebox.showinfo("Оценка подтверждена",
                            "Оценка {} подтверждена.".format(row["assessment_number"]),
                            parent=self)
        self.refresh()

    def cancel(self):
        row = self._selected()
        if row is None:
            return
        if row["status"] == "cancelled":
            messagebox.showinfo("Отмена", "Оценка уже отменена.", parent=self)
            return
        dialog = CancelDialog(self, row["assessment_number"])
        self.wait_window(dialog)
        if not dialog.result:
            return
        try:
            self.db.cancel_assessment(
                row["assessment_id"], dialog.result, self.user["id"])
        except ValueError as error:
            messagebox.showerror("Ошибка", str(error), parent=self)
            return
        messagebox.showinfo("Оценка отменена",
                            "Оценка {} отменена.".format(row["assessment_number"]),
                            parent=self)
        self.refresh()
