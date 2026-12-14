"""Автоматизированные тестовые случаи (15) для АРМ оценки риска гидропланирования.

Тесты работают на временной базе tests/test_airport.db. Демонстрационная
база project/database/airport.db не открывается и не изменяется.
Запуск из каталога project: python tests/test_cases.py
"""
import os
import sqlite3
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from database.db_manager import DatabaseManager  # noqa: E402
from gui.export import export_to_csv, export_to_excel  # noqa: E402

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
TEST_DB_PATH = os.path.join(TESTS_DIR, 'test_airport.db')
SPECIALIST_ID = 1
HEAD_ID = 2
DATE_FROM = '2026-10-01'
DATE_TO = '2026-12-31'


class TestCases(unittest.TestCase):
    """Пятнадцать тестовых случаев по требованиям технического задания."""

    def setUp(self):
        """Создаёт временную базу с демонстрационными данными."""
        self._remove_db_files()
        self.db = DatabaseManager(TEST_DB_PATH)
        self.db.init_db(force=True)

    def tearDown(self):
        """Закрывает соединение и удаляет временные файлы базы."""
        self.db.close()
        self._remove_db_files()

    @staticmethod
    def _remove_db_files():
        for suffix in ('', '-wal', '-shm'):
            path = TEST_DB_PATH + suffix
            if os.path.exists(path):
                os.remove(path)

    # ------------------------------------------------------------------
    # Вспомогательные методы
    # ------------------------------------------------------------------
    def _surface_id(self, runway_id, observed_day):
        """Идентификатор состояния покрытия ВПП для указанной даты замера."""
        row = self.db.connect().execute(
            'SELECT sc.id FROM surface_conditions sc '
            'JOIN weather_observations w ON w.id = sc.observation_id '
            'WHERE sc.runway_id = ? AND date(w.observed_at) = date(?)',
            (runway_id, observed_day),
        ).fetchone()
        self.assertIsNotNone(row, 'Не найдено состояние покрытия для подготовки теста')
        return row[0]

    def _assessment_count(self):
        return self.db.connect().execute(
            'SELECT COUNT(*) FROM assessments'
        ).fetchone()[0]

    def _runway_status(self, runway_id):
        rows = [row for row in self.db.list_runways() if row['runway_id'] == runway_id]
        self.assertEqual(len(rows), 1, 'ВПП должна присутствовать в справочнике')
        return rows[0]['status']

    def _new_observation(self, moment='2026-12-20 10:00:00'):
        """Добавляет метеонаблюдение для проверки ограничений поверхностей."""
        cursor = self.db.connect().execute(
            'INSERT INTO weather_observations (observed_at, air_temp_c, dew_point_c, '
            'wind_direction_deg, wind_speed_ms, crosswind_ms, visibility_m, '
            'precipitation_type, precipitation_intensity, observer_name) '
            "VALUES (?, 5.0, 3.0, 240, 5.0, 3.0, 5000, 'нет', 'нет', 'Тестовое наблюдение')",
            (moment,),
        )
        return cursor.lastrowid

    def _insert_surface(self, observation_id, runway_id, depth_mm, friction):
        """Прямая вставка состояния покрытия в обход слоя доступа."""
        self.db.connect().execute(
            'INSERT INTO surface_conditions (observation_id, runway_id, measured_at, '
            'deposit_type, depth_mm, friction_coefficient, coverage_percent, surface_temp_c) '
            "VALUES (?, ?, '2026-12-20 10:00:00', 'вода', ?, ?, 50, 5.0)",
            (observation_id, runway_id, depth_mm, friction),
        )

    # ------------------------------------------------------------------
    # 15 тестовых случаев
    # ------------------------------------------------------------------
    def test_01_specialist_login_success(self):
        """Вход specialist/12345 выполняется, роль specialist, хеш не возвращается."""
        user = self.db.authenticate('specialist', '12345')
        self.assertIsNotNone(user)
        self.assertEqual(user['login'], 'specialist')
        self.assertEqual(user['role'], 'specialist')
        self.assertEqual(user['is_active'], 1)
        self.assertNotIn('password_hash', user)

    def test_02_wrong_password_rejected(self):
        """Неверный пароль specialist отклоняется, пользователь не возвращается."""
        self.assertIsNone(self.db.authenticate('specialist', 'wrong'))
        self.assertIsNone(self.db.authenticate('specialist', ''))

    def test_03_head_cannot_create_assessment(self):
        """Роль head не может создавать оценки: ValueError, число оценок не меняется."""
        surface_id = self._surface_id(1, '2026-10-12')
        with self.assertRaises(ValueError) as context:
            self.db.create_assessment(1, 1, surface_id, HEAD_ID)
        self.assertIn('специалисту', str(context.exception))
        self.assertEqual(self._assessment_count(), 50)

    def test_04_create_low_risk_assessment(self):
        """Сухое покрытие даёт итог 0, низкий уровень, допуск и пять баллов факторов."""
        surface_id = self._surface_id(1, '2026-12-10')
        risk = self.db.calculate_risk(1, 3, surface_id)
        self.assertEqual(risk['total_score'], 0)
        self.assertEqual(risk['risk_level_name'], 'низкий')
        self.assertEqual(risk['decision'], 'допущено')

        created = self.db.create_assessment(1, 3, surface_id, SPECIALIST_ID)
        card = self.db.get_assessment(created['id'])
        self.assertEqual(card['status'], 'draft')
        self.assertEqual(card['total_score'], 0)
        self.assertEqual(card['level_name'], 'низкий')
        self.assertEqual(card['decision'], 'допущено')
        self.assertEqual(len(card['scores']), 5)
        self.assertEqual(sum(item['score'] for item in card['scores']), 0)
        self.assertIsNone(card['level_reason'])

    def test_05_negative_depth_insert_rejected(self):
        """Прямая вставка слоя -5 мм нарушает CHECK и вызывает sqlite3.IntegrityError."""
        observation_id = self._new_observation()
        with self.assertRaises(sqlite3.IntegrityError) as context:
            self._insert_surface(observation_id, 1, -5.0, 0.5)
        self.assertIn('CHECK', str(context.exception))
        count = self.db.connect().execute(
            'SELECT COUNT(*) FROM surface_conditions WHERE observation_id = ?',
            (observation_id,),
        ).fetchone()[0]
        self.assertEqual(count, 0, 'Запись с отрицательной глубиной не должна сохраняться')

    def test_06_friction_above_one_insert_rejected(self):
        """Коэффициент сцепления 1,2 нарушает CHECK и вызывает sqlite3.IntegrityError."""
        observation_id = self._new_observation()
        with self.assertRaises(sqlite3.IntegrityError) as context:
            self._insert_surface(observation_id, 1, 2.0, 1.2)
        self.assertIn('CHECK', str(context.exception))
        count = self.db.connect().execute(
            'SELECT COUNT(*) FROM surface_conditions WHERE observation_id = ?',
            (observation_id,),
        ).fetchone()[0]
        self.assertEqual(count, 0, 'Запись с недопустимым сцеплением не должна сохраняться')

    def test_07_short_runway_rejected(self):
        """ВПП 07/25 длиной 1800 м короче минимума Boeing 737-800: ValueError."""
        surface_id = self._surface_id(4, '2026-10-18')
        with self.assertRaises(ValueError) as context:
            self.db.create_assessment(4, 1, surface_id, SPECIALIST_ID)
        self.assertIn('Длина ВПП', str(context.exception))
        self.assertEqual(self._assessment_count(), 50)

    def test_08_closed_runway_rejected(self):
        """Оценка для закрытой ВПП 01/19 отклоняется с ValueError."""
        surface_id = self._surface_id(2, '2026-12-12')
        self.assertEqual(self._runway_status(2), 'закрыта')
        with self.assertRaises(ValueError) as context:
            self.db.create_assessment(2, 1, surface_id, SPECIALIST_ID)
        self.assertIn('закрыта', str(context.exception))
        self.assertEqual(self._assessment_count(), 50)

    def test_09_critical_speed_and_speed_score(self):
        """ВПП 1, Boeing 737-800, замер 12.10.2026: Vкр 242,0, превышение 8,0, балл 10."""
        surface_id = self._surface_id(1, '2026-10-12')
        risk = self.db.calculate_risk(1, 1, surface_id)
        self.assertEqual(risk['critical_speed'], 242.0)
        self.assertEqual(risk['excess'], 8.0)
        scores = {item['code']: item['score'] for item in risk['scores']}
        self.assertEqual(scores['speed'], 10)
        self.assertEqual(risk['total_score'], 50)

    def test_10_critical_risk_and_forbidden_decision(self):
        """ВПП 2, Boeing 777-300ER, замер 18.10.2026: итог >= 75, критический, запрет."""
        surface_id = self._surface_id(2, '2026-10-18')
        risk = self.db.calculate_risk(2, 2, surface_id)
        self.assertGreaterEqual(risk['total_score'], 75)
        self.assertEqual(risk['risk_level_name'], 'критический')
        self.assertEqual(risk['decision'], 'запрещено')
        self.assertEqual(risk['total_score'], 90)

    def test_11_confirm_high_risk_changes_runway_status(self):
        """Подтверждение высокого риска: status confirmed, ВПП ограничена, журнал открыт."""
        surface_id = self._surface_id(3, '2026-10-18')
        self.assertEqual(self._runway_status(3), 'открыта')
        created = self.db.create_assessment(3, 4, surface_id, SPECIALIST_ID)
        card = self.db.get_assessment(created['id'])
        self.assertEqual(card['level_name'], 'высокий')
        self.assertEqual(card['total_score'], 64)

        self.db.confirm_assessment(created['id'], SPECIALIST_ID)
        card = self.db.get_assessment(created['id'])
        self.assertEqual(card['status'], 'confirmed')
        self.assertIsNotNone(card['confirmed_at'])
        status = self._runway_status(3)
        self.assertIn(status, ('ограничена', 'закрыта'))
        self.assertEqual(status, 'ограничена')

        current = self.db.get_status_log(runway_id=3, limit=1)[0]
        self.assertEqual(current['is_open'], 1)
        self.assertEqual(current['status'], 'ограничена')
        self.assertEqual(current['assessment_id'], created['id'])

    def test_12_repeated_confirmation_rejected(self):
        """Повторное подтверждение уже подтверждённой оценки вызывает ValueError."""
        surface_id = self._surface_id(3, '2026-10-18')
        created = self.db.create_assessment(3, 4, surface_id, SPECIALIST_ID)
        self.db.confirm_assessment(created['id'], SPECIALIST_ID)
        with self.assertRaises(ValueError) as context:
            self.db.confirm_assessment(created['id'], SPECIALIST_ID)
        self.assertIn('уже подтверждена', str(context.exception))
        card = self.db.get_assessment(created['id'])
        self.assertEqual(card['status'], 'confirmed')
        open_rows = self.db.get_status_log(runway_id=3, limit=10)
        self.assertEqual(sum(1 for row in open_rows if row['is_open'] == 1), 1)

    def test_13_cancel_confirmed_assessment_restores_status(self):
        """Отмена подтверждённой оценки требует причину и возвращает статус ВПП."""
        surface_id = self._surface_id(3, '2026-10-18')
        created = self.db.create_assessment(3, 4, surface_id, SPECIALIST_ID)
        self.db.confirm_assessment(created['id'], SPECIALIST_ID)
        self.assertEqual(self._runway_status(3), 'ограничена')

        with self.assertRaises(ValueError):
            self.db.cancel_assessment(created['id'], 'мало', SPECIALIST_ID)
        self.assertEqual(self.db.get_assessment(created['id'])['status'], 'confirmed')

        reason = 'Ошибочно выбран тип воздушного судна'
        self.db.cancel_assessment(created['id'], reason, SPECIALIST_ID)
        card = self.db.get_assessment(created['id'])
        self.assertEqual(card['status'], 'cancelled')
        self.assertEqual(card['cancel_reason'], reason)
        self.assertEqual(self._runway_status(3), 'открыта')

        current = self.db.get_status_log(runway_id=3, limit=1)[0]
        self.assertEqual(current['status'], 'открыта')
        self.assertEqual(current['is_open'], 1)

    def test_14_reports_for_period(self):
        """Три отчёта за период непусты, сумма count по уровням равна неотменённым оценкам."""
        summary = self.db.report_summary(DATE_FROM, DATE_TO)
        by_runway = self.db.report_by_runway(DATE_FROM, DATE_TO)
        high_risk = self.db.report_high_risk(DATE_FROM, DATE_TO)
        self.assertGreater(len(summary), 0)
        self.assertGreater(len(by_runway), 0)
        self.assertGreater(len(high_risk), 0)

        non_cancelled = self.db.connect().execute(
            "SELECT COUNT(*) FROM assessments WHERE status <> 'cancelled' "
            'AND date(assessed_at) BETWEEN date(?) AND date(?)',
            (DATE_FROM, DATE_TO),
        ).fetchone()[0]
        self.assertEqual(sum(row['count'] for row in summary), non_cancelled)
        self.assertEqual(non_cancelled, 45)
        self.assertEqual(len(summary), 4)

        level_codes = {row['level_code'] for row in summary}
        self.assertEqual(level_codes, {'low', 'medium', 'high', 'critical'})
        for row in high_risk:
            self.assertIn(row['level_code'], ('high', 'critical'))

    def test_15_export_and_reset(self):
        """Excel и CSV создаются и непусты, reset_db восстанавливает базу без нарушений FK."""
        summary = self.db.report_summary(DATE_FROM, DATE_TO)
        headers = ['Уровень риска', 'Количество', 'Доля, %']
        rows = [[row['level_name'], row['count'], row['share_percent']] for row in summary]
        period = '01.10.2026 - 31.12.2026'
        created_files = []
        try:
            excel_path = export_to_excel('Сводка оценок риска за период', headers, rows, period)
            created_files.append(excel_path)
            csv_path = export_to_csv('Сводка оценок риска за период', headers, rows, period)
            created_files.append(csv_path)
            self.assertEqual(excel_path.suffix, '.xlsx')
            self.assertEqual(csv_path.suffix, '.csv')
            for path in created_files:
                self.assertTrue(os.path.exists(path), 'Файл экспорта должен существовать')
                self.assertGreater(os.path.getsize(path), 0, 'Файл экспорта должен быть непустым')
        finally:
            for path in created_files:
                if os.path.exists(path):
                    os.remove(path)

        self.db.reset_db()
        connection = self.db.connect()
        self.assertEqual(
            connection.execute('SELECT COUNT(*) FROM assessments').fetchone()[0], 50
        )
        self.assertEqual(
            connection.execute('SELECT COUNT(*) FROM assessment_scores').fetchone()[0], 250
        )
        self.assertEqual(len(connection.execute('PRAGMA foreign_key_check').fetchall()), 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
