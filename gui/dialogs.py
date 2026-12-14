"""Диалоговые окна приложения."""
import tkinter as tk
from tkinter import messagebox, ttk

from config import (
    ASSESSMENT_STATUS_LABELS,
    COLORS,
    DECISION_LABELS,
    format_date_ru,
)
from database.db_manager import decimal_text
from gui.styles import (
    FONT_BOLD,
    FONT_SMALL,
    make_tree,
    prepare_dialog,
)

STATUS_COLORS = {
    "draft": ("#E8EEF5", COLORS["muted"]),
    "confirmed": ("#E8F5E9", COLORS["success"]),
    "cancelled": ("#FBE9E7", COLORS["danger"]),
}


def _error(parent, text):
    messagebox.showerror("Ошибка", text, parent=parent)


def _grab(window):
    try:
        window.update_idletasks()
        window.grab_set()
    except tk.TclError:
        pass


def _read_only_text(parent, height):
    widget = tk.Text(parent, height=height, bg="white", fg=COLORS["text"],
                     relief="solid", bd=1, highlightthickness=1,
                     highlightbackground=COLORS["border"], font=("Segoe UI", 10),
                     wrap="word", padx=10, pady=8)
    widget.configure(state="disabled")
    return widget


def _fill_text(widget, text):
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", text)
    widget.configure(state="disabled")


