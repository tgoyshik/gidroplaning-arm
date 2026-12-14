"""Единая светлая тема и общие элементы интерфейса."""
import tkinter as tk
from tkinter import ttk

from config import COLORS

FONT = ("Segoe UI", 10)
FONT_BOLD = ("Segoe UI", 10, "bold")
FONT_SMALL = ("Segoe UI", 9)
FONT_TITLE = ("Segoe UI", 18, "bold")
FONT_SECTION = ("Segoe UI", 11, "bold")
FONT_CARD = ("Segoe UI", 24, "bold")


def apply_styles(root):
    """Настраивает ttk-стили приложения."""
    root.configure(bg=COLORS["bg"])
    root.option_add("*Font", FONT)
    root.option_add("*TCombobox*Listbox.font", FONT)

    style = ttk.Style(root)
    style.theme_use("clam")

    style.configure(".", font=FONT, background=COLORS["bg"], foreground=COLORS["text"])
    style.configure("TFrame", background=COLORS["bg"])
    style.configure("Page.TFrame", background=COLORS["bg"])
    style.configure("Card.TFrame", background=COLORS["card"])
    style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["text"])
    style.configure("Card.TLabel", background=COLORS["card"], foreground=COLORS["text"])
    style.configure("Muted.TLabel", background=COLORS["bg"], foreground=COLORS["muted"])
    style.configure("CardMuted.TLabel", background=COLORS["card"], foreground=COLORS["muted"])
    style.configure("Section.TLabel", background=COLORS["bg"], foreground=COLORS["text"],
                    font=FONT_SECTION)
    style.configure("Title.TLabel", background=COLORS["bg"], foreground=COLORS["text"],
                    font=FONT_TITLE)
    style.configure("Hint.TLabel", background=COLORS["bg"], foreground=COLORS["muted"],
                    font=FONT_SMALL)
    style.configure("Error.TLabel", background=COLORS["bg"], foreground=COLORS["danger"],
                    font=FONT_SMALL)

    style.configure("TButton", padding=(12, 7), font=FONT)
    style.configure("Accent.TButton", background=COLORS["accent"], foreground="white",
                    borderwidth=0, focusthickness=0, padding=(14, 8))
    style.map("Accent.TButton",
              background=[("active", COLORS["accent_dark"]), ("disabled", "#A8C6CB")],
              foreground=[("disabled", "#F2F7F8")])
    style.configure("Secondary.TButton", background="#E8EEF5", foreground=COLORS["text"],
                    borderwidth=0, focusthickness=0, padding=(12, 8))
    style.map("Secondary.TButton", background=[("active", "#D8E2EC")],
              foreground=[("disabled", "#98A5B3")])
    style.configure("Danger.TButton", background=COLORS["danger"], foreground="white",
                    borderwidth=0, focusthickness=0, padding=(12, 8))
    style.map("Danger.TButton", background=[("active", "#943025"), ("disabled", "#DCB3AF")],
              foreground=[("disabled", "#FBF3F2")])

    style.configure("TEntry", padding=6, fieldbackground="white")
    style.configure("TCombobox", padding=4)
    style.configure("TSpinbox", padding=4)

    style.configure("Treeview", background="white", fieldbackground="white",
                    foreground=COLORS["text"], rowheight=30, font=FONT, borderwidth=0)
    style.configure("Treeview.Heading", background=COLORS["table_head"],
                    foreground=COLORS["text"], font=FONT_BOLD, padding=(6, 6), relief="flat")
    style.map("Treeview.Heading", background=[("active", "#DCE4F0")])
    style.map("Treeview", background=[("selected", "#D7E8EC")],
              foreground=[("selected", COLORS["text"])])

    style.configure("TNotebook", background=COLORS["bg"], borderwidth=0,
                    tabmargins=(0, 0, 0, 0))
    style.configure("TNotebook.Tab", background="#E8EEF5", foreground=COLORS["text"],
                    padding=(18, 8), font=FONT)
    style.map("TNotebook.Tab", background=[("selected", COLORS["card"])],
              foreground=[("selected", COLORS["accent"])])

    style.configure("TLabelframe", background=COLORS["bg"], borderwidth=1,
                    relief="solid", bordercolor=COLORS["border"])
    style.configure("TLabelframe.Label", background=COLORS["bg"], font=FONT_BOLD)
    style.configure("TSeparator", background=COLORS["border"])
    style.configure("Vertical.TScrollbar", background="#C9D3DF", troughcolor=COLORS["bg"])


def stat_card(parent, title):
    """Карточка статистики: возвращает рамку и метку значения."""
    frame = tk.Frame(parent, bg=COLORS["card"], highlightbackground=COLORS["border"],
                     highlightthickness=1, bd=0)
    tk.Label(frame, text=title, bg=COLORS["card"], fg=COLORS["muted"],
             font=FONT_SMALL, anchor="w").pack(fill="x", padx=16, pady=(12, 0))
    value = tk.Label(frame, text="0", bg=COLORS["card"], fg=COLORS["accent"],
                     font=FONT_CARD, anchor="w")
    value.pack(fill="x", padx=16, pady=(0, 10))
    return frame, value


def make_tree(parent, columns, headings, widths, height=10, anchor="w"):
    """Treeview с вертикальной прокруткой, размещённый через grid."""
    container = ttk.Frame(parent)
    tree = ttk.Treeview(container, columns=columns, show="headings", height=height)
    for column, heading, width in zip(columns, headings, widths):
        tree.heading(column, text=heading, anchor="w")
        tree.column(column, width=width, minwidth=50, anchor=anchor, stretch=True)
    tree.grid(row=0, column=0, sticky="nsew")
    scrollbar = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)
    scrollbar.grid(row=0, column=1, sticky="ns")
    container.rowconfigure(0, weight=1)
    container.columnconfigure(0, weight=1)
    return container, tree


def center_window(window, width, height, parent=None):
    """Размещает окно по центру экрана или родительского окна."""
    window.update_idletasks()
    if parent is not None and parent.winfo_exists() and parent.winfo_viewable():
        x = parent.winfo_rootx() + max((parent.winfo_width() - width) // 2, 0)
        y = parent.winfo_rooty() + max((parent.winfo_height() - height) // 2, 0)
    else:
        x = (window.winfo_screenwidth() - width) // 2
        y = (window.winfo_screenheight() - height) // 2
    window.geometry("{}x{}+{}+{}".format(width, height, max(x, 0), max(y, 0)))


def prepare_dialog(window, parent, width, height, title=None):
    """Общие настройки модального окна."""
    if title:
        window.title(title)
    window.configure(bg=COLORS["bg"])
    window.resizable(False, False)
    if parent is not None:
        window.transient(parent.winfo_toplevel())
    center_window(window, width, height, parent)
    window.protocol("WM_DELETE_WINDOW", window.destroy)
