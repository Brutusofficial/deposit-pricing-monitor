-- Raw and clean data live in separate tables. Raw is append-only: it is the evidence of
-- what TCMB published and when. Clean is rebuilt from raw every time, so any cleaning rule
-- can be changed later without downloading the data again.

CREATE TABLE IF NOT EXISTS series (
    id        TEXT PRIMARY KEY,
    code      TEXT NOT NULL UNIQUE,
    label     TEXT NOT NULL,
    frequency TEXT NOT NULL CHECK (frequency IN ('daily', 'weekly', 'monthly')),
    basis     TEXT NOT NULL CHECK (basis IN ('compound', 'simple', 'index', 'change'))
);

-- A new row is added only when a value is new or differs from the last one stored,
-- so two rows for the same day mean that TCMB revised the figure.
CREATE TABLE IF NOT EXISTS raw_observations (
    series_id  TEXT NOT NULL REFERENCES series (id),
    day_text   TEXT NOT NULL,
    value_text TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (series_id, day_text, fetched_at)
);

CREATE TABLE IF NOT EXISTS observations (
    series_id TEXT NOT NULL REFERENCES series (id),
    day       TEXT NOT NULL,              -- ISO date, first of the month for monthly series
    value     REAL NOT NULL,
    PRIMARY KEY (series_id, day)
);

-- severity 'error': the value was left out of the clean table.
-- severity 'warning': the value was kept, but a person should look at it.
CREATE TABLE IF NOT EXISTS quality_issues (
    series_id TEXT NOT NULL,
    day       TEXT NOT NULL,
    rule      TEXT NOT NULL,
    severity  TEXT NOT NULL CHECK (severity IN ('error', 'warning')),
    detail    TEXT NOT NULL
);

-- One row per change of the one-week repo rate, from the day it took effect.
CREATE TABLE IF NOT EXISTS policy_rate (
    effective_date TEXT PRIMARY KEY,
    rate           REAL NOT NULL
);
