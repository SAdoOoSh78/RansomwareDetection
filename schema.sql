-- REWS database

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS app_user (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- folders
CREATE TABLE IF NOT EXISTS watched_folder (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id  INTEGER NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    path     TEXT NOT NULL UNIQUE,
    label    TEXT,
    status   TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'unreadable')),
    added_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- file changes
CREATE TABLE IF NOT EXISTS file_event (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    folder_id   INTEGER NOT NULL REFERENCES watched_folder(id) ON DELETE CASCADE,
    file_path   TEXT NOT NULL,
    file_name   TEXT NOT NULL,
    event_type  TEXT NOT NULL CHECK (event_type IN ('created', 'modified', 'deleted', 'renamed')),
    occurred_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f', 'now'))
);
CREATE INDEX IF NOT EXISTS idx_file_event_time ON file_event(occurred_at);

-- alerts
CREATE TABLE IF NOT EXISTS alert (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    folder_id      INTEGER NOT NULL REFERENCES watched_folder(id) ON DELETE CASCADE,
    level          TEXT NOT NULL CHECK (level IN ('Warning', 'Critical')),
    reason         TEXT NOT NULL,
    change_count   INTEGER NOT NULL,
    window_seconds INTEGER NOT NULL,
    status         TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'acknowledged')),
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

-- which files belong to which alert
CREATE TABLE IF NOT EXISTS alert_event (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id INTEGER NOT NULL REFERENCES alert(id) ON DELETE CASCADE,
    event_id INTEGER NOT NULL REFERENCES file_event(id) ON DELETE CASCADE,
    UNIQUE (alert_id, event_id)
);

-- settings (folder_id empty = for all folders)
CREATE TABLE IF NOT EXISTS setting (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    folder_id     INTEGER REFERENCES watched_folder(id) ON DELETE CASCADE,
    setting_key   TEXT NOT NULL,
    setting_value TEXT NOT NULL,
    updated_at    TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_setting_global ON setting(setting_key) WHERE folder_id IS NULL;

-- default values
INSERT OR IGNORE INTO app_user (id, name) VALUES (1, 'Local user');
INSERT OR IGNORE INTO setting (setting_key, setting_value) VALUES
    ('time_window_seconds', '5'),
    ('warning_limit',       '20'),
    ('critical_limit',      '40'),
    ('bad_extensions',      '.locked,.encrypted,.crypt');
