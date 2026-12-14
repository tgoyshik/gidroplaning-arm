"""Справочники: ВПП, типы ВС, факторы и уровни риска."""
import tkinter as tk
from tkinter import messagebox, ttk

from config import COLORS
from database.db_manager import decimal_text
from gui.dialogs import ReferenceDialog
from gui.styles import FONT_SMALL, make_tree

SURFACE_TYPES = ["асфальтобетон", "бетон", "армобетон", "грунт"]
AIRCRAFT_CATEGORIES = ["региональный", "средний", "тяжёлый"]
DECISIONS = ["допущено", "ограничено", "запрещено"]

REFERENCE_SCHEMAS = [
    {
        "table": "runways",
        "title": "ВПП",
        "columns": ("code", "name", "length_m", "width_m", "surface_type",
                    "magnetic_course", "elevation_m", "is_active"),
        "headings": ("Код", "Наименование", "Длина, м", "Ширина, м", "Покрытие",
                     "Курс", "Превышение, м", "Активна"),
        "widths": (95, 210, 80, 80, 120, 70, 105, 70),
        "fields": [
            {"key": "code", "label": "Код", "type": "text"},
            {"key": "name", "label": "Наименование", "type": "text"},
            {"key": "length_m", "label": "Длина, м", "type": "int"},
            {"key": "width_m", "label": "Ширина, м", "type": "int"},
            {"key": "surface_type", "label": "Тип покрытия", "type": "choice",
             "choices": SURFACE_TYPES},
            {"key": "magnetic_course", "label": "Магнитный курс", "type": "int"},
            {"key": "elevation_m", "label": "Превышение, м", "type": "int"},
            {"key": "is_active", "label": "Признак активности", "type": "bool"},
        ],
    },
    {
        "table": "aircraft_types",
        "title": "Типы ВС",
        "columns": ("icao_code", "name", "category", "landing_speed_kmh",
                    "tire_pressure_psi", "min_runway_length_m", "is_active"),
        "headings": ("Код ИКАО", "Наименование", "Категория", "Посадочная скорость, км/ч",
                     "Давление в шинах, psi", "Мин. длина ВПП, м", "Активен"),
        "widths": (85, 200, 120, 160, 150, 140, 70),
        "fields": [
            {"key": "icao_code", "label": "Код ИКАО", "type": "text"},
            {"key": "name", "label": "Наименование", "type": "text"},
            {"key": "category", "label": "Категория", "type": "choice",
             "choices": AIRCRAFT_CATEGORIES},
            {"key": "landing_speed_kmh", "label": "Посадочная скорость, км/ч", "type": "int"},
            {"key": "tire_pressure_psi", "label": "Давление в шинах, psi", "type": "float"},
            {"key": "min_runway_length_m", "label": "Минимальная длина ВПП, м", "type": "int"},
            {"key": "is_active", "label": "Признак активности", "type": "bool"},
        ],
    },
    {
        "table": "risk_factors",
        "title": "Факторы риска",
        "columns": ("code", "name", "max_score", "unit", "description"),
        "headings": ("Код", "Наименование", "Макс. балл", "Единица", "Описание"),
        "widths": (110, 330, 95, 110, 410),
        "fields": [
            {"key": "code", "label": "Код", "type": "text"},
            {"key": "name", "label": "Наименование", "type": "text"},
            {"key": "max_score", "label": "Максимальный балл", "type": "int"},
            {"key": "unit", "label": "Единица измерения", "type": "text"},
            {"key": "description", "label": "Описание", "type": "text"},
        ],
    },
    {
        "table": "risk_levels",
        "title": "Уровни риска",
        "columns": ("code", "name", "min_score", "max_score", "color_hex",
                    "default_decision", "action_text"),
        "headings": ("Код", "Наименование", "Мин. балл", "Макс. балл", "Цвет",
                     "Решение", "Рекомендуемые действия"),
        "widths": (85, 130, 85, 85, 90, 120, 430),
        "fields": [
            {"key": "code", "label": "Код", "type": "text"},
            {"key": "name", "label": "Наименование", "type": "text"},
            {"key": "min_score", "label": "Минимальный балл", "type": "int"},
            {"key": "max_score", "label": "Максимальный балл", "type": "int"},
            {"key": "color_hex", "label": "Цвет (#RRGGBB)", "type": "text"},
            {"key": "default_decision", "label": "Решение по умолчанию", "type": "choice",
             "choices": DECISIONS},
            {"key": "action_text", "label": "Рекомендуемые действия", "type": "text"},
        ],
    },
]


