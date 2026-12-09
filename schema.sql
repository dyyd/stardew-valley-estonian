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
CREATE TABLE image_feedback (
    id INTEGER PRIMARY KEY,
    area TEXT NOT NULL,
    action TEXT NOT NULL,      -- approve | changes | keep | defer | pending | comment | reply
    choice TEXT,               -- approve: JSON {"page", "file", "label"} of the chosen candidate (null: a text only)
    text TEXT,                 -- approve: the Estonian text chosen; others: the comment
    parent INTEGER REFERENCES image_feedback(id),
    reviewer TEXT,             -- owner-review (the tool), decisions.json (imported), or an agent's name
    meta TEXT,                 -- JSON: e.g. the original decisions.json entry and its key
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved TEXT,             -- when it was closed (NULL: open)
    resolved_by TEXT,
    resolution TEXT
);
CREATE INDEX image_feedback_area ON image_feedback(area);
CREATE TABLE image_texts (
    string_id INTEGER PRIMARY KEY REFERENCES strings(id) ON DELETE CASCADE,
    status TEXT NOT NULL,      -- in_pack | approved | wip | deferred | keep | todo (sdvet.review.images.STATUSES)
    source TEXT,               -- where the Estonian comes from: recipe | transcription | review-tool | e2-recipe | ...
    regions TEXT NOT NULL DEFAULT '[]',  -- JSON list of the inventory region ids of the area
    why TEXT NOT NULL DEFAULT '[]',      -- JSON list: the Images tab's reasons for the status
    synced TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE image_fingerprints (
    key TEXT PRIMARY KEY,      -- the piece: "<target>@x,y,w,h" or "LanguageButton"
    card TEXT,                 -- the Images tab card (images.json area id) it belongs to
    file TEXT,                 -- the packaged PNG (Text_<id>.png, ...)
    fingerprint TEXT NOT NULL, -- update_check.pixel_hash of its pixels
    recipe TEXT, engine TEXT, fonts TEXT, source TEXT,  -- what it was built from (hashes)
    approved TEXT,             -- YYYY-MM-DD
    approved_by TEXT           -- owner-review, an agent, or "seed: ..."
);
CREATE TABLE consistency_decisions (
    id INTEGER PRIMARY KEY,
    group_key TEXT NOT NULL,   -- "seg:<en_key>" (sdvet.segments) or "line:<line_key>" (identical lines)
    action TEXT NOT NULL,      -- canonical | accept | phrase | reopen
    text TEXT,                 -- canonical/phrase: the Estonian chosen
    en TEXT,                   -- the English segment, as shown
    rows TEXT NOT NULL DEFAULT '[]',     -- JSON list of "asset:key" of the members when decided
    reason TEXT,
    applied TEXT,              -- JSON {"edited": [row ids], "image_requests": [image_feedback ids]}
    reviewer TEXT,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX consistency_decisions_key ON consistency_decisions(group_key);
CREATE TABLE image_picks (
    card TEXT PRIMARY KEY,     -- the Images tab card id
    sources TEXT NOT NULL,     -- JSON [{"region", "recipe", "option", "text"}]: E2 recipe region, its n-th recipe of
                               -- that region, the option's position, the option's Estonian text
    feedback INTEGER,          -- the image_feedback row of the pick
    picked TEXT,               -- YYYY-MM-DD
    picked_by TEXT
);
