"""Отчёты за период с выгрузкой в Excel и CSV."""
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from config import COLORS, DECISION_LABELS, format_date_ru
from database.db_manager import decimal_text
from gui.export import export_to_csv, export_to_excel
from gui.styles import FONT_SMALL, make_tree

REPORTS = [
    {
        "key": "r1",
        "title": "Р1. Сводка оценок риска за период",
        "headers": ("Уровень риска", "Количество", "Доля, %", "Средний балл",
                    "Допущено", "Ограничено", "Запрещено"),
        "widths": (190, 100, 90, 120, 100, 110, 110),
    },
    {
        "key": "r2",
        "title": "Р2. Риск по ВПП и типам ВС",
        "headers": ("ВПП", "Тип ВС", "Оценок", "Средний балл",
                    "Максимальный балл", "Высоких и критических"),
        "widths": (110, 280, 90, 120, 150, 170),
    },
    {
        "key": "r3",
        "title": "Р3. Оценки высокого риска",
        "headers": ("Дата", "Номер", "ВПП", "Тип ВС", "Балл", "Уровень",
                    "Главный фактор", "Решение", "Специалист"),
        "widths": (85, 110, 70, 165, 50, 90, 240, 95, 200),
    },
]


class ReportsFrame(ttk.Frame):
    """Формирование трёх отчётов и экспорт данных."""

    def __init__(self, parent, db, user):
        super().__init__(parent)
        self.db = db
        self.user = user
        self.current_title = ""
        self.current_headers = ()
        self.current_rows = []
        self.current_period = ""

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        panel = tk.Frame(self, bg=COLORS["card"], highlightbackground=COLORS["border"],
                         highlightthickness=1)
        panel.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        inner = tk.Frame(panel, bg=COLORS["card"])
        inner.pack(fill="x", padx=16, pady=12)

        tk.Label(inner, text="Период с", bg=COLORS["card"], fg=COLORS["muted"],
                 font=FONT_SMALL).pack(side="left")
        self.date_from_var = tk.StringVar(value="01.10.2026")
        ttk.Entry(inner, textvariable=self.date_from_var, width=12).pack(
            side="left", padx=(8, 10))
        tk.Label(inner, text="по", bg=COLORS["card"], fg=COLORS["muted"],
                 font=FONT_SMALL).pack(side="left")
        self.date_to_var = tk.StringVar(value="31.12.2026")
        ttk.Entry(inner, textvariable=self.date_to_var, width=12).pack(
            side="left", padx=(8, 18))

        self.report_var = tk.StringVar(value=REPORTS[0]["title"])
        report_box = ttk.Combobox(
            inner, textvariable=self.report_var, state="readonly", width=44,
            values=[item["title"] for item in REPORTS])
        report_box.pack(side="left")
        ttk.Button(inner, text="Сформировать", style="Accent.TButton",
                   command=self.build_report).pack(side="left", padx=(14, 0))

        container, self.tree = make_tree(
            self, ("c0",), ("Отчёт не сформирован",), (900,), height=14)
        container.grid(row=1, column=0, sticky="nsew")

        self.summary_var = tk.StringVar(value="Выберите отчёт и нажмите «Сформировать».")
        tk.Label(self, textvariable=self.summary_var, bg=COLORS["bg"], fg=COLORS["muted"],
                 font=FONT_SMALL, anchor="w").grid(row=2, column=0, sticky="w", pady=(8, 0))

        buttons = ttk.Frame(self)
        buttons.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        ttk.Button(buttons, text="Экспорт CSV", style="Secondary.TButton",
                   command=self.export_csv).pack(side="right")
        ttk.Button(buttons, text="Экспорт Excel", style="Accent.TButton",
                   command=self.export_excel).pack(side="right", padx=8)
        tk.Label(buttons, text="Файлы сохраняются в папку exports", bg=COLORS["bg"],
                 fg=COLORS["muted"], font=FONT_SMALL).pack(side="left")

    def _parse_date(self, text, label):
        text = (text or "").strip()
        if not text:
            raise ValueError("Укажите дату начала и дату окончания периода")
        try:
            return datetime.strptime(text, "%d.%m.%Y")
        except ValueError:
            raise ValueError(
                "{} должна быть в формате ДД.ММ.ГГГГ".format(label)) from None

    def _report(self):
        title = self.report_var.get()
        return next((item for item in REPORTS if item["title"] == title), REPORTS[0])

    def _set_columns(self, headers, widths):
        columns = tuple("c{}".format(index) for index in range(len(headers)))
        self.tree.configure(columns=columns, show="headings")
        for index, header in enumerate(headers):
            column = columns[index]
            self.tree.heading(column, text=header, anchor="w")
            self.tree.column(column, width=widths[index], minwidth=60,
                             anchor="w", stretch=True)

    def build_report(self):
        try:
            start = self._parse_date(self.date_from_var.get(), "Дата начала")
            end = self._parse_date(self.date_to_var.get(), "Дата окончания")
        except ValueError as error:
            messagebox.showerror("Ошибка", str(error), parent=self)
            return
        if start > end:
            messagebox.showerror(
                "Ошибка", "Дата начала не должна быть позже даты окончания.", parent=self)
            return
        date_from = start.strftime("%Y-%m-%d")
        date_to = end.strftime("%Y-%m-%d")
        report = self._report()

        if report["key"] == "r1":
            rows = self._rows_r1(date_from, date_to)
        elif report["key"] == "r2":
            rows = self._rows_r2(date_from, date_to)
        else:
            rows = self._rows_r3(date_from, date_to)

        self.current_title = report["title"]
        self.current_headers = report["headers"]
        self.current_rows = rows
        self.current_period = "Период: {} - {}".format(
            start.strftime("%d.%m.%Y"), end.strftime("%d.%m.%Y"))

        self._set_columns(report["headers"], report["widths"])
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            self.tree.insert("", "end", values=row)
        self.summary_var.set(self._summary(report, rows))

    def _rows_r1(self, date_from, date_to):
        rows = []
        for item in self.db.report_summary(date_from, date_to):
            rows.append((
                str(item["level_name"]).capitalize(),
                item["count"],
                decimal_text(item["share_percent"]),
                decimal_text(item["avg_score"]),
                item["allowed_count"],
                item["limited_count"],
                item["forbidden_count"],
            ))
        return rows

    def _rows_r2(self, date_from, date_to):
        rows = []
        for item in self.db.report_by_runway(date_from, date_to):
            rows.append((
                item["runway_code"],
                "{} {}".format(item["aircraft_icao"], item["aircraft_name"]),
                item["count"],
                decimal_text(item["avg_score"]),
                item["max_score"],
                item["high_count"],
            ))
        return rows

    def _rows_r3(self, date_from, date_to):
        rows = []
        for item in self.db.report_high_risk(date_from, date_to):
            rows.append((
                format_date_ru(item["assessed_at"]),
                item["assessment_number"],
                item["runway_code"],
                "{} {}".format(item["aircraft_icao"], item["aircraft_name"]),
                item["total_score"],
                item["level_name"],
                item["main_factor"],
                DECISION_LABELS.get(item["decision"], item["decision"]),
                item["specialist_name"],
            ))
        return rows

    @staticmethod
    def _summary(report, rows):
        if not rows:
            return "За выбранный период данные не найдены."
        if report["key"] == "r1":
            total = sum(row[1] for row in rows)
            allowed = sum(row[4] for row in rows)
            limited = sum(row[5] for row in rows)
            forbidden = sum(row[6] for row in rows)
            return ("Всего оценок: {}. Решений «допущено»: {}, «ограничено»: {}, "
                    "«запрещено»: {}.".format(total, allowed, limited, forbidden))
        if report["key"] == "r2":
            total = sum(row[2] for row in rows)
            return "Групп ВПП и типов ВС: {}. Всего оценок: {}.".format(len(rows), total)
        return "Оценок высокого и критического риска: {}.".format(len(rows))

    def _check_ready(self):
        if not self.current_rows:
            messagebox.showinfo(
                "Экспорт", "Сначала сформируйте отчёт с данными.", parent=self)
            return False
        return True

    def export_excel(self):
        if not self._check_ready():
            return
        try:
            path = export_to_excel(
                self.current_title, self.current_headers, self.current_rows,
                self.current_period)
        except OSError as error:
            messagebox.showerror("Экспорт", "Не удалось сохранить файл: {}".format(error),
                                 parent=self)
            return
        messagebox.showinfo("Экспорт", "Файл сохранён:\n{}".format(path), parent=self)

    def export_csv(self):
        if not self._check_ready():
            return
        try:
            path = export_to_csv(
                self.current_title, self.current_headers, self.current_rows,
                self.current_period)
        except OSError as error:
            messagebox.showerror("Экспорт", "Не удалось сохранить файл: {}".format(error),
                                 parent=self)
            return
        messagebox.showinfo("Экспорт", "Файл сохранён:\n{}".format(path), parent=self)
