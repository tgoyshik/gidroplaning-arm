"""Слой доступа к данным АРМ специалиста по оценке риска гидропланирования.

Модуль использует только стандартную библиотеку Python и SQLite 3.
Все SQL-запросы параметризованные. Операции изменения выполняются
в транзакции BEGIN IMMEDIATE с фиксацией или откатом.
"""
import hashlib
import math
import os
import sqlite3
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'airport.db')
SCHEMA_PATH = os.path.join(BASE_DIR, 'schema.sql')
SEED_PATH = os.path.join(BASE_DIR, 'seed_data.sql')

STATUS_OPEN = 'открыта'
STATUS_LIMITED = 'ограничена'
STATUS_CLOSED = 'закрыта'
RUNWAY_STATUSES = (STATUS_OPEN, STATUS_LIMITED, STATUS_CLOSED)
DECISIONS = ('допущено', 'ограничено', 'запрещено')
ASSESSMENT_STATUSES = ('draft', 'confirmed', 'cancelled')
WRITE_TABLES = ('runways', 'aircraft_types', 'risk_levels', 'risk_factors')

REFERENCE_QUERIES = {
    'users': 'SELECT id, login, full_name, role, is_active FROM users ORDER BY id',
    'runways': 'SELECT * FROM runways ORDER BY code',
    'aircraft_types': 'SELECT * FROM aircraft_types ORDER BY icao_code',
    'risk_levels': 'SELECT * FROM risk_levels ORDER BY min_score',
    'risk_factors': 'SELECT * FROM risk_factors ORDER BY id',
}

INTEGER_FIELDS = {
    'length_m', 'width_m', 'magnetic_course', 'elevation_m', 'is_active',
    'landing_speed_kmh', 'min_runway_length_m', 'min_score', 'max_score',
}


def hash_password(password):
    """Возвращает хеш SHA-256 для пароля."""
    return hashlib.sha256(str(password).encode('utf-8')).hexdigest()


def now_text():
    """Текущее время в формате хранения дат."""
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def decimal_text(value, digits=1):
    """Число с запятой в качестве десятичного разделителя."""
    return f"{float(value):.{digits}f}".replace('.', ',')


def format_moment(value):
    """Дата и время из базы в вид, принятый в интерфейсе."""
    if not value:
        return ''
    text = str(value)
    if len(text) < 16:
        return text
    return f"{text[8:10]}.{text[5:7]}.{text[0:4]} {text[11:16]}"


