-- SQLite schema; private runtime state, never a published artifact.
CREATE TABLE IF NOT EXISTS channel_options (
    channel TEXT PRIMARY KEY, enabled INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS channel_bindings (
    id TEXT PRIMARY KEY, channel TEXT NOT NULL, sender TEXT NOT NULL,
    conversation TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0,
    code_hash TEXT NOT NULL, expires REAL NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
    permissions TEXT NOT NULL DEFAULT '[]', sources TEXT NOT NULL DEFAULT '[]',
    severities TEXT NOT NULL DEFAULT '[]', libraries TEXT NOT NULL DEFAULT '[]',
    templates TEXT NOT NULL DEFAULT '[]', revision INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL, watermark INTEGER NOT NULL DEFAULT 0,
    UNIQUE(channel,sender,conversation)
);
CREATE TABLE IF NOT EXISTS channel_inbound (
    channel TEXT NOT NULL, message_id TEXT NOT NULL, created REAL NOT NULL,
    PRIMARY KEY(channel,message_id)
);
CREATE TABLE IF NOT EXISTS channel_confirmations (
    code_hash TEXT PRIMARY KEY, binding_id TEXT NOT NULL, revision INTEGER NOT NULL,
    action TEXT NOT NULL, expires REAL NOT NULL, consumed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS channel_requests (
    id TEXT PRIMARY KEY, binding_id TEXT NOT NULL, grant_revision INTEGER NOT NULL, action TEXT NOT NULL,
    status TEXT NOT NULL, kind TEXT NOT NULL DEFAULT '', task_id TEXT NOT NULL DEFAULT '',
    response TEXT NOT NULL DEFAULT '', cancel_requested INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL, updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS channel_outbox (
    id TEXT PRIMARY KEY, binding_id TEXT NOT NULL, grant_revision INTEGER NOT NULL, event_key TEXT NOT NULL,
    text TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0, due REAL NOT NULL, expires REAL NOT NULL,
    created REAL NOT NULL, updated REAL NOT NULL, UNIQUE(binding_id,event_key)
);
CREATE INDEX IF NOT EXISTS channel_outbox_pending ON channel_outbox(status,due);
CREATE INDEX IF NOT EXISTS channel_requests_binding ON channel_requests(binding_id,created);
CREATE TABLE IF NOT EXISTS channel_state (
    key TEXT PRIMARY KEY, value TEXT NOT NULL
);
