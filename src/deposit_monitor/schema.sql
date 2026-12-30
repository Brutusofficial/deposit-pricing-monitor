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

-- Every attempt of the language model is kept, also the rejected ones, with the reasons.
CREATE TABLE IF NOT EXISTS notes (
    id         INTEGER PRIMARY KEY,
    week       TEXT NOT NULL,
    created_at TEXT NOT NULL,
    model      TEXT NOT NULL,
    attempt    INTEGER NOT NULL,
    status     TEXT NOT NULL CHECK (status IN ('published', 'rejected')),
    raw_answer TEXT NOT NULL,
    issues     TEXT NOT NULL               -- JSON list
);

-- Views are dropped and created again on every connection, so editing one is enough.

-- One row per week. Deposit and loan figures describe the week ending on that Friday, so
-- the daily money market rates are averaged over the same seven days.
DROP VIEW IF EXISTS weekly;
CREATE VIEW weekly AS
SELECT
    d.day,
    MAX(CASE WHEN w.series_id = 'deposit_1m' THEN w.value END)      AS deposit_1m,
    MAX(CASE WHEN w.series_id = 'deposit_3m' THEN w.value END)      AS deposit_3m,
    MAX(CASE WHEN w.series_id = 'deposit_6m' THEN w.value END)      AS deposit_6m,
    MAX(CASE WHEN w.series_id = 'deposit_12m' THEN w.value END)     AS deposit_12m,
    MAX(CASE WHEN w.series_id = 'loan_commercial' THEN w.value END) AS loan_commercial,
    (SELECT AVG(o.value) FROM observations o
      WHERE o.series_id = 'funding_cost'
        AND o.day > date(d.day, '-7 days') AND o.day <= d.day)      AS funding_cost,
    (SELECT AVG(o.value) FROM observations o
      WHERE o.series_id = 'tlref'
        AND o.day > date(d.day, '-7 days') AND o.day <= d.day)      AS tlref,
    (SELECT p.rate FROM policy_rate p
      WHERE p.effective_date <= d.day
      ORDER BY p.effective_date DESC LIMIT 1)                       AS policy_rate,
    -- Only inflation figures already published in that week: month m comes out around the
    -- 3rd of the next month, so it is used from the 6th on. This avoids look-ahead.
    (SELECT i.yearly FROM inflation i
      WHERE date(i.day, '+1 month', '+5 days') <= d.day
      ORDER BY i.day DESC LIMIT 1)                                  AS inflation,
    (SELECT o.value FROM observations o
      WHERE o.series_id = 'cpi_expected_12m' AND date(o.day, '+1 month') <= d.day
      ORDER BY o.day DESC LIMIT 1)                                  AS expected_inflation
FROM (SELECT DISTINCT day FROM observations WHERE series_id = 'deposit_3m') d
JOIN observations w ON w.day = d.day
GROUP BY d.day;

-- Annual inflation: this month's price index against the same month a year ago.
DROP VIEW IF EXISTS inflation;
CREATE VIEW inflation AS
SELECT now.day, (now.value / past.value - 1) * 100 AS yearly
FROM observations now
JOIN observations past
  ON past.series_id = 'cpi' AND past.day = date(now.day, '-1 year')
WHERE now.series_id = 'cpi';
