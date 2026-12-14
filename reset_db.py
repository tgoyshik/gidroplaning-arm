"""Восстановление демонстрационной базы данных."""
from database.db_manager import DatabaseManager


def main():
    db = DatabaseManager()
    print("Восстановление базы данных airport.db...")
    db.reset_db()
    stats = db.get_dashboard_stats()
    print("Пользователей: {}".format(len(db.list_reference("users"))))
    print("Оценок: {}".format(stats["assessments_total"]))
    print("Подтверждено: {}".format(stats["confirmed_total"]))
    print("Черновиков: {}".format(stats["draft_total"]))
    print("Отменено: {}".format(stats["cancelled_total"]))
    violations = db.connect().execute("PRAGMA foreign_key_check").fetchall()
    print("Нарушений внешних ключей: {}".format(len(violations)))
    db.close()
    print("База данных восстановлена.")


if __name__ == "__main__":
    main()