class ReferenceFrame(ttk.Frame):
    """Вкладки справочников."""

    def __init__(self, parent, db, user):
        super().__init__(parent)
        self.db = db
        self.user = user
        self.trees = {}
        self.rows = {}
        self.counts = {}

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True)
        for schema in REFERENCE_SCHEMAS:
            tab = ttk.Frame(notebook, style="Page.TFrame")
            notebook.add(tab, text=schema["title"])
            self._build_tab(tab, schema)
        for schema in REFERENCE_SCHEMAS:
            self.refresh(schema["table"])

    def _build_tab(self, tab, schema):
        tab.grid_rowconfigure(0, weight=1)
        tab.grid_columnconfigure(0, weight=1)
        container, tree = make_tree(
            tab, schema["columns"], schema["headings"], schema["widths"], height=14)
        container.grid(row=0, column=0, sticky="nsew", pady=(10, 0))
        self.trees[schema["table"]] = tree
        tree.bind("<Double-1>", lambda _event, name=schema["table"]: self.edit(name))

        bar = ttk.Frame(tab)
        bar.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        count_label = tk.Label(bar, text="Всего записей: 0", bg=COLORS["bg"],
                               fg=COLORS["muted"], font=FONT_SMALL)
        count_label.pack(side="left")
        self.counts[schema["table"]] = count_label
        if self.user["role"] == "specialist":
            ttk.Button(bar, text="Добавить", style="Accent.TButton",
                       command=lambda name=schema["table"]: self.add(name)).pack(side="right")
            ttk.Button(bar, text="Изменить", style="Secondary.TButton",
                       command=lambda name=schema["table"]: self.edit(name)).pack(
                side="right", padx=8)

    def _schema(self, table):
        return next(item for item in REFERENCE_SCHEMAS if item["table"] == table)

    def refresh(self, table):
        schema = self._schema(table)
        rows = self.db.list_reference(table)
        self.rows[table] = rows
        tree = self.trees[table]
        tree.delete(*tree.get_children())
        for row in rows:
            values = []
            for column in schema["columns"]:
                value = row.get(column, "")
                if column == "is_active":
                    values.append("Да" if value == 1 else "Нет")
                elif isinstance(value, float):
                    values.append(decimal_text(value))
                elif value is None:
                    values.append("")
                else:
                    values.append(str(value))
            tree.insert("", "end", iid=str(row["id"]), values=values)
        self.counts[table].configure(text="Всего записей: {}".format(len(rows)))

    def _selected(self, table):
        tree = self.trees[table]
        if not tree.selection():
            messagebox.showinfo("Справочник", "Выберите запись в таблице.", parent=self)
            return None
        record_id = int(tree.selection()[0])
        return next((row for row in self.rows[table] if row["id"] == record_id), None)

    def add(self, table):
        schema = self._schema(table)
        dialog = ReferenceDialog(
            self, self.db, table, schema["fields"], None,
            "Новая запись: {}".format(schema["title"]))
        self.wait_window(dialog)
        if dialog.result:
            self.refresh(table)

    def edit(self, table):
        if self.user["role"] != "specialist":
            return
        record = self._selected(table)
        if record is None:
            return
        schema = self._schema(table)
        dialog = ReferenceDialog(
            self, self.db, table, schema["fields"], record,
            "Изменение записи: {}".format(schema["title"]))
        self.wait_window(dialog)
        if dialog.result:
            self.refresh(table)
