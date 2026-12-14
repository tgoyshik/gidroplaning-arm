"""Проверка двенадцати обязательных SQL-запросов слоя доступа к данным.

Каждый запрос выполняется на временной базе tests/test_queries.db и должен
возвращать непустой список словарей. Для query_08 и query_09 дополнительно
проверяется откат транзакции и неизменность числа оценок.
Запуск из каталога project: python tests/test_queries.py
"""
import os
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from database.db_manager import DatabaseManager  # noqa: E402

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
TEST_DB_PATH = os.path.join(TESTS_DIR, 'test_queries.db')


class TestQueries(unittest.TestCase):
    """По одному тесту на каждый обязательный запрос."""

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

    def _assessment_count(self):
        return self.db.connect().execute(
            'SELECT COUNT(*) FROM assessments'
        ).fetchone()[0]

    def _assert_rows(self, rows):
        """Проверяет, что результат запроса непуст и состоит из словарей."""
        self.assertIsInstance(rows, list)
        self.assertGreater(len(rows), 0, 'Запрос должен вернуть хотя бы одну строку')
        for row in rows:
            self.assertIsInstance(row, dict)
        return rows

    def test_query_01_assessments_by_period(self):
        """Запрос 1: оценки за период с фильтром по уровню, результат непуст."""
        rows = self._assert_rows(self.db.query_01(
            date_from='2026-10-01', date_to='2026-12-31', level_id=3))
        for row in rows:
            self.assertEqual(row['risk_level_id'], 3)
            self.assertTrue('2026-10-01' <= row['assessed_at'][:10] <= '2026-12-31')

    def test_query_02_score_range(self):
        """Запрос 2: оценки с баллом в диапазоне 25-100, границы соблюдены."""
        rows = self._assert_rows(self.db.query_02(25, 100))
        for row in rows:
            self.assertGreaterEqual(row['total_score'], 25)
            self.assertLessEqual(row['total_score'], 100)
        scores = [row['total_score'] for row in rows]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_query_03_assessment_card(self):
        """Запрос 3: карточка последней оценки из соединения семи таблиц."""
        rows = self._assert_rows(self.db.query_03())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['assessment_id'], 50)

    def test_query_04_runways_without_high_risk(self):
        """Запрос 4: NOT EXISTS по ВПП без высоких и критических оценок."""
        rows = self._assert_rows(self.db.query_04())
        runway_codes = {row['runway_code'] for row in rows}
        self.assertIn('07/25', runway_codes)
        for row in rows:
            self.assertIn('length_m', row)

    def test_query_05_group_by_levels(self):
        """Запрос 5: количество и доля оценок по уровням риска."""
        rows = self._assert_rows(self.db.query_05())
        self.assertEqual(len(rows), 4)
        total = sum(row['assessment_count'] for row in rows)
        self.assertEqual(total, 45)
        share = round(sum(row['share_percent'] for row in rows), 1)
        self.assertAlmostEqual(share, 100.0, delta=0.5)

    def test_query_06_having_high_risk_runways(self):
        """Запрос 6: HAVING по ВПП с числом опасных оценок не меньше трёх."""
        rows = self._assert_rows(self.db.query_06())
        for row in rows:
            self.assertGreaterEqual(row['high_count'], 3)

    def test_query_07_cte_average_deviation(self):
        """Запрос 7: CTE со средним баллом по ВПП и отклонением от общего среднего."""
        rows = self._assert_rows(self.db.query_07())
        self.assertGreater(len(rows), 0)
        for row in rows:
            self.assertAlmostEqual(
                row['avg_score'] - row['overall_avg'], row['deviation'], delta=0.05)

    def test_query_08_insert_rollback(self):
        """Запрос 8: INSERT оценки откатывается, число оценок не меняется."""
        before = self._assessment_count()
        rows = self._assert_rows(self.db.query_08())
        after = self._assessment_count()
        self.assertEqual(before, after)
        self.assertEqual(before, 50)
        self.assertIn('Транзакция отменена', rows[0]['note'])
        self.assertIsNotNone(rows[0]['id'])
        inserted = self.db.connect().execute(
            'SELECT COUNT(*) FROM assessments WHERE id = ?', (rows[0]['id'],)
        ).fetchone()[0]
        self.assertEqual(inserted, 0, 'Вставленная строка не должна остаться в базе')

    def test_query_09_confirm_rollback(self):
        """Запрос 9: подтверждение и запись статуса откатываются, число оценок не меняется."""
        before = self._assessment_count()
        rows = self._assert_rows(self.db.query_09())
        after = self._assessment_count()
        self.assertEqual(before, after)
        self.assertEqual(before, 50)
        self.assertIn('Транзакция отменена', rows[0]['note'])
        assessment_id = rows[0]['assessment_id']
        status = self.db.connect().execute(
            'SELECT status FROM assessments WHERE id = ?', (assessment_id,)
        ).fetchone()[0]
        self.assertEqual(status, 'draft', 'Откат должен вернуть черновик в исходное состояние')
        self.assertNotEqual(rows[0]['new_status'], None)

    def test_query_10_report_summary(self):
        """Запрос 10: сводка оценок риска за период."""
        rows = self._assert_rows(self.db.query_10('2026-10-01', '2026-12-31'))
        self.assertEqual(len(rows), 4)
        self.assertEqual(sum(row['count'] for row in rows), 45)

    def test_query_11_report_by_runway(self):
        """Запрос 11: риск по ВПП и типам воздушных судов."""
        rows = self._assert_rows(self.db.query_11('2026-10-01', '2026-12-31'))
        for row in rows:
            self.assertGreaterEqual(row['count'], 1)
            self.assertGreaterEqual(row['max_score'], row['avg_score'])

    def test_query_12_report_high_risk(self):
        """Запрос 12: оценки высокого риска и главный фактор."""
        rows = self._assert_rows(self.db.query_12('2026-10-01', '2026-12-31'))
        for row in rows:
            self.assertIn(row['level_code'], ('high', 'critical'))
            self.assertNotEqual(row['main_factor'], '')


if __name__ == '__main__':
    unittest.main(verbosity=2)
