"""Точка входа АРМ оценки риска гидропланирования на ВПП."""
import argparse
import ctypes
import sys
import tkinter as tk

from config import APP_TITLE, WINDOW_HEIGHT, WINDOW_WIDTH
from database.db_manager import DatabaseManager
from gui.login_window import LoginWindow
from gui.main_window import MainWindow
from gui.styles import apply_styles, center_window

SCREENS = ("assessments", "runways", "references", "reports")


class Application:
    """Управляет окнами входа и главного окна."""

    def __init__(self, root, demo=False, screen=None):
        self.root = root
        self.root.title(APP_TITLE)
        apply_styles(root)
        self.db = DatabaseManager()
        self.db.init_db()
        self.user = None
        self.login_window = None
        self.main_window = None
        self.start_screen = screen
        self.root.withdraw()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        if demo:
            if not self.login("specialist", "12345"):
                raise RuntimeError("Не удалось выполнить демонстрационный вход.")
        else:
            self.show_login()

    def show_login(self):
        if self.main_window is not None:
            self.main_window.destroy()
            self.main_window = None
        self.user = None
        if self.login_window is not None:
            self.login_window.destroy()
        self.login_window = LoginWindow(self.root, self.login, self.close)
        self.login_window.lift()

    def login(self, login, password, screen=None):
        user = self.db.authenticate(login, password)
        if not user:
            return False
        self.user = user
        if self.login_window is not None:
            self.login_window.destroy()
            self.login_window = None
        self.root.deiconify()
        self.root.minsize(1280, 800)
        center_window(self.root, WINDOW_WIDTH, WINDOW_HEIGHT)
        self.main_window = MainWindow(self.root, self.db, user, self.logout)
        self.main_window.show_screen(screen or self.start_screen or "assessments")
        self.root.lift()
        return True

    def logout(self):
        if self.main_window is not None:
            self.main_window.destroy()
            self.main_window = None
        self.user = None
        self.root.withdraw()
        self.show_login()

    def close(self):
        self.db.close()
        self.root.destroy()


def create_app(demo=False, screen=None):
    """Создаёт приложение и возвращает объект Application."""
    _set_dpi_awareness()
    root = tk.Tk()
    return Application(root, demo=demo, screen=screen)


def _set_dpi_awareness():
    """Включает масштабирование интерфейса для экранов с высоким DPI."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description=APP_TITLE)
    parser.add_argument("--demo", action="store_true",
                        help="вход под учётной записью specialist без окна авторизации")
    parser.add_argument("--screen", choices=SCREENS,
                        help="раздел, открываемый после входа")
    arguments = parser.parse_args()

    if sys.platform == "win32":
        _set_dpi_awareness()
    app = create_app(demo=arguments.demo, screen=arguments.screen)
    app.root.mainloop()


if __name__ == "__main__":
    main()
