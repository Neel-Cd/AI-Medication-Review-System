-- Database schema. Safe to run many times (IF NOT EXISTS).
-- Privacy: there are NO patient name, age, ID or free-text note columns on purpose.

CREATE TABLE IF NOT EXISTS reviews (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    language   TEXT NOT NULL DEFAULT 'en',
    source     TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('manual', 'upload'))
);

CREATE TABLE IF NOT EXISTS medicines (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    review_id       INTEGER NOT NULL REFERENCES reviews(id) ON DELETE CASCADE,
    raw_name        TEXT NOT NULL CHECK (length(trim(raw_name)) > 0),
    normalized_name TEXT,
    rxcui           TEXT,
    strength        TEXT,
    frequency       TEXT,
    duration        TEXT,
    confidence      TEXT NOT NULL DEFAULT 'Uncertain'
                    CHECK (confidence IN ('Verified', 'Possible', 'Uncertain'))
);

CREATE INDEX IF NOT EXISTS idx_medicines_review ON medicines(review_id);