class AssessmentDialog(tk.Toplevel):
    """Создание новой оценки риска."""

    def __init__(self, parent, db, user):
        super().__init__(parent)
        prepare_dialog(self, parent, 880, 740, "Новая оценка риска")
        self.db = db
        self.user = user
        self.result = None
        self.surfaces = []
        self.runways = [
            row for row in db.list_runways()
            if row["is_active"] == 1 and row["status"] != "закрыта"
        ]
        self.aircraft = [
            row for row in db.list_reference("aircraft_types") if row["is_active"] == 1
        ]
        self._build()
        _grab(self)

    def _build(self):
        outer = tk.Frame(self, bg=COLORS["bg"])
        outer.pack(fill="both", expand=True, padx=24, pady=20)

        form = ttk.Frame(outer)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)
        form.columnconfigure(3, weight=1)

        ttk.Label(form, text="ВПП").grid(row=0, column=0, sticky="w", pady=6)
        self.runway_box = ttk.Combobox(form, state="readonly", width=38)
        self.runway_box.grid(row=0, column=1, sticky="w", pady=6, padx=(10, 24))
        self.runway_box["values"] = [
            "ВПП {}, {} м, статус {}".format(
                row["runway_code"], row["length_m"], row["status"])
            for row in self.runways
        ]
        self.runway_box.bind("<<ComboboxSelected>>", self._on_runway_change)

        ttk.Label(form, text="Тип воздушного судна").grid(row=0, column=2, sticky="w", pady=6)
        self.aircraft_box = ttk.Combobox(form, state="readonly", width=34)
        self.aircraft_box.grid(row=0, column=3, sticky="w", pady=6, padx=(10, 0))
        self.aircraft_box["values"] = [
            "{} {}".format(row["icao_code"], row["name"]) for row in self.aircraft
        ]
        self.aircraft_box.bind("<<ComboboxSelected>>", lambda _event: self._calculate())

        ttk.Label(form, text="Состояние покрытия").grid(row=1, column=0, sticky="w", pady=6)
        self.surface_box = ttk.Combobox(form, state="readonly", width=74)
        self.surface_box.grid(row=1, column=1, columnspan=3, sticky="we", pady=6, padx=(10, 0))
        self.surface_box.bind("<<ComboboxSelected>>", self._on_surface_change)

        self.surface_hint = tk.StringVar(value="Выберите ВПП, затем состояние покрытия.")
        ttk.Label(outer, textvariable=self.surface_hint, style="Hint.TLabel",
                  wraplength=810, justify="left").pack(fill="x", pady=(2, 8))

        ttk.Label(outer, text="Комментарий").pack(anchor="w")
        self.comment_text = tk.Text(outer, height=3, bg="white", fg=COLORS["text"],
                                    relief="solid", bd=1, highlightthickness=1,
                                    highlightbackground=COLORS["border"], wrap="word",
                                    padx=8, pady=6)
        self.comment_text.pack(fill="x", pady=(2, 10))

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(0, 10))
        ttk.Button(buttons, text="Рассчитать", style="Accent.TButton",
                   command=self.calculate).pack(side="left")
        self.save_button = ttk.Button(buttons, text="Сохранить", style="Secondary.TButton",
                                      command=self.save, state="disabled")
        self.save_button.pack(side="left", padx=8)
        ttk.Button(buttons, text="Отмена", style="Secondary.TButton",
                   command=self.destroy).pack(side="right")

        self.output = _read_only_text(outer, 16)
        self.output.pack(fill="both", expand=True)
        _fill_text(self.output, "Результат расчёта появится после нажатия кнопки «Рассчитать».")

        if self.runways:
            self.runway_box.current(0)
        if self.aircraft:
            self.aircraft_box.current(0)
        if self.runways:
            self._on_runway_change()

    def _selection(self):
        if not self.runways or self.runway_box.current() < 0:
            raise ValueError("Выберите ВПП")
        runway = self.runways[self.runway_box.current()]
        if not self.aircraft or self.aircraft_box.current() < 0:
            raise ValueError("Выберите тип воздушного судна")
        aircraft = self.aircraft[self.aircraft_box.current()]
        if not self.surfaces or self.surface_box.current() < 0:
            raise ValueError("Для выбранной ВПП нет состояний покрытия")
        surface = self.surfaces[self.surface_box.current()]
        return runway, aircraft, surface

    def _on_runway_change(self, _event=None):
        if not self.runways or self.runway_box.current() < 0:
            self.surfaces = []
        else:
            runway = self.runways[self.runway_box.current()]
            self.surfaces = self.db.get_surface_options(runway["runway_id"])
        self.surface_box["values"] = [row["label"] for row in self.surfaces]
        if self.surfaces:
            self.surface_box.current(0)
            self.surface_hint.set(self.surfaces[0]["label"])
            self.save_button.configure(state="normal")
        else:
            self.surface_box.set("")
            self.surface_hint.set(
                "Для выбранной ВПП нет состояний покрытия. Сохранение заблокировано.")
            self.save_button.configure(state="disabled")
        _fill_text(self.output, "Результат расчёта появится после нажатия кнопки «Рассчитать».")
        self._calculate()

    def _on_surface_change(self, _event=None):
        if self.surfaces and self.surface_box.current() >= 0:
            self.surface_hint.set(self.surfaces[self.surface_box.current()]["label"])
        self._calculate()

    def calculate(self):
        self._calculate(show_errors=True)

    def _calculate(self, show_errors=False):
        try:
            runway, aircraft, surface = self._selection()
            risk = self.db.calculate_risk(
                runway["runway_id"], aircraft["id"], surface["id"])
        except ValueError as error:
            if show_errors:
                _error(self, str(error))
            return
        lines = [
            "Критическая скорость: {} км/ч".format(decimal_text(risk["critical_speed"])),
            "Посадочная скорость: {} км/ч".format(risk["landing_speed_kmh"]),
            "Превышение критической скорости: {} км/ч".format(decimal_text(risk["excess"])),
            "",
            "Баллы по факторам:",
        ]
        for item in risk["scores"]:
            lines.append("  {}: {} из {}".format(
                item["name"], item["score"], item["max_score"]))
        lines.extend([
            "",
            "Итоговый балл: {}".format(risk["total_score"]),
            "Уровень риска: {}".format(risk["risk_level_name"]),
            "Решение: {}".format(risk["decision"]),
            "Диапазон уровня: {} - {} баллов".format(
                risk["level_min_score"], risk["level_max_score"]),
            "Причина повышения уровня: {}".format(risk["level_reason"] or "нет"),
        ])
        _fill_text(self.output, "\n".join(lines))
        self.save_button.configure(state="normal")

    def save(self):
        try:
            runway, aircraft, surface = self._selection()
        except ValueError as error:
            _error(self, str(error))
            return
        comment = self.comment_text.get("1.0", "end").strip()
        try:
            result = self.db.create_assessment(
                runway["runway_id"], aircraft["id"], surface["id"],
                self.user["id"], comment)
        except ValueError as error:
            _error(self, str(error))
            return
        self.result = result
        messagebox.showinfo(
            "Оценка создана",
            "Создана оценка {}.".format(result["assessment_number"]),
            parent=self)
        self.destroy()


