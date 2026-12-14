"""Выгрузка отчётов в Excel и CSV.

Модуль не зависит от Tkinter: функция export_rows может вызываться из тестов
и служебных скриптов без создания окна приложения.
"""
import csv
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from config import EXPORT_DIR


def _unique_path(extension):
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = EXPORT_DIR / "report_{}.{}".format(stamp, extension)
    counter = 1
    while path.exists():
        path = EXPORT_DIR / "report_{}_{}.{}".format(stamp, counter, extension)
        counter += 1
    return path


def _write_excel(path, headers, rows, title, period=""):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Отчёт"

    last_column = get_column_letter(max(len(headers), 1))
    sheet.merge_cells("A1:{}1".format(last_column))
    cell = sheet["A1"]
    cell.value = title
    cell.font = Font(name="Calibri", size=14, bold=True)
    cell.alignment = Alignment(horizontal="center", vertical="center")
    sheet.row_dimensions[1].height = 28

    if period:
        sheet.merge_cells("A2:{}2".format(last_column))
        period_cell = sheet["A2"]
        period_cell.value = period
        period_cell.font = Font(name="Calibri", size=11, italic=True)
        period_cell.alignment = Alignment(horizontal="center")
        header_row = 4
    else:
        header_row = 3

    header_fill = PatternFill("solid", fgColor="1F7A8C")
    thin = Side(style="thin", color="C7D2DE")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for column, header in enumerate(headers, start=1):
        cell = sheet.cell(row=header_row, column=column, value=header)
        cell.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border

    for row_index, row in enumerate(rows, start=header_row + 1):
        for column, value in enumerate(row, start=1):
            cell = sheet.cell(row=row_index, column=column, value=value)
            cell.font = Font(name="Calibri", size=11)
            cell.border = border
            cell.alignment = Alignment(vertical="center", wrap_text=isinstance(value, str))

    for column, header in enumerate(headers, start=1):
        width = len(str(header)) + 4
        for row in rows:
            if column <= len(row):
                width = max(width, len(str(row[column - 1])) + 3)
        sheet.column_dimensions[get_column_letter(column)].width = min(width, 45)

    sheet.freeze_panes = sheet.cell(row=header_row + 1, column=1)
    workbook.save(path)


def _write_csv(path, headers, rows, title, period=""):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow([title])
        if period:
            writer.writerow([period])
        writer.writerow([])
        writer.writerow(headers)
        for row in rows:
            writer.writerow(row)


def export_rows(path, headers, rows, title, period=""):
    """Сохраняет таблицу в xlsx или csv по расширению и возвращает путь."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    suffix = target.suffix.lower()
    if suffix == ".xlsx":
        _write_excel(target, headers, rows, title, period)
    elif suffix == ".csv":
        _write_csv(target, headers, rows, title, period)
    else:
        raise ValueError("Формат файла должен быть xlsx или csv")
    return target


def export_to_excel(title, headers, rows, period=""):
    """Сохраняет отчёт в xlsx в папку exports и возвращает путь к файлу."""
    return export_rows(_unique_path("xlsx"), headers, rows, title, period)


def export_to_csv(title, headers, rows, period=""):
    """Сохраняет отчёт в CSV utf-8-sig в папку exports и возвращает путь."""
    return export_rows(_unique_path("csv"), headers, rows, title, period)
