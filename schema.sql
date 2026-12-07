CREATE TABLE strings (
    id INTEGER PRIMARY KEY,
    asset TEXT NOT NULL,
    key TEXT NOT NULL,
    en TEXT NOT NULL,
    en_hash TEXT NOT NULL,
    sources TEXT NOT NULL DEFAULT '{}',   -- {"de": ..., "ru": ..., "fr": ...} official lines
    speaker TEXT,
    grp TEXT,
    max_len INTEGER,
    status TEXT NOT NULL DEFAULT 'pending', -- pending | done | reviewed
    UNIQUE (asset, key)
);
CREATE TABLE candidates (
    id INTEGER PRIMARY KEY,
    string_id INTEGER NOT NULL REFERENCES strings(id) ON DELETE CASCADE,
    engine TEXT NOT NULL,      -- tartunlp | grok | translategemma
    source TEXT NOT NULL,      -- language the draft was made from: eng | ger | rus | multi
    text TEXT NOT NULL,        -- unmasked Estonian
    problems TEXT NOT NULL DEFAULT '[]',
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE scores (
    string_id INTEGER NOT NULL REFERENCES strings(id) ON DELETE CASCADE,
    candidate_id INTEGER NOT NULL DEFAULT 0,  -- 0 = score for the row as a whole
    signal TEXT NOT NULL,
    value REAL NOT NULL,
    PRIMARY KEY (string_id, candidate_id, signal)
);
CREATE TABLE reviews (
    id INTEGER PRIMARY KEY,
    string_id INTEGER NOT NULL REFERENCES strings(id) ON DELETE CASCADE,
    action TEXT NOT NULL,      -- accept | pick | edit | flag
    text TEXT,
    needed_edit INTEGER,
    naturalness INTEGER,       -- 1-5 calibration label
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
, reviewer TEXT);
CREATE TABLE glossary (
    id INTEGER PRIMARY KEY,
    term_en TEXT NOT NULL,
    asset TEXT NOT NULL,
    key TEXT NOT NULL,
    de TEXT,
    ru TEXT,
    et_candidates TEXT NOT NULL DEFAULT '[]',  -- [{"text": ..., "sources": ["eng", ...]}]
    et_final TEXT,
    status TEXT NOT NULL DEFAULT 'candidate',  -- candidate | approved | rejected
    UNIQUE (asset, key)
);
CREATE INDEX reviews_string ON reviews(string_id);
CREATE INDEX candidates_string ON candidates(string_id);