class DatabaseManager:
    """Единая точка доступа к базе данных приложения."""

    def __init__(self, db_path=None):
        self.db_path = db_path or DB_PATH
        self.conn = None

    # ------------------------------------------------------------------
    # Подключение и инициализация
    # ------------------------------------------------------------------
    def connect(self):
        """Открывает соединение, включает внешние ключи и row_factory."""
        if self.conn is not None:
            return self.conn
        folder = os.path.dirname(self.db_path)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path, timeout=10, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute('PRAGMA foreign_keys = ON')
        self.conn.execute('PRAGMA busy_timeout = 5000')
        return self.conn

    def close(self):
        """Закрывает соединение."""
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def init_db(self, force=False):
        """Создаёт схему и загружает демонстрационные данные, если база пуста."""
        if force:
            return self.reset_db()
        conn = self.connect()
        with open(SCHEMA_PATH, 'r', encoding='utf-8') as handle:
            schema = handle.read()
        conn.executescript(schema)
        count = conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]
        if count == 0:
            with open(SEED_PATH, 'r', encoding='utf-8') as handle:
                seed = handle.read()
            try:
                conn.executescript(seed)
            except sqlite3.Error:
                if conn.in_transaction:
                    conn.execute('ROLLBACK')
                raise
        return None

    def reset_db(self):
        """Удаляет файл базы и создаёт базу заново с демонстрационными данными."""
        self.close()
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
        self.init_db()
        return None

    # ------------------------------------------------------------------
    # Внутренние помощники
    # ------------------------------------------------------------------
    def _connection(self):
        return self.conn if self.conn is not None else self.connect()

    def _rows(self, sql, params=()):
        cursor = self._connection().execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]

    def _row(self, sql, params=()):
        cursor = self._connection().execute(sql, params)
        row = cursor.fetchone()
        return dict(row) if row is not None else None

    def _period(self, column, date_from, date_to):
        parts = []
        params = []
        if date_from:
            parts.append(f'date({column}) >= date(?)')
            params.append(date_from)
        if date_to:
            parts.append(f'date({column}) <= date(?)')
            params.append(date_to)
        return (' AND '.join(parts) if parts else '1 = 1'), params

    @staticmethod
    def _db_error_text(error):
        text = str(error)
        if 'UNIQUE' in text:
            return 'Запись с таким кодом или номером уже существует'
        if 'FOREIGN KEY' in text:
            return 'Ссылка на несуществующую запись'
        if 'CHECK' in text:
            return 'Нарушено ограничение допустимых значений'
        return text

    # ------------------------------------------------------------------
    # Пользователи
    # ------------------------------------------------------------------
    def authenticate(self, login, password):
        """Проверяет логин и пароль. Возвращает данные пользователя или None."""
        row = self._row(
            'SELECT id, login, password_hash, full_name, role, is_active '
            'FROM users WHERE login = ?',
            (login,),
        )
        if row is None or row['is_active'] != 1:
            return None
        if row['password_hash'] != hash_password(password):
            return None
        return {
            'id': row['id'],
            'login': row['login'],
            'full_name': row['full_name'],
            'role': row['role'],
            'is_active': row['is_active'],
        }

    def _require_specialist(self, user_id):
        row = self._row('SELECT id, role, is_active FROM users WHERE id = ?', (user_id,))
        if row is None:
            raise ValueError('Пользователь не найден')
        if row['is_active'] != 1:
            raise ValueError('Пользователь заблокирован')
        if row['role'] != 'specialist':
            raise ValueError('Изменение данных доступно только специалисту аэродромной службы')

    # ------------------------------------------------------------------
    # Сводная статистика
    # ------------------------------------------------------------------
    def get_dashboard_stats(self):
        """Возвращает счётчики для карточек главного окна."""
        row = self._row(
            """
            SELECT
                (SELECT COUNT(*) FROM assessments) AS assessments_total,
                (SELECT COUNT(*) FROM assessments WHERE status = 'confirmed') AS confirmed_total,
                (SELECT COUNT(*) FROM assessments WHERE status = 'draft') AS draft_total,
                (SELECT COUNT(*) FROM assessments WHERE status = 'cancelled') AS cancelled_total,
                (SELECT COUNT(*) FROM assessments a
                  JOIN risk_levels rl ON rl.id = a.risk_level_id
                 WHERE a.status <> 'cancelled' AND rl.min_score >= 50) AS high_risk_total,
                (SELECT COUNT(*) FROM assessments a
                  JOIN risk_levels rl ON rl.id = a.risk_level_id
                 WHERE a.status <> 'cancelled' AND rl.min_score >= 75) AS critical_total,
                (SELECT COUNT(*) FROM runways WHERE is_active = 1) AS runways_total,
                (SELECT COUNT(*) FROM runway_status_log
                  WHERE ended_at IS NULL AND status = 'закрыта') AS runways_closed,
                (SELECT COUNT(*) FROM runway_status_log
                  WHERE ended_at IS NULL AND status = 'ограничена') AS runways_limited,
                (SELECT COUNT(*) FROM runway_status_log
                  WHERE ended_at IS NULL AND status = 'открыта') AS runways_open,
                (SELECT COALESCE(ROUND(AVG(total_score), 1), 0)
                   FROM assessments WHERE status <> 'cancelled') AS average_score,
                (SELECT MAX(assessed_at) FROM assessments) AS last_assessment_at,
                (SELECT COUNT(*) FROM runway_status_log WHERE ended_at IS NULL) AS open_status_total
            """
        )
        return row

    # ------------------------------------------------------------------
    # Оценки
    # ------------------------------------------------------------------
    def list_assessments(self, search='', level_id=None, status=None,
                         decision=None, date_from=None, date_to=None):
        """Возвращает реестр оценок с поиском и фильтрами."""
        sql = ['SELECT * FROM v_assessment_details WHERE 1 = 1']
        params = []
        text = (search or '').strip()
        if text:
            pattern = f'%{text}%'
            sql.append(
                'AND (assessment_number LIKE ? OR runway_code LIKE ? OR runway_name LIKE ? '
                'OR aircraft_name LIKE ? OR aircraft_icao LIKE ? OR specialist_name LIKE ?)'
            )
            params.extend([pattern] * 6)
        if level_id is not None:
            sql.append('AND risk_level_id = ?')
            params.append(int(level_id))
        if status:
            sql.append('AND status = ?')
            params.append(status)
        if decision:
            sql.append('AND decision = ?')
            params.append(decision)
        if date_from:
            sql.append('AND date(assessed_at) >= date(?)')
            params.append(date_from)
        if date_to:
            sql.append('AND date(assessed_at) <= date(?)')
            params.append(date_to)
        sql.append('ORDER BY assessed_at DESC, assessment_id DESC')
        return self._rows(' '.join(sql), params)

    def get_assessment(self, assessment_id):
        """Возвращает карточку оценки и баллы по факторам."""
        row = self._row(
            'SELECT * FROM v_assessment_details WHERE assessment_id = ?',
            (assessment_id,),
        )
        if row is None:
            return None
        row['scores'] = self._rows(
            """
            SELECT s.id, s.factor_id, f.code, f.name, f.max_score, s.score
            FROM assessment_scores s
            JOIN risk_factors f ON f.id = s.factor_id
            WHERE s.assessment_id = ?
            ORDER BY f.id
            """,
            (assessment_id,),
        )
        return row

    def get_surface_options(self, runway_id):
        """Возвращает состояния покрытия ВПП вместе с метеонаблюдением."""
        rows = self._rows(
            """
            SELECT sc.id, sc.observation_id, sc.runway_id, r.code AS runway_code,
                   sc.measured_at, sc.deposit_type, sc.depth_mm, sc.friction_coefficient,
                   sc.coverage_percent, sc.surface_temp_c,
                   w.observed_at, w.air_temp_c, w.dew_point_c, w.wind_direction_deg,
                   w.wind_speed_ms, w.crosswind_ms, w.visibility_m,
                   w.precipitation_type, w.precipitation_intensity, w.observer_name
            FROM surface_conditions sc
            JOIN weather_observations w ON w.id = sc.observation_id
            JOIN runways r ON r.id = sc.runway_id
            WHERE sc.runway_id = ?
            ORDER BY sc.measured_at DESC, sc.id DESC
            """,
            (runway_id,),
        )
        for row in rows:
            row['label'] = self._surface_label(row)
        return rows

    @staticmethod
    def _surface_label(row):
        parts = [format_moment(row['measured_at']), f"ВПП {row['runway_code']}"]
        if row['deposit_type'] == 'сухое':
            parts.append('сухое покрытие')
        else:
            parts.append(f"{row['deposit_type']} {decimal_text(row['depth_mm'])} мм")
        parts.append(f"сцепление {decimal_text(row['friction_coefficient'], 2)}")
        if row['precipitation_type'] == 'нет':
            parts.append('без осадков')
        else:
            parts.append(f"{row['precipitation_type']}, {row['precipitation_intensity']}")
        return ', '.join(parts)

    # ------------------------------------------------------------------
    # Расчёт риска
    # ------------------------------------------------------------------
    def calculate_risk(self, runway_id, aircraft_type_id, surface_condition_id):
        """Выполняет расчёт баллов, уровня риска и решения без сохранения."""
        runway = self._row('SELECT * FROM runways WHERE id = ?', (runway_id,))
        if runway is None:
            raise ValueError('ВПП не найдена')
        aircraft = self._row('SELECT * FROM aircraft_types WHERE id = ?', (aircraft_type_id,))
        if aircraft is None:
            raise ValueError('Тип воздушного судна не найден')
        surface = self._row(
            """
            SELECT sc.*, w.observed_at, w.air_temp_c, w.dew_point_c,
                   w.wind_direction_deg, w.wind_speed_ms, w.crosswind_ms,
                   w.visibility_m, w.precipitation_type, w.precipitation_intensity,
                   w.observer_name
            FROM surface_conditions sc
            JOIN weather_observations w ON w.id = sc.observation_id
            WHERE sc.id = ?
            """,
            (surface_condition_id,),
        )
        if surface is None:
            raise ValueError('Состояние покрытия не найдено')
        if surface['runway_id'] != runway_id:
            raise ValueError('Состояние покрытия относится к другой ВПП')
        return self._calculate_risk(runway, aircraft, surface)

    def _calculate_risk(self, runway, aircraft, surface):
        factors = self._rows('SELECT * FROM risk_factors ORDER BY id')
        by_code = {factor['code']: factor for factor in factors}
        for code in ('speed', 'depth', 'friction', 'crosswind', 'precip'):
            if code not in by_code:
                raise ValueError('Справочник факторов риска заполнен не полностью')

        critical_speed = round(16.7 * math.sqrt(aircraft['tire_pressure_psi']), 1)
        excess = round(aircraft['landing_speed_kmh'] - critical_speed, 1)
        depth = surface['depth_mm']
        friction = surface['friction_coefficient']
        crosswind = surface['crosswind_ms']
        intensity = surface['precipitation_intensity']

        if excess <= 0:
            score_speed = 0
        elif excess <= 20:
            score_speed = 10
        elif excess <= 40:
            score_speed = 20
        else:
            score_speed = 30
        if depth < 1:
            score_depth = 0
        elif depth < 3:
            score_depth = 8
        elif depth <= 6:
            score_depth = 16
        else:
            score_depth = 25
        if friction >= 0.45:
            score_friction = 0
        elif friction >= 0.35:
            score_friction = 6
        elif friction >= 0.25:
            score_friction = 13
        else:
            score_friction = 20
        if crosswind < 5:
            score_crosswind = 0
        elif crosswind < 10:
            score_crosswind = 5
        elif crosswind < 15:
            score_crosswind = 10
        else:
            score_crosswind = 15
        score_precip = {'нет': 0, 'слабые': 3, 'умеренные': 6, 'сильные': 10}.get(intensity)
        if score_precip is None:
            raise ValueError('Неизвестная интенсивность осадков: ' + str(intensity))

        values = {
            'speed': score_speed,
            'depth': score_depth,
            'friction': score_friction,
            'crosswind': score_crosswind,
            'precip': score_precip,
        }
        scores = []
        for factor in factors:
            if factor['code'] not in values:
                continue
            scores.append({
                'factor_id': factor['id'],
                'code': factor['code'],
                'name': factor['name'],
                'score': values[factor['code']],
                'max_score': factor['max_score'],
            })
        total = sum(item['score'] for item in scores)

        levels = self._rows('SELECT * FROM risk_levels ORDER BY min_score')
        level = None
        for item in levels:
            if item['min_score'] <= total <= item['max_score']:
                level = item
                break
        if level is None:
            raise ValueError(f'Не найден уровень риска для балла {total}')

        reasons = []
        if depth > 3 and excess > 0:
            level, raised = self._raise_level(levels, level, 25)
            if raised:
                reasons.append(
                    'ПР-02: глубина слоя {} мм больше 3 мм при превышении '
                    'критической скорости {} км/ч'.format(decimal_text(depth), decimal_text(excess))
                )
        if friction < 0.25:
            level, raised = self._raise_level(levels, level, 50)
            if raised:
                reasons.append(
                    'ПР-03: коэффициент сцепления {} меньше 0,25'.format(decimal_text(friction, 2))
                )

        return {
            'runway_id': runway['id'],
            'runway_code': runway['code'],
            'runway_name': runway['name'],
            'runway_length_m': runway['length_m'],
            'aircraft_type_id': aircraft['id'],
            'aircraft_icao': aircraft['icao_code'],
            'aircraft_name': aircraft['name'],
            'landing_speed_kmh': aircraft['landing_speed_kmh'],
            'tire_pressure_psi': aircraft['tire_pressure_psi'],
            'surface_condition_id': surface['id'],
            'deposit_type': surface['deposit_type'],
            'depth_mm': depth,
            'friction_coefficient': friction,
            'crosswind_ms': crosswind,
            'precipitation_intensity': intensity,
            'critical_speed': critical_speed,
            'excess': excess,
            'scores': scores,
            'total_score': total,
            'risk_level_id': level['id'],
            'risk_level_code': level['code'],
            'risk_level_name': level['name'],
            'level_min_score': level['min_score'],
            'level_max_score': level['max_score'],
            'level_color': level['color_hex'],
            'decision': level['default_decision'],
            'level_reason': '; '.join(reasons) if reasons else None,
        }

    @staticmethod
    def _raise_level(levels, current, threshold):
        target = None
        for item in levels:
            if item['min_score'] <= threshold <= item['max_score']:
                target = item
                break
        if target is not None and target['min_score'] > current['min_score']:
            return target, True
        return current, False

    def _next_number(self):
        year = datetime.now().year
        prefix = f'ОЦ-{year}-'
        row = self._connection().execute(
            'SELECT MAX(CAST(substr(assessment_number, ?) AS INTEGER)) '
            'FROM assessments WHERE assessment_number LIKE ?',
            (len(prefix) + 1, prefix + '%'),
        ).fetchone()
        sequence = (row[0] or 0) + 1
        return f'{prefix}{sequence:04d}'

    def create_assessment(self, runway_id, aircraft_type_id, surface_condition_id,
                          specialist_id, comment=''):
        """Создаёт черновик оценки с расчётом баллов и уровня риска."""
        self._require_specialist(specialist_id)
        conn = self._connection()
        conn.execute('BEGIN IMMEDIATE')
        try:
            runway = conn.execute('SELECT * FROM runways WHERE id = ?', (runway_id,)).fetchone()
            if runway is None or runway['is_active'] != 1:
                raise ValueError('ВПП не найдена или неактивна')
            aircraft = conn.execute(
                'SELECT * FROM aircraft_types WHERE id = ?', (aircraft_type_id,)
            ).fetchone()
            if aircraft is None or aircraft['is_active'] != 1:
                raise ValueError('Тип воздушного судна не найден или неактивен')
            surface = conn.execute(
                """
                SELECT sc.*, w.observed_at, w.air_temp_c, w.dew_point_c,
                       w.wind_direction_deg, w.wind_speed_ms, w.crosswind_ms,
                       w.visibility_m, w.precipitation_type, w.precipitation_intensity,
                       w.observer_name
                FROM surface_conditions sc
                JOIN weather_observations w ON w.id = sc.observation_id
                WHERE sc.id = ?
                """,
                (surface_condition_id,),
            ).fetchone()
            if surface is None:
                raise ValueError('Состояние покрытия не найдено')
            if surface['runway_id'] != runway_id:
                raise ValueError('Состояние покрытия относится к другой ВПП')

            status_row = conn.execute(
                'SELECT status FROM runway_status_log '
                'WHERE runway_id = ? AND ended_at IS NULL',
                (runway_id,),
            ).fetchone()
            current_status = status_row['status'] if status_row is not None else 'не определён'
            if current_status == STATUS_CLOSED:
                raise ValueError('Нельзя создать оценку: ВПП закрыта')
            if runway['length_m'] < aircraft['min_runway_length_m']:
                raise ValueError(
                    'Длина ВПП {} м меньше минимальной {} м для типа {}'.format(
                        runway['length_m'], aircraft['min_runway_length_m'], aircraft['name']
                    )
                )

            risk = self._calculate_risk(dict(runway), dict(aircraft), dict(surface))
            number = self._next_number()
            cursor = conn.execute(
                """
                INSERT INTO assessments (
                    assessment_number, assessed_at, runway_id, aircraft_type_id,
                    surface_condition_id, specialist_id, total_score, risk_level_id,
                    decision, level_reason, comment, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft')
                """,
                (
                    number, now_text(), runway_id, aircraft_type_id, surface_condition_id,
                    specialist_id, risk['total_score'], risk['risk_level_id'],
                    risk['decision'], risk['level_reason'], comment or '',
                ),
            )
            assessment_id = cursor.lastrowid
            for item in risk['scores']:
                conn.execute(
                    'INSERT INTO assessment_scores (assessment_id, factor_id, score) '
                    'VALUES (?, ?, ?)',
                    (assessment_id, item['factor_id'], item['score']),
                )
            conn.execute('COMMIT')
        except sqlite3.IntegrityError as error:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise ValueError(self._db_error_text(error)) from None
        except Exception:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise
        return {'id': assessment_id, 'assessment_number': number}

    def confirm_assessment(self, assessment_id, user_id):
        """Подтверждает черновик и при высоком риске меняет статус ВПП."""
        self._require_specialist(user_id)
        conn = self._connection()
        conn.execute('BEGIN IMMEDIATE')
        try:
            row = conn.execute(
                'SELECT * FROM assessments WHERE id = ?', (assessment_id,)
            ).fetchone()
            if row is None:
                raise ValueError('Оценка не найдена')
            if row['status'] == 'confirmed':
                raise ValueError('Оценка уже подтверждена')
            if row['status'] == 'cancelled':
                raise ValueError('Отменённую оценку нельзя подтвердить')
            level = conn.execute(
                'SELECT * FROM risk_levels WHERE id = ?', (row['risk_level_id'],)
            ).fetchone()
            if level is None:
                raise ValueError('Уровень риска не найден')

            moment = now_text()
            conn.execute(
                "UPDATE assessments SET status = 'confirmed', confirmed_at = ? "
                "WHERE id = ? AND status = 'draft'",
                (moment, assessment_id),
            )
            if level['min_score'] >= 50:
                target = STATUS_CLOSED if level['min_score'] >= 75 else STATUS_LIMITED
                reason = 'Подтверждена оценка {}: {} риск, решение {}'.format(
                    row['assessment_number'], level['name'], row['decision']
                )
                conn.execute(
                    'UPDATE runway_status_log SET ended_at = ? '
                    'WHERE runway_id = ? AND ended_at IS NULL',
                    (moment, row['runway_id']),
                )
                conn.execute(
                    'INSERT INTO runway_status_log '
                    '(runway_id, status, reason, assessment_id, started_at) '
                    'VALUES (?, ?, ?, ?, ?)',
                    (row['runway_id'], target, reason, assessment_id, moment),
                )
            conn.execute('COMMIT')
        except sqlite3.IntegrityError as error:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise ValueError(self._db_error_text(error)) from None
        except Exception:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise
        return None

    def cancel_assessment(self, assessment_id, reason, user_id):
        """Отменяет оценку и восстанавливает предыдущий статус ВПП."""
        reason_text = (reason or '').strip()
        if len(reason_text) < 5:
            raise ValueError('Причина отмены должна содержать не меньше 5 символов')
        self._require_specialist(user_id)
        conn = self._connection()
        conn.execute('BEGIN IMMEDIATE')
        try:
            row = conn.execute(
                'SELECT * FROM assessments WHERE id = ?', (assessment_id,)
            ).fetchone()
            if row is None:
                raise ValueError('Оценка не найдена')
            if row['status'] == 'cancelled':
                raise ValueError('Оценка уже отменена')
            was_confirmed = row['status'] == 'confirmed'
            moment = now_text()
            conn.execute(
                "UPDATE assessments SET status = 'cancelled', cancel_reason = ? WHERE id = ?",
                (reason_text, assessment_id),
            )
            if was_confirmed:
                open_row = conn.execute(
                    'SELECT * FROM runway_status_log '
                    'WHERE runway_id = ? AND ended_at IS NULL AND assessment_id = ?',
                    (row['runway_id'], assessment_id),
                ).fetchone()
                if open_row is not None:
                    previous = conn.execute(
                        'SELECT status FROM runway_status_log '
                        'WHERE runway_id = ? AND id <> ? '
                        'ORDER BY started_at DESC, id DESC LIMIT 1',
                        (row['runway_id'], open_row['id']),
                    ).fetchone()
                    previous_status = previous['status'] if previous is not None else STATUS_OPEN
                    conn.execute(
                        'UPDATE runway_status_log SET ended_at = ? WHERE id = ?',
                        (moment, open_row['id']),
                    )
                    conn.execute(
                        'INSERT INTO runway_status_log '
                        '(runway_id, status, reason, assessment_id, started_at) '
                        'VALUES (?, ?, ?, NULL, ?)',
                        (
                            row['runway_id'], previous_status,
                            'Отмена оценки {}: {}'.format(row['assessment_number'], reason_text),
                            moment,
                        ),
                    )
            conn.execute('COMMIT')
        except sqlite3.IntegrityError as error:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise ValueError(self._db_error_text(error)) from None
        except Exception:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise
        return None

    # ------------------------------------------------------------------
    # ВПП и журнал статусов
    # ------------------------------------------------------------------
    def list_runways(self):
        """Список ВПП с текущим статусом из журнала."""
        return self._rows('SELECT * FROM v_runway_current_status ORDER BY runway_code')

    def change_runway_status(self, runway_id, status, reason, user_id):
        """Меняет статус ВПП и закрывает предыдущую открытую запись журнала."""
        if status not in RUNWAY_STATUSES:
            raise ValueError('Недопустимый статус ВПП')
        reason_text = (reason or '').strip()
        if not reason_text:
            raise ValueError('Укажите причину изменения статуса')
        self._require_specialist(user_id)
        conn = self._connection()
        conn.execute('BEGIN IMMEDIATE')
        try:
            runway = conn.execute('SELECT id FROM runways WHERE id = ?', (runway_id,)).fetchone()
            if runway is None:
                raise ValueError('ВПП не найдена')
            moment = now_text()
            conn.execute(
                'UPDATE runway_status_log SET ended_at = ? '
                'WHERE runway_id = ? AND ended_at IS NULL',
                (moment, runway_id),
            )
            conn.execute(
                'INSERT INTO runway_status_log '
                '(runway_id, status, reason, assessment_id, started_at) '
                'VALUES (?, ?, ?, NULL, ?)',
                (runway_id, status, reason_text, moment),
            )
            conn.execute('COMMIT')
        except sqlite3.IntegrityError as error:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise ValueError(self._db_error_text(error)) from None
        except Exception:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise
        return None

    def get_status_log(self, runway_id=None, limit=100):
        """Возвращает журнал статусов, при необходимости по одной ВПП."""
        try:
            limit_value = int(limit)
        except (TypeError, ValueError):
            limit_value = 100
        if limit_value <= 0:
            limit_value = 100
        sql = [
            'SELECT l.id, l.runway_id, r.code AS runway_code, r.name AS runway_name,',
            'l.status, l.reason, l.assessment_id, a.assessment_number,',
            'l.started_at, l.ended_at,',
            'CASE WHEN l.ended_at IS NULL THEN 1 ELSE 0 END AS is_open',
            'FROM runway_status_log l',
            'JOIN runways r ON r.id = l.runway_id',
            'LEFT JOIN assessments a ON a.id = l.assessment_id',
        ]
        params = []
        if runway_id is not None:
            sql.append('WHERE l.runway_id = ?')
            params.append(int(runway_id))
        sql.append('ORDER BY l.started_at DESC, l.id DESC LIMIT ?')
        params.append(limit_value)
        return self._rows(' '.join(sql), params)

    # ------------------------------------------------------------------
    # Справочники
    # ------------------------------------------------------------------
    def list_reference(self, table):
        """Возвращает записи справочника. Пользователи доступны только для чтения."""
        if table not in REFERENCE_QUERIES:
            raise ValueError('Неизвестный справочник: ' + str(table))
        return self._rows(REFERENCE_QUERIES[table])

    def save_reference(self, table, data, record_id=None):
        """Создаёт или изменяет запись справочника, возвращает идентификатор."""
        if table == 'users':
            raise ValueError('Справочник пользователей доступен только для чтения')
        if table not in WRITE_TABLES:
            raise ValueError('Неизвестный справочник: ' + str(table))
        if not isinstance(data, dict):
            raise ValueError('Данные записи должны быть словарём')

        existing = None
        if record_id is not None:
            existing = self._row(f'SELECT * FROM {table} WHERE id = ?', (record_id,))
            if existing is None:
                raise ValueError('Запись справочника не найдена')

        values = self._normalize_reference(table, data, existing)
        self._validate_reference(table, values, record_id)

        if table == 'risk_levels':
            self._check_level_overlap(values, record_id)

        conn = self._connection()
        columns = self._reference_columns(table)
        conn.execute('BEGIN IMMEDIATE')
        try:
            if record_id is None:
                placeholders = ', '.join('?' for _ in columns)
                cursor = conn.execute(
                    f'INSERT INTO {table} ({", ".join(columns)}) VALUES ({placeholders})',
                    [values[column] for column in columns],
                )
                record_id = cursor.lastrowid
                if table == 'runways':
                    conn.execute(
                        'INSERT INTO runway_status_log '
                        '(runway_id, status, reason, assessment_id, started_at) '
                        "VALUES (?, 'открыта', 'Ввод ВПП в справочник', NULL, ?)",
                        (record_id, now_text()),
                    )
            else:
                assignments = ', '.join(f'{column} = ?' for column in columns)
                conn.execute(
                    f'UPDATE {table} SET {assignments} WHERE id = ?',
                    [values[column] for column in columns] + [record_id],
                )
            conn.execute('COMMIT')
        except sqlite3.IntegrityError as error:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise ValueError(self._db_error_text(error)) from None
        except Exception:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise
        return record_id

    @staticmethod
    def _reference_columns(table):
        return {
            'runways': ('code', 'name', 'length_m', 'width_m', 'surface_type',
                        'magnetic_course', 'elevation_m', 'is_active'),
            'aircraft_types': ('icao_code', 'name', 'category', 'landing_speed_kmh',
                               'tire_pressure_psi', 'min_runway_length_m', 'is_active'),
            'risk_levels': ('code', 'name', 'min_score', 'max_score', 'color_hex',
                            'default_decision', 'action_text'),
            'risk_factors': ('code', 'name', 'max_score', 'unit', 'description'),
        }[table]

    @staticmethod
    def _as_int(value, field):
        try:
            return int(value)
        except (TypeError, ValueError):
            raise ValueError(f'Поле {field} должно быть целым числом') from None

    @staticmethod
    def _as_float(value, field):
        try:
            return float(value)
        except (TypeError, ValueError):
            raise ValueError(f'Поле {field} должно быть числом') from None

    def _normalize_reference(self, table, data, existing):
        merged = dict(existing) if existing else {}
        for key, value in data.items():
            merged[key] = value
        if table == 'runways':
            values = {
                'code': str(merged.get('code', '') or '').strip(),
                'name': str(merged.get('name', '') or '').strip(),
                'length_m': self._as_int(merged.get('length_m'), 'length_m'),
                'width_m': self._as_int(merged.get('width_m', 45), 'width_m'),
                'surface_type': str(merged.get('surface_type', 'асфальтобетон') or '').strip(),
                'magnetic_course': self._as_int(merged.get('magnetic_course', 0), 'magnetic_course'),
                'elevation_m': self._as_int(merged.get('elevation_m', 0), 'elevation_m'),
                'is_active': self._as_int(merged.get('is_active', 1), 'is_active'),
            }
        elif table == 'aircraft_types':
            values = {
                'icao_code': str(merged.get('icao_code', '') or '').strip(),
                'name': str(merged.get('name', '') or '').strip(),
                'category': str(merged.get('category', 'средний') or '').strip(),
                'landing_speed_kmh': self._as_int(
                    merged.get('landing_speed_kmh'), 'landing_speed_kmh'),
                'tire_pressure_psi': self._as_float(
                    merged.get('tire_pressure_psi'), 'tire_pressure_psi'),
                'min_runway_length_m': self._as_int(
                    merged.get('min_runway_length_m'), 'min_runway_length_m'),
                'is_active': self._as_int(merged.get('is_active', 1), 'is_active'),
            }
        elif table == 'risk_levels':
            values = {
                'code': str(merged.get('code', '') or '').strip(),
                'name': str(merged.get('name', '') or '').strip(),
                'min_score': self._as_int(merged.get('min_score'), 'min_score'),
                'max_score': self._as_int(merged.get('max_score'), 'max_score'),
                'color_hex': str(merged.get('color_hex', '#607D8B') or '').strip(),
                'default_decision': str(merged.get('default_decision', '') or '').strip(),
                'action_text': str(merged.get('action_text', 'Не задано') or '').strip(),
            }
        else:
            values = {
                'code': str(merged.get('code', '') or '').strip(),
                'name': str(merged.get('name', '') or '').strip(),
                'max_score': self._as_int(merged.get('max_score'), 'max_score'),
                'unit': str(merged.get('unit', '') or '').strip(),
                'description': str(merged.get('description', '') or '').strip(),
            }
        return values

    def _validate_reference(self, table, values, record_id):
        if table == 'runways':
            if not values['code'] or not values['name']:
                raise ValueError('Код и наименование ВПП обязательны')
            if not 600 <= values['length_m'] <= 6000:
                raise ValueError('Длина ВПП должна быть от 600 до 6000 м')
            if not 15 <= values['width_m'] <= 100:
                raise ValueError('Ширина ВПП должна быть от 15 до 100 м')
            if values['surface_type'] not in ('асфальтобетон', 'бетон', 'армобетон', 'грунт'):
                raise ValueError('Недопустимый тип покрытия ВПП')
            if not 0 <= values['magnetic_course'] <= 360:
                raise ValueError('Магнитный курс должен быть от 0 до 360 градусов')
            if not -50 <= values['elevation_m'] <= 3000:
                raise ValueError('Превышение ВПП должно быть от -50 до 3000 м')
        elif table == 'aircraft_types':
            if not values['icao_code'] or not values['name']:
                raise ValueError('Код ИКАО и наименование типа ВС обязательны')
            if not 2 <= len(values['icao_code']) <= 6:
                raise ValueError('Код ИКАО должен содержать от 2 до 6 знаков')
            if values['category'] not in ('региональный', 'средний', 'тяжёлый'):
                raise ValueError('Недопустимая категория воздушного судна')
            if not 100 <= values['landing_speed_kmh'] <= 400:
                raise ValueError('Посадочная скорость должна быть от 100 до 400 км/ч')
            if not 50 <= values['tire_pressure_psi'] <= 400:
                raise ValueError('Давление в шинах должно быть от 50 до 400 psi')
            if not 500 <= values['min_runway_length_m'] <= 5000:
                raise ValueError('Минимальная длина ВПП должна быть от 500 до 5000 м')
        elif table == 'risk_levels':
            if not values['code'] or not values['name']:
                raise ValueError('Код и наименование уровня риска обязательны')
            if not 0 <= values['min_score'] <= 100 or not 0 <= values['max_score'] <= 100:
                raise ValueError('Баллы уровня риска должны быть от 0 до 100')
            if values['min_score'] > values['max_score']:
                raise ValueError('Минимальный балл не должен быть больше максимального')
            color = values['color_hex']
            if len(color) != 7 or not color.startswith('#') or any(
                    symbol not in '0123456789abcdefABCDEF' for symbol in color[1:]):
                raise ValueError('Цвет уровня риска задаётся в виде #RRGGBB')
            if values['default_decision'] not in DECISIONS:
                raise ValueError('Недопустимое решение по умолчанию')
            if not values['action_text']:
                raise ValueError('Текст рекомендуемых действий обязателен')
        else:
            if not values['code'] or not values['name']:
                raise ValueError('Код и наименование фактора обязательны')
            if not 1 <= values['max_score'] <= 100:
                raise ValueError('Максимальный балл фактора должен быть от 1 до 100')
        if 'is_active' in values and values['is_active'] not in (0, 1):
            raise ValueError('Признак активности принимает значение 0 или 1')

    def _check_level_overlap(self, values, record_id):
        ident = record_id if record_id is not None else 0
        row = self._row(
            """
            SELECT name, min_score, max_score FROM risk_levels
            WHERE id <> ? AND NOT (max_score < ? OR min_score > ?)
            """,
            (ident, values['min_score'], values['max_score']),
        )
        if row is not None:
            raise ValueError(
                'Диапазон баллов пересекается с уровнем «{}» ({} - {})'.format(
                    row['name'], row['min_score'], row['max_score'])
            )

    # ------------------------------------------------------------------
    # Отчёты
    # ------------------------------------------------------------------
    def report_summary(self, date_from=None, date_to=None):
        """Отчёт 1: сводка оценок риска за период по уровням."""
        where, params = self._period('a.assessed_at', date_from, date_to)
        rows = self._rows(
            f"""
            SELECT rl.code AS level_code, rl.name AS level_name,
                   rl.min_score AS min_score, rl.max_score AS max_score,
                   COUNT(a.id) AS count,
                   COALESCE(ROUND(AVG(a.total_score), 1), 0) AS avg_score,
                   COALESCE(SUM(CASE WHEN a.decision = 'допущено' THEN 1 ELSE 0 END), 0) AS allowed_count,
                   COALESCE(SUM(CASE WHEN a.decision = 'ограничено' THEN 1 ELSE 0 END), 0) AS limited_count,
                   COALESCE(SUM(CASE WHEN a.decision = 'запрещено' THEN 1 ELSE 0 END), 0) AS forbidden_count
            FROM risk_levels rl
            LEFT JOIN assessments a
                   ON a.risk_level_id = rl.id
                  AND a.status <> 'cancelled'
                  AND {where}
            GROUP BY rl.id
            ORDER BY rl.min_score
            """,
            params,
        )
        total = sum(row['count'] for row in rows)
        for row in rows:
            row['share_percent'] = round(100.0 * row['count'] / total, 1) if total else 0
        return rows

    def report_by_runway(self, date_from=None, date_to=None):
        """Отчёт 2: риск по ВПП и типам воздушных судов."""
        where, params = self._period('a.assessed_at', date_from, date_to)
        return self._rows(
            f"""
            SELECT r.code AS runway_code, r.name AS runway_name,
                   ac.icao_code AS aircraft_icao, ac.name AS aircraft_name,
                   COUNT(*) AS count,
                   ROUND(AVG(a.total_score), 1) AS avg_score,
                   MAX(a.total_score) AS max_score,
                   SUM(CASE WHEN rl.min_score >= 50 THEN 1 ELSE 0 END) AS high_count
            FROM assessments a
            JOIN runways r ON r.id = a.runway_id
            JOIN aircraft_types ac ON ac.id = a.aircraft_type_id
            JOIN risk_levels rl ON rl.id = a.risk_level_id
            WHERE a.status <> 'cancelled' AND {where}
            GROUP BY r.id, ac.id
            ORDER BY r.code, ac.icao_code
            """,
            params,
        )

    def report_high_risk(self, date_from=None, date_to=None):
        """Отчёт 3: оценки высокого и критического риска с главным фактором."""
        where, params = self._period('a.assessed_at', date_from, date_to)
        return self._rows(
            f"""
            SELECT a.assessed_at AS assessed_at,
                   a.assessment_number AS assessment_number,
                   r.code AS runway_code,
                   ac.icao_code AS aircraft_icao,
                   ac.name AS aircraft_name,
                   a.total_score AS total_score,
                   rl.code AS level_code,
                   rl.name AS level_name,
                   a.decision AS decision,
                   u.full_name AS specialist_name,
                   a.status AS status,
                   COALESCE((
                       SELECT f.name
                       FROM assessment_scores s
                       JOIN risk_factors f ON f.id = s.factor_id
                       WHERE s.assessment_id = a.id
                       ORDER BY s.score DESC, f.id
                       LIMIT 1
                   ), '') AS main_factor
            FROM assessments a
            JOIN runways r ON r.id = a.runway_id
            JOIN aircraft_types ac ON ac.id = a.aircraft_type_id
            JOIN risk_levels rl ON rl.id = a.risk_level_id
            JOIN users u ON u.id = a.specialist_id
            WHERE a.status <> 'cancelled' AND rl.min_score >= 50 AND {where}
            ORDER BY a.assessed_at DESC, a.id DESC
            """,
            params,
        )

    # ------------------------------------------------------------------
    # Обязательные SQL-запросы
    # ------------------------------------------------------------------
    def query_01(self, date_from=None, date_to=None, runway_id=None,
                 level_id=None, status=None, decision=None):
        """Запрос 1: оценки за период с условиями и сортировкой."""
        sql = ['SELECT * FROM v_assessment_details WHERE 1 = 1']
        params = []
        if date_from:
            sql.append('AND date(assessed_at) >= date(?)')
            params.append(date_from)
        if date_to:
            sql.append('AND date(assessed_at) <= date(?)')
            params.append(date_to)
        if runway_id is not None:
            sql.append('AND runway_id = ?')
            params.append(int(runway_id))
        if level_id is not None:
            sql.append('AND risk_level_id = ?')
            params.append(int(level_id))
        if status:
            sql.append('AND status = ?')
            params.append(status)
        if decision:
            sql.append('AND decision = ?')
            params.append(decision)
        sql.append('ORDER BY assessed_at DESC, assessment_id DESC')
        return self._rows(' '.join(sql), params)

    def query_02(self, min_score, max_score, date_from=None, date_to=None):
        """Запрос 2: оценки с итоговым баллом в заданном диапазоне."""
        sql = ['SELECT * FROM v_assessment_details WHERE total_score BETWEEN ? AND ?']
        params = [int(min_score), int(max_score)]
        if date_from:
            sql.append('AND date(assessed_at) >= date(?)')
            params.append(date_from)
        if date_to:
            sql.append('AND date(assessed_at) <= date(?)')
            params.append(date_to)
        sql.append('ORDER BY total_score DESC, assessed_at DESC')
        return self._rows(' '.join(sql), params)

    def query_03(self, assessment_id=None):
        """Запрос 3: карточка оценки, соединение семи таблиц."""
        if assessment_id is None:
            row = self._row('SELECT MAX(assessment_id) AS id FROM v_assessment_details')
            assessment_id = row['id'] if row else None
        if assessment_id is None:
            return []
        return self._rows(
            'SELECT * FROM v_assessment_details WHERE assessment_id = ?',
            (assessment_id,),
        )

    def query_04(self, date_from=None, date_to=None):
        """Запрос 4: ВПП без оценок высокого и критического уровня за период."""
        where, params = self._period('a.assessed_at', date_from, date_to)
        return self._rows(
            f"""
            SELECT r.id AS runway_id, r.code AS runway_code, r.name AS runway_name,
                   r.length_m AS length_m, r.is_active AS is_active
            FROM runways r
            WHERE NOT EXISTS (
                SELECT 1
                FROM assessments a
                JOIN risk_levels rl ON rl.id = a.risk_level_id
                WHERE a.runway_id = r.id
                  AND a.status <> 'cancelled'
                  AND rl.min_score >= 50
                  AND {where}
            )
            ORDER BY r.code
            """,
            params,
        )

    def query_05(self, date_from=None, date_to=None):
        """Запрос 5: количество и доля оценок по уровням риска."""
        where, params = self._period('a.assessed_at', date_from, date_to)
        rows = self._rows(
            f"""
            SELECT rl.code AS level_code, rl.name AS level_name,
                   rl.min_score AS min_score, rl.max_score AS max_score,
                   COUNT(a.id) AS assessment_count,
                   COALESCE(ROUND(AVG(a.total_score), 1), 0) AS avg_score
            FROM risk_levels rl
            LEFT JOIN assessments a
                   ON a.risk_level_id = rl.id
                  AND a.status <> 'cancelled'
                  AND {where}
            GROUP BY rl.id
            ORDER BY rl.min_score
            """,
            params,
        )
        total = sum(row['assessment_count'] for row in rows)
        for row in rows:
            row['share_percent'] = (
                round(100.0 * row['assessment_count'] / total, 1) if total else 0
            )
        return rows

    def query_06(self, date_from=None, date_to=None, min_count=3):
        """Запрос 6: ВПП, у которых не меньше трёх оценок высокого риска."""
        where, params = self._period('a.assessed_at', date_from, date_to)
        params = params + [int(min_count)]
        return self._rows(
            f"""
            SELECT r.code AS runway_code, r.name AS runway_name,
                   COUNT(*) AS high_count,
                   MIN(a.assessed_at) AS first_assessed_at,
                   MAX(a.assessed_at) AS last_assessed_at
            FROM assessments a
            JOIN runways r ON r.id = a.runway_id
            JOIN risk_levels rl ON rl.id = a.risk_level_id
            WHERE a.status <> 'cancelled' AND rl.min_score >= 50 AND {where}
            GROUP BY r.id
            HAVING COUNT(*) >= ?
            ORDER BY high_count DESC, r.code
            """,
            params,
        )

    def query_07(self, date_from=None, date_to=None):
        """Запрос 7: средний балл по ВПП и отклонение от общего среднего."""
        where, params = self._period('a.assessed_at', date_from, date_to)
        return self._rows(
            f"""
            WITH per_runway AS (
                SELECT a.runway_id, COUNT(*) AS assessment_count,
                       AVG(a.total_score) AS avg_score
                FROM assessments a
                WHERE a.status <> 'cancelled' AND {where}
                GROUP BY a.runway_id
            ), overall AS (
                SELECT AVG(a.total_score) AS avg_all
                FROM assessments a
                WHERE a.status <> 'cancelled' AND {where}
            )
            SELECT r.code AS runway_code, r.name AS runway_name,
                   p.assessment_count AS assessment_count,
                   ROUND(p.avg_score, 1) AS avg_score,
                   ROUND((SELECT avg_all FROM overall), 2) AS overall_avg,
                   ROUND(p.avg_score - (SELECT avg_all FROM overall), 2) AS deviation
            FROM per_runway p
            JOIN runways r ON r.id = p.runway_id
            ORDER BY p.avg_score DESC
            """,
            params + params,
        )

    def query_08(self):
        """Запрос 8: INSERT оценки в транзакции с откатом."""
        candidate = self._row(
            """
            SELECT sc.id AS surface_condition_id, sc.runway_id, r.code AS runway_code,
                   r.length_m
            FROM surface_conditions sc
            JOIN runways r ON r.id = sc.runway_id
            WHERE r.is_active = 1
              AND NOT EXISTS (
                  SELECT 1 FROM runway_status_log l
                  WHERE l.runway_id = r.id AND l.ended_at IS NULL AND l.status = 'закрыта'
              )
            ORDER BY sc.measured_at DESC, sc.id DESC
            LIMIT 1
            """
        )
        if candidate is None:
            return []
        aircraft = self._row(
            'SELECT * FROM aircraft_types WHERE is_active = 1 '
            'AND min_runway_length_m <= ? ORDER BY min_runway_length_m DESC, id LIMIT 1',
            (candidate['length_m'],),
        )
        specialist = self._row(
            "SELECT id FROM users WHERE role = 'specialist' AND is_active = 1 ORDER BY id LIMIT 1"
        )
        if aircraft is None or specialist is None:
            return []
        risk = self.calculate_risk(
            candidate['runway_id'], aircraft['id'], candidate['surface_condition_id']
        )
        conn = self._connection()
        conn.execute('BEGIN IMMEDIATE')
        try:
            number = self._next_number()
            cursor = conn.execute(
                """
                INSERT INTO assessments (
                    assessment_number, assessed_at, runway_id, aircraft_type_id,
                    surface_condition_id, specialist_id, total_score, risk_level_id,
                    decision, level_reason, comment, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', 'draft')
                """,
                (
                    number, now_text(), candidate['runway_id'], aircraft['id'],
                    candidate['surface_condition_id'], specialist['id'],
                    risk['total_score'], risk['risk_level_id'], risk['decision'],
                    risk['level_reason'],
                ),
            )
            for item in risk['scores']:
                conn.execute(
                    'INSERT INTO assessment_scores (assessment_id, factor_id, score) '
                    'VALUES (?, ?, ?)',
                    (cursor.lastrowid, item['factor_id'], item['score']),
                )
            row = conn.execute(
                """
                SELECT a.id, a.assessment_number, a.assessed_at, a.runway_id,
                       r.code AS runway_code, a.aircraft_type_id, ac.icao_code AS aircraft_icao,
                       a.surface_condition_id, a.total_score, a.risk_level_id,
                       rl.name AS level_name, a.decision, a.status
                FROM assessments a
                JOIN runways r ON r.id = a.runway_id
                JOIN aircraft_types ac ON ac.id = a.aircraft_type_id
                JOIN risk_levels rl ON rl.id = a.risk_level_id
                WHERE a.id = ?
                """,
                (cursor.lastrowid,),
            ).fetchone()
            conn.execute('ROLLBACK')
        except Exception:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise
        result = dict(row)
        result['note'] = 'Транзакция отменена, база не изменена'
        return [result]

    def query_09(self):
        """Запрос 9: UPDATE подтверждения и записи статуса в транзакции с откатом."""
        current_moment = now_text()
        draft = self._row(
            "SELECT * FROM assessments WHERE status = 'draft' AND assessed_at <= ? "
            'ORDER BY assessed_at DESC, id DESC LIMIT 1',
            (current_moment,),
        )
        if draft is None:
            draft = self._row(
                "SELECT * FROM assessments WHERE status = 'draft' "
                'ORDER BY assessed_at ASC, id ASC LIMIT 1'
            )
        if draft is None:
            return []
        level = self._row(
            'SELECT * FROM risk_levels WHERE id = ?', (draft['risk_level_id'],)
        )
        runway = self._row('SELECT * FROM runways WHERE id = ?', (draft['runway_id'],))
        if level is None or runway is None:
            return []
        moment = current_moment
        if moment < draft['assessed_at']:
            moment = (
                datetime.strptime(draft['assessed_at'], '%Y-%m-%d %H:%M:%S')
                + timedelta(minutes=1)
            ).strftime('%Y-%m-%d %H:%M:%S')

        conn = self._connection()
        conn.execute('BEGIN IMMEDIATE')
        try:
            current = conn.execute(
                'SELECT status FROM runway_status_log '
                'WHERE runway_id = ? AND ended_at IS NULL',
                (draft['runway_id'],),
            ).fetchone()
            old_status = current['status'] if current is not None else 'не определён'
            new_status = old_status
            conn.execute(
                "UPDATE assessments SET status = 'confirmed', confirmed_at = ? "
                "WHERE id = ? AND status = 'draft'",
                (moment, draft['id']),
            )
            if level['min_score'] >= 50:
                target = STATUS_CLOSED if level['min_score'] >= 75 else STATUS_LIMITED
                conn.execute(
                    'UPDATE runway_status_log SET ended_at = ? '
                    'WHERE runway_id = ? AND ended_at IS NULL',
                    (moment, draft['runway_id']),
                )
                conn.execute(
                    'INSERT INTO runway_status_log '
                    '(runway_id, status, reason, assessment_id, started_at) '
                    'VALUES (?, ?, ?, ?, ?)',
                    (
                        draft['runway_id'], target,
                        'Подтверждена оценка {}: {} риск'.format(
                            draft['assessment_number'], level['name']),
                        draft['id'], moment,
                    ),
                )
                new_status = target
            conn.execute('ROLLBACK')
        except Exception:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise
        return [{
            'assessment_id': draft['id'],
            'assessment_number': draft['assessment_number'],
            'level_name': level['name'],
            'decision': draft['decision'],
            'runway_code': runway['code'],
            'old_status': old_status,
            'new_status': new_status,
            'confirmed_at': moment,
            'note': 'Транзакция отменена, база не изменена',
        }]

    def query_10(self, date_from=None, date_to=None):
        """Запрос 10: сводка оценок риска за период."""
        return self.report_summary(date_from, date_to)

    def query_11(self, date_from=None, date_to=None):
        """Запрос 11: риск по ВПП и типам воздушных судов."""
        return self.report_by_runway(date_from, date_to)

    def query_12(self, date_from=None, date_to=None):
        """Запрос 12: оценки высокого риска и главный фактор."""
        return self.report_high_risk(date_from, date_to)


