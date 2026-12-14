"""Главное окно: боковое меню и сменные разделы."""
import tkinter as tk
from tkinter import ttk

from config import COLORS, ROLE_LABELS, today_ru

NAV_ITEMS = [
    ("assessments", "Оценки"),
    ("runways", "ВПП"),
    ("references", "Справочники"),
    ("reports", "Отчёты"),
]
SCREEN_TITLES = {
    "assessments": "Оценки риска гидропланирования",
    "runways": "ВПП и статусы",
    "references": "Справочники",
    "reports": "Отчёты за период",
}


class MainWindow(ttk.Frame):
    """Основное окно приложения с боковым меню."""

    def __init__(self, parent, db, user, on_logout):
        super().__init__(parent, style="Page.TFrame")
        self.db = db
        self.user = user
        self.on_logout = on_logout
        self.current_frame = None
        self.current_key = "assessments"
        self.nav_buttons = {}

        self.pack(fill="both", expand=True)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self._build_sidebar()
        self._build_content()
        self.show_screen("assessments")

    def _build_sidebar(self):
        sidebar = tk.Frame(self, bg=COLORS["sidebar"], width=240)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_rowconfigure(2, weight=1)
        sidebar.grid_columnconfigure(0, weight=1)

        brand = tk.Frame(sidebar, bg=COLORS["sidebar"])
        brand.grid(row=0, column=0, sticky="ew", pady=(26, 20), padx=20)
        tk.Label(brand, text="АЭРОДРОМНАЯ СЛУЖБА", bg=COLORS["sidebar"], fg="#8FC3CC",
                 font=("Segoe UI", 9, "bold"), anchor="w").pack(fill="x")
        tk.Label(brand, text="АРМ специалиста", bg=COLORS["sidebar"], fg="white",
                 font=("Segoe UI", 14, "bold"), anchor="w").pack(fill="x", pady=(4, 0))
        tk.Label(brand, text="Оценка риска гидропланирования",
                 bg=COLORS["sidebar"], fg="#C3D3E2", font=("Segoe UI", 9),
                 anchor="w", justify="left", wraplength=195).pack(fill="x", pady=(2, 0))

        nav = tk.Frame(sidebar, bg=COLORS["sidebar"])
        nav.grid(row=1, column=0, sticky="ew")
        for key, title in NAV_ITEMS:
            button = tk.Button(
                nav, text=title, bg=COLORS["sidebar"], fg="#C9D4E3",
                activebackground=COLORS["sidebar_hover"], activeforeground="white",
                bd=0, relief="flat", anchor="w", padx=22, pady=12,
                font=("Segoe UI", 10), cursor="hand2", highlightthickness=0,
                command=lambda name=key: self.show_screen(name),
            )
            button.pack(fill="x")
            button.bind("<Enter>", lambda _event, b=button: self._hover_nav(b, True))
            button.bind("<Leave>", lambda _event, b=button: self._hover_nav(b, False))
            self.nav_buttons[key] = button

        bottom = tk.Frame(sidebar, bg=COLORS["sidebar"])
        bottom.grid(row=3, column=0, sticky="ew", padx=18, pady=18)
        tk.Frame(bottom, bg="#33527A", height=1).pack(fill="x", pady=(0, 12))
        tk.Label(bottom, text=self.user["full_name"], bg=COLORS["sidebar"], fg="white",
                 font=("Segoe UI", 10, "bold"), anchor="w", wraplength=200,
                 justify="left").pack(fill="x")
        tk.Label(bottom, text=ROLE_LABELS.get(self.user["role"], self.user["role"]),
                 bg=COLORS["sidebar"], fg="#8FA2B8", font=("Segoe UI", 9),
                 anchor="w").pack(fill="x", pady=(2, 10))
        tk.Button(bottom, text="Выход", bg="#2A4468", fg="#E6EDF5", activebackground="#3A5A82",
                  activeforeground="white", bd=0, relief="flat", padx=12, pady=8,
                  font=("Segoe UI", 9), cursor="hand2",
                  command=self.on_logout).pack(fill="x")

    def _build_content(self):
        content = ttk.Frame(self, style="Page.TFrame")
        content.grid(row=0, column=1, sticky="nsew")
        content.grid_rowconfigure(1, weight=1)
        content.grid_columnconfigure(0, weight=1)

        topbar = tk.Frame(content, bg=COLORS["card"],
                          highlightbackground=COLORS["border"], highlightthickness=0)
        topbar.grid(row=0, column=0, sticky="ew")
        inner = tk.Frame(topbar, bg=COLORS["card"])
        inner.pack(fill="x", padx=24, pady=14)
        self.title_var = tk.StringVar(value="Оценки")
        tk.Label(inner, textvariable=self.title_var, bg=COLORS["card"], fg=COLORS["text"],
                 font=("Segoe UI", 17, "bold"), anchor="w").pack(side="left")
        tk.Label(inner, text=today_ru(), bg=COLORS["card"], fg=COLORS["muted"],
                 font=("Segoe UI", 9)).pack(side="right")
        if self.user["role"] == "head":
            tk.Label(inner, text="Режим просмотра", bg="#FFF4E0", fg=COLORS["warning"],
                     font=("Segoe UI", 9, "bold"), padx=10, pady=3).pack(
                side="right", padx=(0, 14))
        tk.Frame(content, bg=COLORS["border"], height=1).grid(row=0, column=0, sticky="sew")

        self.body = ttk.Frame(content, style="Page.TFrame")
        self.body.grid(row=1, column=0, sticky="nsew", padx=22, pady=18)

    def _hover_nav(self, button, entering):
        key = next((name for name, item in self.nav_buttons.items() if item is button), None)
        if key == self.current_key:
            return
        button.configure(bg=COLORS["sidebar_hover"] if entering else COLORS["sidebar"])

    def show_screen(self, key):
        """Открывает раздел по ключу."""
        if key not in SCREEN_TITLES:
            key = "assessments"
        if self.current_frame is not None:
            self.current_frame.destroy()
            self.current_frame = None
        self.current_key = key
        for name, button in self.nav_buttons.items():
            if name == key:
                button.configure(bg=COLORS["accent"], fg="white")
            else:
                button.configure(bg=COLORS["sidebar"], fg="#C9D4E3")
        self.title_var.set(SCREEN_TITLES[key])

        if key == "assessments":
            from gui.assessments_frame import AssessmentsFrame
            frame = AssessmentsFrame(self.body, self.db, self.user)
        elif key == "runways":
            from gui.runways_frame import RunwaysFrame
            frame = RunwaysFrame(self.body, self.db, self.user)
        elif key == "references":
            from gui.reference_frame import ReferenceFrame
            frame = ReferenceFrame(self.body, self.db, self.user)
        else:
            from gui.reports_frame import ReportsFrame
            frame = ReportsFrame(self.body, self.db, self.user)
        self.current_frame = frame
        frame.pack(fill="both", expand=True)
