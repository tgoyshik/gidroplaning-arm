"""Раздел ВПП: текущие статусы и журнал изменений."""
import tkinter as tk
from tkinter import messagebox, ttk

from config import COLORS, format_date_ru
from gui.dialogs import StatusDialog
from gui.styles import FONT_SECTION, FONT_SMALL, make_tree

STATUS_TAGS = {
    "открыта": ("#EAF5EA", "#2E7D32"),
    "ограничена": ("#FFF7DF", "#8A6100"),
    "закрыта": ("#FBE9E7", COLORS["danger"]),
}


class RunwaysFrame(ttk.Frame):
    """Таблица ВПП с текущим статусом и журналом."""

    def __init__(self, parent, db, user):
        super().__init__(parent)
        self.db = db
        self.user = user
        self.runway_rows = []

        self.grid_rowconfigure(1, weight=3)
        self.grid_rowconfigure(4, weight=2)
        self.grid_columnconfigure(0, weight=1)

        toolbar = ttk.Frame(self)
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        tk.Label(toolbar, text="Текущее состояние ВПП", bg=COLORS["bg"],
                 fg=COLORS["text"], font=FONT_SECTION).pack(side="left")
        ttk.Button(toolbar, text="Обновить", style="Secondary.TButton",
                   command=self.refresh).pack(side="right")
        if self.user["role"] == "specialist":
            ttk.Button(toolbar, text="Изменить статус", style="Accent.TButton",
                       command=self.change_status).pack(side="right", padx=8)

        container, self.tree = make_tree(
            self,
            ("code", "name", "length", "status", "reason", "started", "last"),
            ("Код", "Наименование", "Длина, м", "Статус", "Причина",
             "Начало статуса", "Последняя подтверждённая оценка"),
            (90, 170, 75, 105, 245, 125, 230),
            height=8,
        )
        container.grid(row=1, column=0, sticky="nsew")
        for code, (background, foreground) in STATUS_TAGS.items():
            self.tree.tag_configure(code, background=background, foreground=foreground)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        self.reason_var = tk.StringVar(value="")
        tk.Label(self, textvariable=self.reason_var, bg=COLORS["bg"],
                 fg=COLORS["muted"], font=FONT_SMALL, anchor="w",
                 justify="left", wraplength=1100).grid(
            row=2, column=0, sticky="w", pady=(8, 0))

        tk.Label(self, text="Журнал статусов выбранной ВПП, последние 50 записей",
                 bg=COLORS["bg"], fg=COLORS["text"], font=FONT_SECTION,
                 anchor="w").grid(row=3, column=0, sticky="w", pady=(12, 8))

        log_container, self.log_tree = make_tree(
            self,
            ("status", "reason", "assessment", "started", "ended"),
            ("Статус", "Причина", "Оценка", "Начало", "Окончание"),
            (110, 470, 140, 150, 150),
            height=6,
        )
        log_container.grid(row=4, column=0, sticky="nsew")
        self.empty_var = tk.StringVar(value="Выберите ВПП, чтобы увидеть журнал.")
        tk.Label(self, textvariable=self.empty_var, bg=COLORS["bg"],
                 fg=COLORS["muted"], font=FONT_SMALL, anchor="w").grid(
            row=5, column=0, sticky="w", pady=(6, 0))

        self.refresh()

    @staticmethod
    def _short_reason(text, limit=34):
        text = (text or "").strip()
        if not text:
            return ""
        head = text.split(":")[0].strip()
        if len(head) <= limit:
            return head
        return head[:limit - 3].rstrip() + "..."

    def refresh(self):
        selected = None
        if self.tree.selection():
            try:
                selected = int(self.tree.selection()[0])
            except ValueError:
                selected = None
        self.tree.delete(*self.tree.get_children())
        self.runway_rows = self.db.list_runways()
        for row in self.runway_rows:
            last = "нет"
            if row["last_confirmed_number"]:
                last = "{}, {} б., {}".format(
                    row["last_confirmed_number"],
                    row["last_confirmed_score"],
                    row["last_confirmed_level"],
                )
            item = self.tree.insert("", "end", iid=str(row["runway_id"]), values=(
                row["runway_code"],
                row["runway_name"],
                row["length_m"],
                row["status"],
                self._short_reason(row["status_reason"]),
                format_date_ru(row["status_started_at"], True),
                last,
            ))
            if row["status"] in STATUS_TAGS:
                self.tree.item(item, tags=(row["status"],))
        children = self.tree.get_children()
        if selected is not None and str(selected) in children:
            self.tree.selection_set(str(selected))
            self._load_log(selected)
        elif children:
            first = children[0]
            self.tree.selection_set(first)
            self.tree.focus(first)
            self.tree.see(first)
            self._load_log(int(first))
        else:
            self.log_tree.delete(*self.log_tree.get_children())
            self.reason_var.set("")
            self.empty_var.set("Выберите ВПП, чтобы увидеть журнал.")

    def _on_select(self, _event=None):
        selection = self.tree.selection()
        if not selection:
            return
        self._load_log(int(selection[0]))

    def _load_log(self, runway_id):
        row = next(
            (item for item in self.runway_rows if item["runway_id"] == runway_id), None)
        if row is not None:
            self.reason_var.set("Причина текущего статуса: {}".format(
                row["status_reason"] or "не указана"))
        rows = self.db.get_status_log(runway_id, 50)
        self.log_tree.delete(*self.log_tree.get_children())
        for item in rows:
            self.log_tree.insert("", "end", values=(
                item["status"],
                item["reason"],
                item["assessment_number"] or "",
                format_date_ru(item["started_at"], True),
                format_date_ru(item["ended_at"], True) if item["ended_at"] else "действует",
            ))
        self.empty_var.set("Записей журнала: {}".format(len(rows)))

    def _selected_runway(self):
        selection = self.tree.selection()
        if not selection:
            return None
        runway_id = int(selection[0])
        return next(
            (row for row in self.runway_rows if row["runway_id"] == runway_id), None)

    def change_status(self):
        runway = self._selected_runway()
        if runway is None:
            messagebox.showinfo("ВПП", "Выберите ВПП в таблице.", parent=self)
            return
        dialog = StatusDialog(self, self.db, self.user, runway)
        self.wait_window(dialog)
        if dialog.result:
            self.refresh()