class AssessmentCardDialog(tk.Toplevel):
    """Карточка оценки с расшифровкой данных и баллов."""

    def __init__(self, parent, db, user, assessment_id, on_change=None):
        super().__init__(parent)
        prepare_dialog(self, parent, 880, 820, "Карточка оценки")
        self.db = db
        self.user = user
        self.assessment_id = assessment_id
        self.on_change = on_change
        self._build()
        _grab(self)

    def _build(self):
        for child in self.winfo_children():
            child.destroy()
        data = self.db.get_assessment(self.assessment_id)
        if data is None:
            _error(self, "Оценка не найдена")
            self.destroy()
            return
        self.data = data
        self.title("Оценка {}".format(data["assessment_number"]))

        outer = tk.Frame(self, bg=COLORS["bg"])
        outer.pack(fill="both", expand=True, padx=22, pady=18)

        header = tk.Frame(outer, bg=COLORS["card"], highlightbackground=COLORS["border"],
                          highlightthickness=1)
        header.pack(fill="x", pady=(0, 12))
        left = tk.Frame(header, bg=COLORS["card"])
        left.pack(side="left", padx=16, pady=12)
        tk.Label(left, text="Оценка {}".format(data["assessment_number"]),
                 bg=COLORS["card"], fg=COLORS["text"],
                 font=("Segoe UI", 15, "bold"), anchor="w").pack(anchor="w")
        tk.Label(left, text="Дата оценки: {}".format(
            format_date_ru(data["assessed_at"], True)), bg=COLORS["card"],
            fg=COLORS["muted"], font=FONT_SMALL, anchor="w").pack(anchor="w", pady=(2, 0))
        status_bg, status_fg = STATUS_COLORS.get(data["status"], ("#E8EEF5", COLORS["muted"]))
        tk.Label(header, text=ASSESSMENT_STATUS_LABELS.get(data["status"], data["status"]),
                 bg=status_bg, fg=status_fg, font=("Segoe UI", 9, "bold"),
                 padx=12, pady=4).pack(side="right", padx=16)

        columns = ttk.Frame(outer)
        columns.pack(fill="x")
        columns.columnconfigure(0, weight=1)
        columns.columnconfigure(1, weight=1)

        left_frame = ttk.Labelframe(columns, text="ВПП и воздушное судно")
        left_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self._info_grid(left_frame, [
            ("ВПП", "{} ({})".format(data["runway_code"], data["runway_name"])),
            ("Длина ВПП", "{} м".format(data["runway_length_m"])),
            ("Тип ВС", "{} {}".format(data["aircraft_icao"], data["aircraft_name"])),
            ("Категория", data["aircraft_category"]),
            ("Посадочная скорость", "{} км/ч".format(data["landing_speed_kmh"])),
            ("Специалист", data["specialist_name"]),
        ])

        right_frame = ttk.Labelframe(columns, text="Погода и состояние покрытия")
        right_frame.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        precipitation = "нет" if data["precipitation_type"] == "нет" else "{} {}".format(
            data["precipitation_type"], data["precipitation_intensity"])
        self._info_grid(right_frame, [
            ("Наблюдение", format_date_ru(data["observed_at"], True)),
            ("Температура воздуха и точки росы", "{} / {} °C".format(
                decimal_text(data["air_temp_c"]), decimal_text(data["dew_point_c"]))),
            ("Ветер", "{}°, {} м/с".format(
                data["wind_direction_deg"], decimal_text(data["wind_speed_ms"]))),
            ("Боковой ветер", "{} м/с".format(decimal_text(data["crosswind_ms"]))),
            ("Видимость", "{} м".format(data["visibility_m"])),
            ("Осадки", precipitation),
            ("Вид отложений", "{} {} мм".format(
                data["deposit_type"], decimal_text(data["depth_mm"]))),
            ("Коэффициент сцепления", decimal_text(data["friction_coefficient"], 2)),
            ("Покрытие ВПП", "{} %".format(data["coverage_percent"])),
            ("Температура покрытия", "{} °C".format(decimal_text(data["surface_temp_c"]))),
        ])

        calc = ttk.Labelframe(outer, text="Расчёт и решение")
        calc.pack(fill="x", pady=(12, 8))
        calc.columnconfigure(1, weight=1)
        calc.columnconfigure(3, weight=1)
        tk.Label(calc, text="Итоговый балл", bg=COLORS["bg"], fg=COLORS["muted"],
                 font=FONT_SMALL, anchor="w").grid(row=0, column=0, sticky="w", padx=12, pady=4)
        tk.Label(calc, text=str(data["total_score"]), bg=COLORS["bg"], fg=COLORS["text"],
                 font=FONT_BOLD, anchor="w").grid(row=0, column=1, sticky="w", padx=6)
        tk.Label(calc, text="Уровень риска", bg=COLORS["bg"], fg=COLORS["muted"],
                 font=FONT_SMALL, anchor="w").grid(row=0, column=2, sticky="w", padx=12)
        tk.Label(calc, text=data["level_name"], bg=COLORS["bg"], fg=data["level_color"],
                 font=FONT_BOLD, anchor="w").grid(row=0, column=3, sticky="w", padx=6)
        tk.Label(calc, text="Решение", bg=COLORS["bg"], fg=COLORS["muted"],
                 font=FONT_SMALL, anchor="w").grid(row=1, column=0, sticky="w", padx=12, pady=4)
        tk.Label(calc, text=DECISION_LABELS.get(data["decision"], data["decision"]),
                 bg=COLORS["bg"], fg=COLORS["text"], font=FONT_BOLD, anchor="w").grid(
            row=1, column=1, sticky="w", padx=6)
        tk.Label(calc, text="Причина повышения", bg=COLORS["bg"], fg=COLORS["muted"],
                 font=FONT_SMALL, anchor="w").grid(row=1, column=2, sticky="w", padx=12)
        tk.Label(calc, text=data["level_reason"] or "нет", bg=COLORS["bg"],
                 fg=COLORS["text"], font=FONT_SMALL, anchor="w", justify="left",
                 wraplength=430).grid(row=1, column=3, sticky="w", padx=6)
        tk.Label(calc, text="Комментарий", bg=COLORS["bg"], fg=COLORS["muted"],
                 font=FONT_SMALL, anchor="w").grid(row=2, column=0, sticky="w",
                                                   padx=12, pady=(4, 8))
        tk.Label(calc, text=data["comment"] or "нет", bg=COLORS["bg"], fg=COLORS["text"],
                 font=FONT_SMALL, anchor="w", justify="left", wraplength=660).grid(
            row=2, column=1, columnspan=3, sticky="w", padx=6, pady=(4, 8))

        scores_frame = ttk.Labelframe(outer, text="Баллы по факторам")
        scores_frame.pack(fill="both", expand=True)
        container, self.scores_tree = make_tree(
            scores_frame, ("factor", "score", "max"),
            ("Фактор", "Балл", "Максимум"), (440, 80, 100), height=5)
        container.pack(fill="both", expand=True, padx=8, pady=8)
        for item in data["scores"]:
            self.scores_tree.insert("", "end", values=(
                item["name"], item["score"], item["max_score"]))

        extra = []
        if data["confirmed_at"]:
            extra.append("Подтверждена: {}".format(
                format_date_ru(data["confirmed_at"], True)))
        if data["cancel_reason"]:
            extra.append("Причина отмены: {}".format(data["cancel_reason"]))
        if extra:
            tk.Label(outer, text="; ".join(extra), bg=COLORS["bg"], fg=COLORS["muted"],
                     font=FONT_SMALL, anchor="w", justify="left",
                     wraplength=820).pack(fill="x", pady=(8, 0))

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(10, 0))
        if self.user["role"] == "specialist" and data["status"] == "draft":
            ttk.Button(buttons, text="Подтвердить", style="Accent.TButton",
                       command=self.confirm).pack(side="left")
        if self.user["role"] == "specialist" and data["status"] != "cancelled":
            ttk.Button(buttons, text="Отменить", style="Danger.TButton",
                       command=self.cancel).pack(side="left", padx=8)
        ttk.Button(buttons, text="Закрыть", style="Secondary.TButton",
                   command=self.destroy).pack(side="right")

    @staticmethod
    def _info_grid(parent, rows):
        body = tk.Frame(parent, bg=COLORS["bg"])
        body.pack(fill="both", expand=True, padx=8, pady=6)
        body.columnconfigure(1, weight=1)
        for index, (title, value) in enumerate(rows):
            tk.Label(body, text=title, bg=COLORS["bg"], fg=COLORS["muted"],
                     font=FONT_SMALL, anchor="w").grid(
                row=index, column=0, sticky="nw", padx=(0, 10), pady=2)
            tk.Label(body, text=str(value), bg=COLORS["bg"], fg=COLORS["text"],
                     font=FONT_SMALL, anchor="w", justify="left", wraplength=380).grid(
                row=index, column=1, sticky="nw", pady=2)

    def confirm(self):
        number = self.data["assessment_number"]
        if not messagebox.askyesno(
                "Подтверждение", "Подтвердить оценку {}?".format(number), parent=self):
            return
        try:
            self.db.confirm_assessment(self.assessment_id, self.user["id"])
        except ValueError as error:
            _error(self, str(error))
            return
        messagebox.showinfo("Оценка подтверждена",
                            "Оценка {} подтверждена.".format(number), parent=self)
        if self.on_change is not None:
            self.on_change()
        self._build()

    def cancel(self):
        dialog = CancelDialog(self, self.data["assessment_number"])
        self.wait_window(dialog)
        if not dialog.result:
            return
        try:
            self.db.cancel_assessment(self.assessment_id, dialog.result, self.user["id"])
        except ValueError as error:
            _error(self, str(error))
            return
        messagebox.showinfo("Оценка отменена",
                            "Оценка {} отменена.".format(self.data["assessment_number"]),
                            parent=self)
        if self.on_change is not None:
            self.on_change()
        self._build()


