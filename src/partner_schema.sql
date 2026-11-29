-- CR-03 additive tables for partner institution access.
PRAGMA foreign_keys = ON;
-- Funded-project records are created only after E3 verification. Deliverable
-- metadata is project-specific; immutable PDF bytes reuse the private document store.
CREATE TABLE IF NOT EXISTS funded_projects (
    id TEXT PRIMARY KEY,
    proposal_id TEXT NOT NULL UNIQUE REFERENCES proposals(id),
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'CLOSED')),
    activated_by TEXT NOT NULL REFERENCES users(id),
    activated_at TEXT NOT NULL,
    accepted_version_id TEXT REFERENCES proposal_versions(id)
);
CREATE TABLE IF NOT EXISTS project_deliverables (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES funded_projects(id),
    document_id TEXT NOT NULL REFERENCES proposal_documents(id),
    title TEXT NOT NULL,
    due_date TEXT,
    created_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    UNIQUE(project_id, document_id)
);
CREATE INDEX IF NOT EXISTS idx_project_deliverables_project ON project_deliverables(project_id, created_at);

CREATE TABLE IF NOT EXISTS sponsor_decisions (
    id TEXT PRIMARY KEY,
    proposal_id TEXT NOT NULL REFERENCES proposals(id),
    proposal_version_id TEXT NOT NULL REFERENCES proposal_versions(id),
    outcome TEXT NOT NULL CHECK (outcome IN ('AWARDED', 'DECLINED', 'REVISION_REQUESTED')),
    notes TEXT NOT NULL DEFAULT '',
    recorded_by TEXT NOT NULL REFERENCES users(id),
    recorded_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sponsor_decisions_proposal ON sponsor_decisions(proposal_id, recorded_at);

CREATE TABLE IF NOT EXISTS project_deliverable_records (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES funded_projects(id),
    title TEXT NOT NULL,
    due_date TEXT,
    created_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS project_deliverable_versions (
    id TEXT PRIMARY KEY,
    deliverable_id TEXT NOT NULL REFERENCES project_deliverable_records(id),
    version INTEGER NOT NULL CHECK (version > 0),
    storage_key TEXT NOT NULL UNIQUE,
    original_filename TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    content_type TEXT NOT NULL CHECK (content_type = 'application/pdf'),
    size_bytes INTEGER NOT NULL CHECK (size_bytes > 0),
    uploaded_by TEXT NOT NULL REFERENCES users(id),
    uploaded_at TEXT NOT NULL,
    UNIQUE(deliverable_id, version)
);
CREATE TABLE IF NOT EXISTS project_deliverable_share_grants (
    id TEXT PRIMARY KEY,
    deliverable_version_id TEXT NOT NULL REFERENCES project_deliverable_versions(id),
    partner_account_id TEXT NOT NULL REFERENCES partner_accounts(id),
    institution_id TEXT NOT NULL REFERENCES institutions(id),
    share_scope TEXT NOT NULL DEFAULT 'INSTITUTION' CHECK (share_scope IN ('ACCOUNT', 'INSTITUTION')),
    granted_by TEXT NOT NULL REFERENCES users(id),
    granted_at TEXT NOT NULL,
    revoked_by TEXT REFERENCES users(id),
    revoked_at TEXT,
    CHECK ((revoked_at IS NULL AND revoked_by IS NULL) OR (revoked_at IS NOT NULL AND revoked_by IS NOT NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_project_deliverable_share
    ON project_deliverable_share_grants(deliverable_version_id, institution_id) WHERE revoked_at IS NULL;
CREATE TABLE IF NOT EXISTS project_deliverable_access_events (
    id TEXT PRIMARY KEY,
    partner_account_id TEXT NOT NULL REFERENCES partner_accounts(id),
    deliverable_version_id TEXT REFERENCES project_deliverable_versions(id),
    grant_id TEXT REFERENCES project_deliverable_share_grants(id),
    event_type TEXT NOT NULL CHECK (event_type IN ('deliverable.listed', 'deliverable.downloaded', 'deliverable.denied')),
    outcome TEXT NOT NULL CHECK (outcome IN ('SUCCESS', 'DENIED')),
    occurred_at TEXT NOT NULL
);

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