# Общий экземпляр для вызова функций на уровне модуля.
_default_manager = DatabaseManager()

connect = _default_manager.connect
close = _default_manager.close
init_db = _default_manager.init_db
reset_db = _default_manager.reset_db
authenticate = _default_manager.authenticate
get_dashboard_stats = _default_manager.get_dashboard_stats
list_assessments = _default_manager.list_assessments
get_assessment = _default_manager.get_assessment
get_surface_options = _default_manager.get_surface_options
calculate_risk = _default_manager.calculate_risk
create_assessment = _default_manager.create_assessment
confirm_assessment = _default_manager.confirm_assessment
cancel_assessment = _default_manager.cancel_assessment
list_runways = _default_manager.list_runways
change_runway_status = _default_manager.change_runway_status
get_status_log = _default_manager.get_status_log
list_reference = _default_manager.list_reference
save_reference = _default_manager.save_reference
report_summary = _default_manager.report_summary
report_by_runway = _default_manager.report_by_runway
report_high_risk = _default_manager.report_high_risk
query_01 = _default_manager.query_01
query_02 = _default_manager.query_02
query_03 = _default_manager.query_03
query_04 = _default_manager.query_04
query_05 = _default_manager.query_05
query_06 = _default_manager.query_06
query_07 = _default_manager.query_07
query_08 = _default_manager.query_08
query_09 = _default_manager.query_09
query_10 = _default_manager.query_10
query_11 = _default_manager.query_11
query_12 = _default_manager.query_12
