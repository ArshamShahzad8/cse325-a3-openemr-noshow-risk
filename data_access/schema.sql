-- SQLite simulation of the OpenEMR tables this prototype touches.
-- openemr_postcalendar_events keeps OpenEMR's column names (subset).
-- pc_apptstatus codes used (OpenEMR list "apptstat"):
--   '-' none/scheduled, '@' arrived, '>' checked out, '?' no show, 'x' cancelled
-- pc_time is the record creation timestamp (when the booking was made).
-- No patient names, phones or other identifiers are stored here; pc_pid is an opaque id.
-- pc_hometext (free text) may contain anything; scheduler/privacy_filter.py strips it.

CREATE TABLE IF NOT EXISTS openemr_postcalendar_events (
    pc_eid        INTEGER PRIMARY KEY AUTOINCREMENT,
    pc_pid        TEXT    NOT NULL,                 -- patient id
    pc_aid        TEXT    NOT NULL,                 -- provider id
    pc_eventDate  TEXT    NOT NULL,                 -- YYYY-MM-DD
    pc_startTime  TEXT    NOT NULL,                 -- HH:MM:SS
    pc_time       TEXT    NOT NULL,                 -- YYYY-MM-DD HH:MM:SS (booking created)
    pc_apptstatus TEXT    NOT NULL DEFAULT '-',
    pc_hometext   TEXT    NOT NULL DEFAULT ''      -- free-text comment; NEVER sent to the AI
);

CREATE INDEX IF NOT EXISTS idx_events_pid_date ON openemr_postcalendar_events (pc_pid, pc_eventDate);
CREATE INDEX IF NOT EXISTS idx_events_aid_date ON openemr_postcalendar_events (pc_aid, pc_eventDate);

-- One row per scoring attempt (AI score or rule fallback).
CREATE TABLE IF NOT EXISTS noshow_risk_prediction (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id     TEXT    NOT NULL,
    pc_eid         INTEGER NOT NULL REFERENCES openemr_postcalendar_events (pc_eid),
    score          REAL,                            -- NULL when the rule fallback was used
    band           TEXT    NOT NULL CHECK (band IN ('LOW', 'MEDIUM', 'HIGH')),
    source         TEXT    NOT NULL CHECK (source IN ('AI', 'RULE')),
    model_version  TEXT,
    latency_ms     REAL,
    fallback_used  INTEGER NOT NULL DEFAULT 0,
    needs_review   INTEGER NOT NULL DEFAULT 0,
    reminder_priority TEXT NOT NULL DEFAULT 'STANDARD'
                   CHECK (reminder_priority IN ('STANDARD', 'PRIORITY')),
    created_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    CHECK (score IS NULL OR (score >= 0 AND score <= 1))
);

CREATE INDEX IF NOT EXISTS idx_prediction_eid ON noshow_risk_prediction (pc_eid);

-- Scores close to a band threshold are queued for human review.
CREATE TABLE IF NOT EXISTS ai_review_log (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    prediction_id  INTEGER NOT NULL REFERENCES noshow_risk_prediction (id),
    pc_eid         INTEGER NOT NULL,
    reason         TEXT    NOT NULL,
    reviewer_id    TEXT,
    decision       TEXT,                            -- NULL until reviewed
    created_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    reviewed_at    TEXT
);

-- A session = one provider, one date, one half-day (AM before 12:00, PM after).
-- UNIQUE enforces the cap of 1 overbooking suggestion per session.
CREATE TABLE IF NOT EXISTS overbooking_suggestion (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    pc_aid         TEXT    NOT NULL,
    session_date   TEXT    NOT NULL,
    session_part   TEXT    NOT NULL CHECK (session_part IN ('AM', 'PM')),
    high_count     INTEGER NOT NULL,
    status         TEXT    NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'ACCEPTED', 'REJECTED')),
    created_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (pc_aid, session_date, session_part)
);

-- Security/privacy incidents that need review by an administrator (A1 failure scenario F6).
-- field_names holds NAMES only, never values.
CREATE TABLE IF NOT EXISTS admin_incident (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    kind           TEXT    NOT NULL,
    request_id     TEXT,
    field_names    TEXT    NOT NULL DEFAULT '',
    status         TEXT    NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'CLOSED')),
    reviewed_by    TEXT,
    created_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    reviewed_at    TEXT
);

CREATE TABLE IF NOT EXISTS risk_policy_settings (
    setting_key    TEXT PRIMARY KEY,
    setting_value  REAL NOT NULL,
    updated_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

INSERT OR IGNORE INTO risk_policy_settings (setting_key, setting_value) VALUES
    ('medium_threshold', 0.20),
    ('high_threshold', 0.45),
    ('review_margin', 0.05),
    ('overbook_min_high', 2),
    ('overbook_cap_per_session', 1);

CREATE TABLE IF NOT EXISTS ai_model_version (
    version        TEXT PRIMARY KEY,
    model_type     TEXT NOT NULL,
    artifact_path  TEXT,
    metrics_path   TEXT,
    is_active      INTEGER NOT NULL DEFAULT 0,
    registered_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
