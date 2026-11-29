-- Additive project lifecycle support for monitoring, controlled change, and closure.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS institutional_role_assignments (
    user_id TEXT NOT NULL REFERENCES users(id),
    role TEXT NOT NULL CHECK (role IN ('FINANCE_REPRESENTATIVE','DEPARTMENT_APPROVER','COMPLIANCE_REPRESENTATIVE','SENIOR_MANAGEMENT','IT_SERVICES','PROJECT_STAKEHOLDER')),
    is_primary INTEGER NOT NULL DEFAULT 1 CHECK (is_primary IN (0,1)),
    assigned_at TEXT NOT NULL,
    PRIMARY KEY (user_id,role)
);

CREATE TABLE IF NOT EXISTS proposal_review_steps (
    id TEXT PRIMARY KEY,
    proposal_id TEXT NOT NULL REFERENCES proposals(id),
    proposal_version_id TEXT NOT NULL REFERENCES proposal_versions(id),
    review_type TEXT NOT NULL CHECK (review_type IN ('FINANCE','ACADEMIC','ETHICS')),
    assigned_role TEXT NOT NULL,
    assigned_to TEXT REFERENCES users(id),
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','APPROVED','REJECTED','CHANGES_REQUIRED')),
    notes TEXT NOT NULL DEFAULT '',
    assigned_at TEXT NOT NULL,
    reviewed_by TEXT REFERENCES users(id),
    reviewed_at TEXT,
    UNIQUE (proposal_id,proposal_version_id,review_type)
);
CREATE INDEX IF NOT EXISTS idx_review_queue ON proposal_review_steps(assigned_role,status,assigned_at);

CREATE TABLE IF NOT EXISTS proposal_submission_events (
    id TEXT PRIMARY KEY,
    proposal_id TEXT NOT NULL REFERENCES proposals(id),
    proposal_version_id TEXT NOT NULL REFERENCES proposal_versions(id),
    sponsor TEXT NOT NULL,
    external_reference TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    recorded_by TEXT NOT NULL REFERENCES users(id),
    submitted_at TEXT NOT NULL
);

-- Institutional authorization is a separate, version-scoped gate before sponsor submission.
CREATE TABLE IF NOT EXISTS proposal_institutional_authorizations (
    id TEXT PRIMARY KEY,
    proposal_id TEXT NOT NULL REFERENCES proposals(id),
    proposal_version_id TEXT NOT NULL REFERENCES proposal_versions(id),
    authorized_by TEXT NOT NULL REFERENCES users(id),
    authorized_at TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    UNIQUE (proposal_id, proposal_version_id)
);

CREATE TABLE IF NOT EXISTS sponsor_clarifications (
    id TEXT PRIMARY KEY,
    proposal_id TEXT NOT NULL REFERENCES proposals(id),
    proposal_version_id TEXT NOT NULL REFERENCES proposal_versions(id),
    question TEXT NOT NULL,
    due_date TEXT,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','RESPONDED','CLOSED')),
    response TEXT NOT NULL DEFAULT '',
    recorded_by TEXT NOT NULL REFERENCES users(id),
    recorded_at TEXT NOT NULL,
    responded_by TEXT REFERENCES users(id),
    responded_at TEXT
);

CREATE TABLE IF NOT EXISTS project_state (
    project_id TEXT PRIMARY KEY REFERENCES funded_projects(id),
    scope_text TEXT NOT NULL DEFAULT '',
    schedule_json TEXT NOT NULL DEFAULT '{}',
    team_json TEXT NOT NULL DEFAULT '[]',
    budget REAL,
    review_required INTEGER NOT NULL DEFAULT 0 CHECK (review_required IN (0,1)),
    updated_by TEXT NOT NULL REFERENCES users(id),
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_memberships (
    project_id TEXT NOT NULL REFERENCES funded_projects(id),
    user_id TEXT NOT NULL REFERENCES users(id),
    relationship TEXT NOT NULL DEFAULT 'STAKEHOLDER' CHECK (relationship IN ('STAKEHOLDER')),
    assigned_by TEXT NOT NULL REFERENCES users(id),
    assigned_at TEXT NOT NULL,
    PRIMARY KEY (project_id,user_id)
);
CREATE INDEX IF NOT EXISTS idx_project_members_user ON project_memberships(user_id,project_id);

CREATE TABLE IF NOT EXISTS project_milestones (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES funded_projects(id),
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    due_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PLANNED' CHECK (status IN ('PLANNED','IN_PROGRESS','COMPLETED','CANCELLED')),
    required INTEGER NOT NULL DEFAULT 1 CHECK (required IN (0,1)),
    created_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    completed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_project_milestones_due ON project_milestones(project_id,due_date,status);

CREATE TABLE IF NOT EXISTS project_important_dates (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES funded_projects(id),
    title TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('REPORTING','SPONSOR','INSTITUTIONAL','OTHER')),
    due_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','COMPLETED','CANCELLED')),
    created_by TEXT NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    completed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_project_dates_due ON project_important_dates(project_id,due_date,status);

CREATE TABLE IF NOT EXISTS project_changes (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES funded_projects(id),
    change_type TEXT NOT NULL CHECK (change_type IN ('SCOPE','SCHEDULE','TEAM','BUDGET')),
    original_json TEXT NOT NULL,
    proposed_json TEXT NOT NULL,
    requires_rereview INTEGER NOT NULL DEFAULT 0 CHECK (requires_rereview IN (0,1)),
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','APPROVED','REJECTED')),
    submitted_by TEXT NOT NULL REFERENCES users(id),
    submitted_at TEXT NOT NULL,
    reviewed_by TEXT REFERENCES users(id),
    reviewed_at TEXT,
    review_notes TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_project_changes_project ON project_changes(project_id,submitted_at);

CREATE TABLE IF NOT EXISTS project_audit_events (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES funded_projects(id),
    actor_id TEXT NOT NULL REFERENCES users(id),
    event_type TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    details_json TEXT NOT NULL,
    occurred_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_project_audit_history ON project_audit_events(project_id,occurred_at);
CREATE TRIGGER IF NOT EXISTS project_audit_events_no_update BEFORE UPDATE ON project_audit_events
BEGIN SELECT RAISE(ABORT, 'project audit events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS project_audit_events_no_delete BEFORE DELETE ON project_audit_events
BEGIN SELECT RAISE(ABORT, 'project audit events are append-only'); END;

CREATE TABLE IF NOT EXISTS project_closures (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL UNIQUE REFERENCES funded_projects(id),
    readiness_json TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    closed_by TEXT NOT NULL REFERENCES users(id),
    closed_at TEXT NOT NULL
);