class CancelDialog(tk.Toplevel):
    """Причина отмены оценки."""

    def __init__(self, parent, assessment_number):
        super().__init__(parent)
        prepare_dialog(self, parent, 540, 340, "Отмена оценки")
        self.result = None

        outer = tk.Frame(self, bg=COLORS["bg"])
        outer.pack(fill="both", expand=True, padx=24, pady=20)
        tk.Label(outer, text="Отмена оценки {}".format(assessment_number),
                 bg=COLORS["bg"], fg=COLORS["text"],
                 font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
        tk.Label(outer, text="Укажите причину отмены, не короче 5 символов.",
                 bg=COLORS["bg"], fg=COLORS["muted"], font=FONT_SMALL,
                 anchor="w").pack(fill="x", pady=(4, 10))
        self.reason_text = tk.Text(outer, height=4, bg="white", fg=COLORS["text"],
                                   relief="solid", bd=1, highlightthickness=1,
                                   highlightbackground=COLORS["border"], wrap="word",
                                   padx=8, pady=6)
        self.reason_text.pack(fill="x")
        self.error_var = tk.StringVar(value="")
        tk.Label(outer, textvariable=self.error_var, bg=COLORS["bg"],
                 fg=COLORS["danger"], font=FONT_SMALL, anchor="w").pack(
            fill="x", pady=(4, 0))

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(12, 0))
        ttk.Button(buttons, text="Отменить оценку", style="Danger.TButton",
                   command=self.submit).pack(side="left")
        ttk.Button(buttons, text="Закрыть", style="Secondary.TButton",
                   command=self.destroy).pack(side="right")
        self.reason_text.focus_set()
        _grab(self)

    def submit(self):
        reason = self.reason_text.get("1.0", "end").strip()
        if len(reason) < 5:
            self.error_var.set("Причина должна содержать не меньше 5 символов.")
            return
        if not messagebox.askyesno(
                "Подтверждение", "Отменить оценку? Действие будет записано в историю.",
                parent=self):
            return
        self.result = reason
        self.destroy()


