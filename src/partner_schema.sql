-- CR-03 additive tables for partner institution access.
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS institutions (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);
CREATE TABLE IF NOT EXISTS partner_accounts (
    id TEXT PRIMARY KEY,
    institution_id TEXT NOT NULL REFERENCES institutions(id),
    identity_subject TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS document_share_grants (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES proposal_documents(id),
    proposal_id TEXT NOT NULL REFERENCES proposals(id),
    partner_account_id TEXT NOT NULL REFERENCES partner_accounts(id),
    institution_id TEXT NOT NULL REFERENCES institutions(id),
    share_scope TEXT NOT NULL DEFAULT 'INSTITUTION' CHECK (share_scope IN ('ACCOUNT', 'INSTITUTION')),
    granted_by TEXT NOT NULL REFERENCES users(id),
    granted_at TEXT NOT NULL,
    revoked_by TEXT REFERENCES users(id),
    revoked_at TEXT,
    CHECK ((revoked_at IS NULL AND revoked_by IS NULL) OR (revoked_at IS NOT NULL AND revoked_by IS NOT NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_document_share
    ON document_share_grants(document_id, partner_account_id) WHERE revoked_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_partner_active_shares
    ON document_share_grants(partner_account_id, revoked_at, granted_at);
CREATE INDEX IF NOT EXISTS idx_document_share_history
    ON document_share_grants(document_id, granted_at);
CREATE TABLE IF NOT EXISTS partner_access_events (
    id TEXT PRIMARY KEY,
    partner_account_id TEXT NOT NULL REFERENCES partner_accounts(id),
    document_id TEXT REFERENCES proposal_documents(id),
    grant_id TEXT REFERENCES document_share_grants(id),
    event_type TEXT NOT NULL CHECK (event_type IN ('document.listed', 'document.downloaded', 'document.denied')),
    outcome TEXT NOT NULL CHECK (outcome IN ('SUCCESS', 'DENIED')),
    occurred_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_partner_access_history ON partner_access_events(partner_account_id, occurred_at);
