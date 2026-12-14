"""Общие настройки АРМ оценки риска гидропланирования на ВПП."""
from datetime import date, datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "database" / "airport.db"
EXPORT_DIR = BASE_DIR / "exports"

APP_TITLE = "АРМ оценки риска гидропланирования на ВПП"
WINDOW_WIDTH = 1440
WINDOW_HEIGHT = 900

COLORS = {
    "bg": "#F4F6F9",
    "card": "#FFFFFF",
    "sidebar": "#1F3A5F",
    "sidebar_hover": "#2A4A75",
    "accent": "#1F7A8C",
    "accent_dark": "#176170",
    "danger": "#B03A2E",
    "warning": "#B7791F",
    "success": "#2E7D32",
    "text": "#1F2D3D",
    "muted": "#5B6B7C",
    "border": "#D8E0EA",
    "table_head": "#E8EEF5",
    "table_alt": "#F7F9FC",
}

ROLE_LABELS = {
    "specialist": "Специалист аэродромной службы",
    "head": "Руководитель службы",
}

ASSESSMENT_STATUS_LABELS = {
    "draft": "Черновик",
    "confirmed": "Подтверждена",
    "cancelled": "Отменена",
}

DECISION_LABELS = {
    "допущено": "Допущено",
    "ограничено": "Ограничено",
    "запрещено": "Запрещено",
}

LEVEL_TAGS = {
    "low": ("#EAF5EA", "#2E7D32"),
    "medium": ("#FFF7DF", "#8A6100"),
    "high": ("#FDEFE1", "#B45309"),
    "critical": ("#FBE9E7", "#B03A2E"),
}

MONTHS_RU = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]


def today_ru():
    """Текущая дата в виде, принятом в интерфейсе."""
    now = datetime.now()
    return "Сегодня: {} {} {}".format(now.day, MONTHS_RU[now.month - 1], now.year)


def format_date_ru(value, with_time=False):
    """Приводит дату из базы к виду ДД.ММ.ГГГГ или ДД.ММ.ГГГГ ЧЧ:ММ."""
    if value is None or value == "":
        return ""
    if isinstance(value, (date, datetime)):
        moment = value
    else:
        text = str(value).strip()
        moment = None
        for pattern in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                moment = datetime.strptime(text, pattern)
                break
            except ValueError:
                continue
        if moment is None:
            return text
    if with_time:
        return moment.strftime("%d.%m.%Y %H:%M")
    return moment.strftime("%d.%m.%Y")
