"""Окно входа в систему."""
import tkinter as tk
from tkinter import ttk

from config import APP_TITLE, COLORS
from gui.styles import FONT_BOLD, FONT_SMALL, center_window


class LoginWindow(tk.Toplevel):
    """Отдельное окно авторизации."""

    def __init__(self, parent, on_login, on_cancel=None):
        super().__init__(parent)
        self.on_login = on_login
        self.on_cancel = on_cancel
        self.title(APP_TITLE)
        self.configure(bg=COLORS["card"])
        self.resizable(False, False)
        center_window(self, 460, 420)
        if on_cancel is not None:
            self.protocol("WM_DELETE_WINDOW", on_cancel)

        header = tk.Frame(self, bg=COLORS["sidebar"], height=96)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="АЭРОДРОМНАЯ СЛУЖБА", bg=COLORS["sidebar"], fg="#8FC3CC",
                 font=("Segoe UI", 9, "bold"), anchor="w").pack(
            fill="x", padx=36, pady=(20, 2))
        tk.Label(header, text="АРМ оценки риска", bg=COLORS["sidebar"], fg="white",
                 font=("Segoe UI", 17, "bold"), anchor="w").pack(fill="x", padx=36)
        tk.Label(header, text="Гидропланирование на ВПП", bg=COLORS["sidebar"], fg="#C3D3E2",
                 font=FONT_SMALL, anchor="w").pack(fill="x", padx=36, pady=(2, 0))

        body = tk.Frame(self, bg=COLORS["card"])
        body.pack(fill="both", expand=True, padx=36, pady=16)
        tk.Label(body, text="Вход в систему", bg=COLORS["card"], fg=COLORS["text"],
                 font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")

        tk.Label(body, text="Логин", bg=COLORS["card"], fg=COLORS["text"],
                 font=FONT_BOLD, anchor="w").pack(fill="x", pady=(12, 2))
        self.login_var = tk.StringVar(value="specialist")
        login_entry = ttk.Entry(body, textvariable=self.login_var)
        login_entry.pack(fill="x", ipady=3)

        tk.Label(body, text="Пароль", bg=COLORS["card"], fg=COLORS["text"],
                 font=FONT_BOLD, anchor="w").pack(fill="x", pady=(12, 2))
        self.password_var = tk.StringVar(value="")
        password_entry = ttk.Entry(body, textvariable=self.password_var, show="*")
        password_entry.pack(fill="x", ipady=3)

        self.error_var = tk.StringVar(value="")
        tk.Label(body, textvariable=self.error_var, bg=COLORS["card"], fg=COLORS["danger"],
                 font=FONT_SMALL, anchor="w").pack(fill="x", pady=(6, 0))

        ttk.Button(body, text="Войти", style="Accent.TButton",
                   command=self.submit).pack(fill="x", pady=(8, 12))

        tk.Label(body, text="Демонстрационные учётные записи:", bg=COLORS["card"],
                 fg=COLORS["muted"], font=FONT_SMALL).pack()
        tk.Label(body, text="specialist / 12345, head / 12345", bg=COLORS["card"],
                 fg=COLORS["muted"], font=FONT_SMALL).pack()

        login_entry.bind("<Return>", lambda _event: self.submit())
        password_entry.bind("<Return>", lambda _event: self.submit())
        password_entry.focus_set()

    def submit(self):
        login = self.login_var.get().strip()
        password = self.password_var.get()
        if not login or not password:
            self.error_var.set("Введите логин и пароль.")
            return
        if not self.on_login(login, password):
            self.error_var.set("Неверный логин или пароль.")
            self.password_var.set("")
            self.focus_set()
