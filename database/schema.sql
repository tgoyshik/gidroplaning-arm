-- Схема базы данных АРМ специалиста по оценке риска гидропланирования на ВПП.
-- СУБД: SQLite 3. Кодировка: UTF-8.
-- Скрипт идемпотентен: повторный запуск не разрушает существующие объекты.

PRAGMA foreign_keys = ON;

-- 1. Пользователи системы.
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    login         TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL CHECK (length(password_hash) = 64),
    full_name     TEXT    NOT NULL CHECK (length(trim(full_name)) > 0),
    role          TEXT    NOT NULL CHECK (role IN ('specialist', 'head')),
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

-- 2. Взлётно-посадочные полосы. Текущий статус хранится в журнале.
CREATE TABLE IF NOT EXISTS runways (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    code           TEXT    NOT NULL UNIQUE CHECK (length(trim(code)) > 0),
    name           TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    length_m       INTEGER NOT NULL CHECK (length_m BETWEEN 600 AND 6000),
    width_m        INTEGER NOT NULL CHECK (width_m BETWEEN 15 AND 100),
    surface_type   TEXT    NOT NULL CHECK (surface_type IN ('асфальтобетон', 'бетон', 'армобетон', 'грунт')),
    magnetic_course INTEGER NOT NULL CHECK (magnetic_course BETWEEN 0 AND 360),
    elevation_m    INTEGER NOT NULL CHECK (elevation_m BETWEEN -50 AND 3000),
    is_active      INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

-- 3. Типы воздушных судов.
CREATE TABLE IF NOT EXISTS aircraft_types (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    icao_code           TEXT    NOT NULL UNIQUE CHECK (length(icao_code) BETWEEN 2 AND 6),
    name                TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    category            TEXT    NOT NULL CHECK (category IN ('региональный', 'средний', 'тяжёлый')),
    landing_speed_kmh   INTEGER NOT NULL CHECK (landing_speed_kmh BETWEEN 100 AND 400),
    tire_pressure_psi   REAL    NOT NULL CHECK (tire_pressure_psi BETWEEN 50 AND 400),
    min_runway_length_m INTEGER NOT NULL CHECK (min_runway_length_m BETWEEN 500 AND 5000),
    is_active           INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

-- 4. Уровни риска. Диапазоны баллов не должны пересекаться (проверяется в коде).
CREATE TABLE IF NOT EXISTS risk_levels (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    code             TEXT    NOT NULL UNIQUE CHECK (length(trim(code)) > 0),
    name             TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    min_score        INTEGER NOT NULL CHECK (min_score BETWEEN 0 AND 100),
    max_score        INTEGER NOT NULL CHECK (max_score BETWEEN 0 AND 100),
    color_hex        TEXT    NOT NULL CHECK (color_hex GLOB '#[0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f]'),
    default_decision TEXT    NOT NULL CHECK (default_decision IN ('допущено', 'ограничено', 'запрещено')),
    action_text      TEXT    NOT NULL CHECK (length(trim(action_text)) > 0),
    CHECK (min_score <= max_score)
);

-- 5. Факторы риска и их максимальные баллы.
CREATE TABLE IF NOT EXISTS risk_factors (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT    NOT NULL UNIQUE CHECK (length(trim(code)) > 0),
    name        TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    max_score   INTEGER NOT NULL CHECK (max_score BETWEEN 1 AND 100),
    unit        TEXT    NOT NULL DEFAULT '',
    description TEXT    NOT NULL DEFAULT ''
);

-- 6. Метеонаблюдения.
CREATE TABLE IF NOT EXISTS weather_observations (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    observed_at            TEXT    NOT NULL CHECK (observed_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'),
    air_temp_c             REAL    NOT NULL CHECK (air_temp_c BETWEEN -60 AND 60),
    dew_point_c            REAL    NOT NULL CHECK (dew_point_c BETWEEN -70 AND 50),
    wind_direction_deg     INTEGER NOT NULL CHECK (wind_direction_deg BETWEEN 0 AND 360),
    wind_speed_ms          REAL    NOT NULL CHECK (wind_speed_ms BETWEEN 0 AND 60),
    crosswind_ms           REAL    NOT NULL CHECK (crosswind_ms BETWEEN 0 AND 60),
    visibility_m           INTEGER NOT NULL CHECK (visibility_m BETWEEN 0 AND 20000),
    precipitation_type     TEXT    NOT NULL CHECK (precipitation_type IN ('нет', 'дождь', 'морось', 'ливень', 'снег', 'мокрый снег')),
    precipitation_intensity TEXT   NOT NULL CHECK (precipitation_intensity IN ('нет', 'слабые', 'умеренные', 'сильные')),
    observer_name          TEXT    NOT NULL CHECK (length(trim(observer_name)) > 0),
    CHECK (dew_point_c <= air_temp_c),
    CHECK (crosswind_ms <= wind_speed_ms),
    CHECK (
        (precipitation_type = 'нет' AND precipitation_intensity = 'нет')
        OR (precipitation_type <> 'нет' AND precipitation_intensity <> 'нет')
    )
);

-- 7. Состояние покрытия ВПП по конкретному наблюдению.
CREATE TABLE IF NOT EXISTS surface_conditions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    observation_id      INTEGER NOT NULL REFERENCES weather_observations(id) ON DELETE CASCADE,
    runway_id           INTEGER NOT NULL REFERENCES runways(id) ON DELETE RESTRICT,
    measured_at         TEXT    NOT NULL CHECK (measured_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'),
    deposit_type        TEXT    NOT NULL CHECK (deposit_type IN ('сухое', 'вода', 'слякоть', 'мокрый снег', 'сухой снег', 'лёд')),
    depth_mm            REAL    NOT NULL CHECK (depth_mm BETWEEN 0 AND 200),
    friction_coefficient REAL   NOT NULL CHECK (friction_coefficient BETWEEN 0 AND 1),
    coverage_percent    INTEGER NOT NULL CHECK (coverage_percent BETWEEN 0 AND 100),
    surface_temp_c      REAL    NOT NULL CHECK (surface_temp_c BETWEEN -60 AND 60),
    UNIQUE (observation_id, runway_id),
    CHECK (deposit_type <> 'сухое' OR depth_mm = 0)
);

-- 8. Оценки риска. Итоговые поля рассчитаны и сохраняются как история.
CREATE TABLE IF NOT EXISTS assessments (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    assessment_number    TEXT    NOT NULL UNIQUE CHECK (length(assessment_number) >= 5),
    assessed_at          TEXT    NOT NULL CHECK (assessed_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'),
    runway_id            INTEGER NOT NULL REFERENCES runways(id) ON DELETE RESTRICT,
    aircraft_type_id     INTEGER NOT NULL REFERENCES aircraft_types(id) ON DELETE RESTRICT,
    surface_condition_id INTEGER NOT NULL REFERENCES surface_conditions(id) ON DELETE RESTRICT,
    specialist_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    total_score          INTEGER NOT NULL CHECK (total_score BETWEEN 0 AND 100),
    risk_level_id        INTEGER NOT NULL REFERENCES risk_levels(id) ON DELETE RESTRICT,
    decision             TEXT    NOT NULL CHECK (decision IN ('допущено', 'ограничено', 'запрещено')),
    level_reason         TEXT,
    comment              TEXT    NOT NULL DEFAULT '',
    status               TEXT    NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'confirmed', 'cancelled')),
    confirmed_at         TEXT    CHECK (confirmed_at IS NULL OR confirmed_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'),
    cancel_reason        TEXT,
    CHECK (status <> 'confirmed' OR confirmed_at IS NOT NULL),
    CHECK (status <> 'draft' OR confirmed_at IS NULL),
    CHECK (status <> 'draft' OR cancel_reason IS NULL),
    CHECK (status <> 'cancelled' OR (cancel_reason IS NOT NULL AND length(cancel_reason) >= 5)),
    CHECK (confirmed_at IS NULL OR confirmed_at >= assessed_at)
);

-- 9. Баллы оценки по факторам.
CREATE TABLE IF NOT EXISTS assessment_scores (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    assessment_id INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE,
    factor_id     INTEGER NOT NULL REFERENCES risk_factors(id) ON DELETE RESTRICT,
    score         INTEGER NOT NULL CHECK (score BETWEEN 0 AND 100),
    UNIQUE (assessment_id, factor_id)
);

-- 10. Журнал статусов ВПП. Открытая запись имеет ended_at IS NULL.
CREATE TABLE IF NOT EXISTS runway_status_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    runway_id     INTEGER NOT NULL REFERENCES runways(id) ON DELETE RESTRICT,
    status        TEXT    NOT NULL CHECK (status IN ('открыта', 'ограничена', 'закрыта')),
    reason        TEXT    NOT NULL CHECK (length(trim(reason)) >= 3),
    assessment_id INTEGER REFERENCES assessments(id) ON DELETE SET NULL,
    started_at    TEXT    NOT NULL CHECK (started_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'),
    ended_at      TEXT    CHECK (ended_at IS NULL OR ended_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'),
    CHECK (ended_at IS NULL OR ended_at >= started_at)
);

-- Индексы под конкретные запросы приложения.
CREATE INDEX IF NOT EXISTS idx_assessments_date ON assessments(assessed_at);
CREATE INDEX IF NOT EXISTS idx_assessments_runway ON assessments(runway_id, status);
CREATE INDEX IF NOT EXISTS idx_assessments_level ON assessments(risk_level_id);
CREATE INDEX IF NOT EXISTS idx_surface_runway ON surface_conditions(runway_id, measured_at);
CREATE INDEX IF NOT EXISTS idx_weather_time ON weather_observations(observed_at);
CREATE INDEX IF NOT EXISTS idx_scores_assessment ON assessment_scores(assessment_id);
CREATE INDEX IF NOT EXISTS idx_status_log_runway ON runway_status_log(runway_id, started_at);

-- У ВПП не может быть двух открытых записей журнала.
CREATE UNIQUE INDEX IF NOT EXISTS ux_status_open ON runway_status_log(runway_id) WHERE ended_at IS NULL;

-- Представление 1: карточка оценки с расшифровкой семи таблиц.
CREATE VIEW IF NOT EXISTS v_assessment_details AS
SELECT
    a.id                AS assessment_id,
    a.assessment_number AS assessment_number,
    a.assessed_at       AS assessed_at,
    a.status            AS status,
    a.total_score       AS total_score,
    a.decision          AS decision,
    a.level_reason      AS level_reason,
    a.comment           AS comment,
    a.confirmed_at      AS confirmed_at,
    a.cancel_reason     AS cancel_reason,
    r.id                AS runway_id,
    r.code              AS runway_code,
    r.name              AS runway_name,
    r.length_m          AS runway_length_m,
    ac.id               AS aircraft_type_id,
    ac.icao_code        AS aircraft_icao,
    ac.name             AS aircraft_name,
    ac.category         AS aircraft_category,
    ac.landing_speed_kmh AS landing_speed_kmh,
    u.id                AS specialist_id,
    u.full_name         AS specialist_name,
    u.login             AS specialist_login,
    rl.id               AS risk_level_id,
    rl.code             AS level_code,
    rl.name             AS level_name,
    rl.color_hex        AS level_color,
    sc.id               AS surface_condition_id,
    sc.measured_at      AS measured_at,
    sc.deposit_type     AS deposit_type,
    sc.depth_mm         AS depth_mm,
    sc.friction_coefficient AS friction_coefficient,
    sc.coverage_percent AS coverage_percent,
    sc.surface_temp_c   AS surface_temp_c,
    w.id                AS observation_id,
    w.observed_at       AS observed_at,
    w.air_temp_c        AS air_temp_c,
    w.dew_point_c       AS dew_point_c,
    w.wind_direction_deg AS wind_direction_deg,
    w.wind_speed_ms     AS wind_speed_ms,
    w.crosswind_ms      AS crosswind_ms,
    w.visibility_m      AS visibility_m,
    w.precipitation_type AS precipitation_type,
    w.precipitation_intensity AS precipitation_intensity,
    w.observer_name     AS observer_name
FROM assessments a
JOIN runways r ON r.id = a.runway_id
JOIN aircraft_types ac ON ac.id = a.aircraft_type_id
JOIN users u ON u.id = a.specialist_id
JOIN risk_levels rl ON rl.id = a.risk_level_id
JOIN surface_conditions sc ON sc.id = a.surface_condition_id
JOIN weather_observations w ON w.id = sc.observation_id;

-- Представление 2: текущий статус ВПП и последняя подтверждённая оценка.
CREATE VIEW IF NOT EXISTS v_runway_current_status AS
WITH last_confirmed AS (
    SELECT
        a.runway_id,
        a.id AS assessment_id,
        a.assessment_number,
        a.total_score,
        a.assessed_at,
        a.confirmed_at,
        rl.name AS level_name
    FROM assessments a
    JOIN risk_levels rl ON rl.id = a.risk_level_id
    WHERE a.status = 'confirmed'
      AND NOT EXISTS (
          SELECT 1
          FROM assessments b
          WHERE b.runway_id = a.runway_id
            AND b.status = 'confirmed'
            AND (b.confirmed_at > a.confirmed_at
                 OR (b.confirmed_at = a.confirmed_at AND b.id > a.id))
      )
)
SELECT
    r.id            AS runway_id,
    r.code          AS runway_code,
    r.name          AS runway_name,
    r.length_m      AS length_m,
    r.width_m       AS width_m,
    r.surface_type  AS surface_type,
    r.is_active     AS is_active,
    COALESCE(l.status, 'не определён') AS status,
    l.reason        AS status_reason,
    l.started_at    AS status_started_at,
    l.assessment_id AS status_assessment_id,
    lc.assessment_id AS last_confirmed_id,
    lc.assessment_number AS last_confirmed_number,
    lc.total_score  AS last_confirmed_score,
    lc.level_name   AS last_confirmed_level,
    lc.assessed_at  AS last_confirmed_at
FROM runways r
LEFT JOIN runway_status_log l
       ON l.runway_id = r.id AND l.ended_at IS NULL
LEFT JOIN last_confirmed lc
       ON lc.runway_id = r.id;

-- Триггер 1: балл не больше максимального балла фактора.
CREATE TRIGGER IF NOT EXISTS trg_scores_max
BEFORE INSERT ON assessment_scores
FOR EACH ROW
WHEN NEW.score < 0
  OR NEW.score > (SELECT max_score FROM risk_factors WHERE id = NEW.factor_id)
BEGIN
    SELECT RAISE(ABORT, 'Балл фактора выходит за допустимый диапазон');
END;

-- Триггер 2: состояние покрытия относится к той же ВПП, что и оценка.
CREATE TRIGGER IF NOT EXISTS trg_assessment_surface_runway
BEFORE INSERT ON assessments
FOR EACH ROW
WHEN NEW.surface_condition_id IS NOT NULL
 AND (SELECT runway_id FROM surface_conditions WHERE id = NEW.surface_condition_id) <> NEW.runway_id
BEGIN
    SELECT RAISE(ABORT, 'Состояние покрытия относится к другой ВПП');
END;

-- Триггер 3: подтверждённая или отменённая оценка не редактируется,
-- кроме перевода подтверждённой оценки в отменённую.
CREATE TRIGGER IF NOT EXISTS trg_assessment_frozen
BEFORE UPDATE ON assessments
FOR EACH ROW
WHEN OLD.status IN ('confirmed', 'cancelled')
 AND NOT (OLD.status = 'confirmed' AND NEW.status = 'cancelled')
BEGIN
    SELECT RAISE(ABORT, 'Подтверждённая или отменённая оценка не редактируется');
END;