class StatusDialog(tk.Toplevel):
    """Изменение статуса ВПП."""

    def __init__(self, parent, db, user, runway):
        super().__init__(parent)
        prepare_dialog(self, parent, 560, 380, "Изменение статуса ВПП")
        self.db = db
        self.user = user
        self.runway = runway
        self.result = False

        outer = tk.Frame(self, bg=COLORS["bg"])
        outer.pack(fill="both", expand=True, padx=24, pady=20)
        tk.Label(outer, text="ВПП {}".format(runway["runway_code"]),
                 bg=COLORS["bg"], fg=COLORS["text"],
                 font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
        tk.Label(outer, text="Текущий статус: {}".format(runway["status"]),
                 bg=COLORS["bg"], fg=COLORS["muted"], font=FONT_SMALL,
                 anchor="w").pack(fill="x", pady=(2, 12))

        form = ttk.Frame(outer)
        form.pack(fill="x")
        ttk.Label(form, text="Новый статус").grid(row=0, column=0, sticky="w", pady=4)
        self.status_box = ttk.Combobox(
            form, state="readonly", width=24, values=("открыта", "ограничена", "закрыта"))
        self.status_box.grid(row=0, column=1, sticky="w", padx=(12, 0), pady=4)
        current = runway["status"] if runway["status"] in (
            "открыта", "ограничена", "закрыта") else "открыта"
        self.status_box.set(current)

        ttk.Label(form, text="Причина").grid(row=1, column=0, sticky="nw", pady=(10, 4))
        self.reason_text = tk.Text(form, height=4, width=46, bg="white", fg=COLORS["text"],
                                   relief="solid", bd=1, highlightthickness=1,
                                   highlightbackground=COLORS["border"], wrap="word",
                                   padx=8, pady=6)
        self.reason_text.grid(row=1, column=1, sticky="we", padx=(12, 0), pady=(10, 4))
        form.columnconfigure(1, weight=1)

        self.error_var = tk.StringVar(value="")
        tk.Label(outer, textvariable=self.error_var, bg=COLORS["bg"],
                 fg=COLORS["danger"], font=FONT_SMALL, anchor="w").pack(
            fill="x", pady=(4, 0))

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="Сохранить", style="Accent.TButton",
                   command=self.save).pack(side="left")
        ttk.Button(buttons, text="Отмена", style="Secondary.TButton",
                   command=self.destroy).pack(side="right")
        self.reason_text.focus_set()
        _grab(self)

    def save(self):
        status = self.status_box.get().strip()
        reason = self.reason_text.get("1.0", "end").strip()
        if not status:
            self.error_var.set("Выберите статус ВПП.")
            return
        if len(reason) < 3:
            self.error_var.set("Причина должна содержать не меньше 3 символов.")
            return
        try:
            self.db.change_runway_status(
                self.runway["runway_id"], status, reason, self.user["id"])
        except ValueError as error:
            _error(self, str(error))
            return
        self.result = True
        messagebox.showinfo(
            "Статус изменён",
            "ВПП {} переведена в статус {}.".format(self.runway["runway_code"], status),
            parent=self)
        self.destroy()


class ReferenceDialog(tk.Toplevel):
    """Универсальная форма записи справочника."""

    def __init__(self, parent, db, table, fields, record=None, title="Запись справочника"):
        super().__init__(parent)
        height = 210 + 38 * len(fields)
        prepare_dialog(self, parent, 580, min(height, 720), title)
        self.db = db
        self.table = table
        self.fields = fields
        self.record = record or {}
        self.result = False
        self.vars = {}

        outer = tk.Frame(self, bg=COLORS["bg"])
        outer.pack(fill="both", expand=True, padx=24, pady=20)
        tk.Label(outer, text=title, bg=COLORS["bg"], fg=COLORS["text"],
                 font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x", pady=(0, 12))

        form = ttk.Frame(outer)
        form.pack(fill="both", expand=True)
        form.columnconfigure(1, weight=1)
        for index, field in enumerate(fields):
            ttk.Label(form, text=field["label"]).grid(
                row=index, column=0, sticky="w", pady=4, padx=(0, 12))
            value = self.record.get(field["key"], "")
            if field["type"] == "bool":
                var = tk.IntVar(value=int(value) if value in (0, 1) else 0)
                ttk.Checkbutton(form, variable=var, text="Активна").grid(
                    row=index, column=1, sticky="w", pady=4)
            elif field["type"] == "choice":
                var = tk.StringVar(value=str(value) if value != "" else field["choices"][0])
                ttk.Combobox(form, textvariable=var, state="readonly",
                             values=field["choices"]).grid(
                    row=index, column=1, sticky="we", pady=4)
            else:
                var = tk.StringVar(value="" if value is None else str(value))
                ttk.Entry(form, textvariable=var).grid(
                    row=index, column=1, sticky="we", pady=4)
            self.vars[field["key"]] = (field, var)

        self.error_var = tk.StringVar(value="")
        tk.Label(outer, textvariable=self.error_var, bg=COLORS["bg"],
                 fg=COLORS["danger"], font=FONT_SMALL, anchor="w").pack(
            fill="x", pady=(6, 0))

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Сохранить", style="Accent.TButton",
                   command=self.save).pack(side="left")
        ttk.Button(buttons, text="Отмена", style="Secondary.TButton",
                   command=self.destroy).pack(side="right")
        _grab(self)

    def _collect(self):
        data = {}
        for key, (field, var) in self.vars.items():
            if field["type"] == "bool":
                data[key] = int(var.get())
                continue
            text = str(var.get()).strip()
            if field["type"] == "int":
                if text == "":
                    raise ValueError("Поле «{}» обязательно".format(field["label"]))
                try:
                    data[key] = int(text)
                except ValueError:
                    raise ValueError(
                        "Поле «{}» должно быть целым числом".format(field["label"])) from None
            elif field["type"] == "float":
                if text == "":
                    raise ValueError("Поле «{}» обязательно".format(field["label"]))
                try:
                    data[key] = float(text.replace(",", "."))
                except ValueError:
                    raise ValueError(
                        "Поле «{}» должно быть числом".format(field["label"])) from None
            else:
                data[key] = text
        return data

    def save(self):
        try:
            data = self._collect()
            record_id = self.record.get("id")
            self.db.save_reference(self.table, data, record_id)
        except ValueError as error:
            self.error_var.set(str(error))
            return
        self.result = True
        messagebox.showinfo("Справочник", "Запись сохранена.", parent=self)
        self.destroy()

