from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator

class Database:
    def __init__(self, path: str | Path):
        self.path = str(path)

    def connect(self) -> sqlite3.Connection:
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def initialize(self) -> None:
        schema_path = Path(__file__).with_name("schema.sql")
        connection = self.connect()
        try:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(schema_path.read_text(encoding="utf-8"))
            requirement_columns = {row["name"] for row in connection.execute("PRAGMA table_info(opportunity_document_requirements)")}
            if "active" not in requirement_columns:
                connection.execute("ALTER TABLE opportunity_document_requirements ADD COLUMN active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))")
            opportunity_columns = {row["name"] for row in connection.execute("PRAGMA table_info(opportunities)")}
            if "description" not in opportunity_columns:
                connection.execute("ALTER TABLE opportunities ADD COLUMN description TEXT NOT NULL DEFAULT ''")
            opportunity_columns = {row["name"] for row in connection.execute("PRAGMA table_info(opportunities)")}
            if "status" not in opportunity_columns:
                connection.execute("ALTER TABLE opportunities ADD COLUMN status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'CLOSED'))")
            if "created_by" not in opportunity_columns:
                connection.execute("ALTER TABLE opportunities ADD COLUMN created_by TEXT REFERENCES users(id)")
            verification_columns = {row["name"]: row for row in connection.execute("PRAGMA table_info(document_verifications)")}
            due_date_column = verification_columns.get("due_date")
            if due_date_column is not None and due_date_column["notnull"]:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute("ALTER TABLE document_verifications RENAME TO document_verifications_old")
                connection.execute("""CREATE TABLE document_verifications (
                    proposal_id TEXT PRIMARY KEY REFERENCES proposals(id),
                    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'COMPLETE', 'CHANGES_REQUIRED')),
                    due_date TEXT, notes TEXT NOT NULL DEFAULT '', updated_by TEXT REFERENCES users(id), updated_at TEXT NOT NULL)""")
                connection.execute("INSERT INTO document_verifications SELECT * FROM document_verifications_old")
                connection.execute("DROP TABLE document_verifications_old")
                connection.commit()
            proposal_table = connection.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='proposals'").fetchone()
            if proposal_table and "VERIFIED" not in proposal_table["sql"]:
                connection.execute("PRAGMA foreign_keys = OFF")
                connection.execute("BEGIN IMMEDIATE")
                try:
                    connection.execute("""CREATE TABLE proposals_replacement (
                        id TEXT PRIMARY KEY, opportunity_id TEXT NOT NULL REFERENCES opportunities(id), title TEXT, sponsor TEXT,
                        abstract TEXT, requested_amount REAL, deadline TEXT,
                        status TEXT NOT NULL CHECK (status IN ('DRAFT', 'SUBMITTED', 'VERIFIED')),
                        version INTEGER NOT NULL DEFAULT 0 CHECK (version >= 0), submitted_version_id TEXT,
                        created_by TEXT NOT NULL REFERENCES users(id), created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                        CHECK ((status='DRAFT' AND submitted_version_id IS NULL) OR (status IN ('SUBMITTED','VERIFIED') AND submitted_version_id IS NOT NULL)),
                        FOREIGN KEY (id, submitted_version_id) REFERENCES proposal_versions(proposal_id, id))""")
                    connection.execute("""INSERT INTO proposals_replacement
                        (id, opportunity_id, title, sponsor, abstract, requested_amount, deadline, status, version, submitted_version_id, created_by, created_at, updated_at)
                        SELECT id, opportunity_id, title, sponsor, abstract, requested_amount, deadline, status, version, submitted_version_id, created_by, created_at, updated_at FROM proposals""")
                    connection.execute("DROP TABLE proposals")
                    connection.execute("ALTER TABLE proposals_replacement RENAME TO proposals")
                    connection.execute("UPDATE proposals SET status='VERIFIED' WHERE id IN (SELECT proposal_id FROM document_verifications WHERE status='COMPLETE')")
                    connection.execute("CREATE INDEX IF NOT EXISTS idx_proposals_created_by ON proposals(created_by)")
                    violations = connection.execute("PRAGMA foreign_key_check").fetchall()
                    if violations:
                        raise RuntimeError(f"Proposal status migration would break foreign keys: {violations}")
                    connection.commit()
                except Exception:
                    connection.rollback()
                    raise
                finally:
                    connection.execute("PRAGMA foreign_keys = ON")
            partner_schema = Path(__file__).with_name("partner_schema.sql")
            connection.executescript(partner_schema.read_text(encoding="utf-8"))
            lifecycle_schema = Path(__file__).with_name("lifecycle_schema.sql")
            connection.executescript(lifecycle_schema.read_text(encoding="utf-8"))
            review_columns = {row["name"] for row in connection.execute("PRAGMA table_info(proposal_review_steps)")}
            if "assigned_to" not in review_columns:
                connection.execute("ALTER TABLE proposal_review_steps ADD COLUMN assigned_to TEXT REFERENCES users(id)")
            connection.execute("""UPDATE proposal_review_steps
                SET assigned_to = COALESCE(assigned_to, reviewed_by,
                    (SELECT a.user_id FROM institutional_role_assignments a
                     JOIN users u ON u.id=a.user_id AND u.active=1
                     WHERE a.role=proposal_review_steps.assigned_role
                       AND a.role=(SELECT effective.role FROM institutional_role_assignments effective
                                   WHERE effective.user_id=a.user_id
                                   ORDER BY effective.is_primary DESC,effective.role LIMIT 1)
                     ORDER BY a.is_primary DESC, a.assigned_at, a.user_id LIMIT 1))
                WHERE assigned_to IS NULL""")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_review_assignee_queue ON proposal_review_steps(assigned_to,status,assigned_at)")
            deliverable_columns = {row["name"] for row in connection.execute("PRAGMA table_info(project_deliverable_records)")}
            if "review_status" not in deliverable_columns:
                connection.execute("ALTER TABLE project_deliverable_records ADD COLUMN review_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (review_status IN ('PENDING','ACCEPTED','REJECTED'))")
            if "required" not in deliverable_columns:
                connection.execute("ALTER TABLE project_deliverable_records ADD COLUMN required INTEGER NOT NULL DEFAULT 1 CHECK (required IN (0,1))")
            if "category" not in deliverable_columns:
                connection.execute("ALTER TABLE project_deliverable_records ADD COLUMN category TEXT NOT NULL DEFAULT 'TECHNICAL'")
            connection.execute("""INSERT OR IGNORE INTO project_state (project_id,updated_by,updated_at)
                SELECT id,activated_by,activated_at FROM funded_projects""")
            state_columns = {row["name"] for row in connection.execute("PRAGMA table_info(project_state)")}
            if "review_required" not in state_columns:
                connection.execute("ALTER TABLE project_state ADD COLUMN review_required INTEGER NOT NULL DEFAULT 0 CHECK (review_required IN (0,1))")
            project_columns = {row["name"] for row in connection.execute("PRAGMA table_info(funded_projects)")}
            if "accepted_version_id" not in project_columns:
                connection.execute("ALTER TABLE funded_projects ADD COLUMN accepted_version_id TEXT REFERENCES proposal_versions(id)")
            grant_columns = {row["name"] for row in connection.execute("PRAGMA table_info(document_share_grants)")}
            if "institution_id" not in grant_columns:
                # E3/early CR-03 databases targeted one partner account. Preserve those
                # grants at account scope while adding their parent institution.
                connection.execute("ALTER TABLE document_share_grants ADD COLUMN institution_id TEXT REFERENCES institutions(id)")
                connection.execute("""UPDATE document_share_grants
                    SET institution_id = (SELECT institution_id FROM partner_accounts
                                          WHERE partner_accounts.id = document_share_grants.partner_account_id)""")
            if "share_scope" not in grant_columns:
                connection.execute("ALTER TABLE document_share_grants ADD COLUMN share_scope TEXT NOT NULL DEFAULT 'ACCOUNT' CHECK (share_scope IN ('ACCOUNT', 'INSTITUTION'))")
            unmapped_grants = connection.execute(
                "SELECT COUNT(*) FROM document_share_grants WHERE institution_id IS NULL"
            ).fetchone()[0]
            if unmapped_grants:
                raise RuntimeError(f"Cannot map {unmapped_grants} historical partner grants to an institution")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_partner_institution_shares ON document_share_grants(institution_id, share_scope, revoked_at, document_id)")
            # Synthetic local demo identity; never use these values in production.
            connection.execute("INSERT OR IGNORE INTO institutions(id,name,active) VALUES ('demo-institution-north','North Research Partner',1)")
            connection.execute("""INSERT OR IGNORE INTO partner_accounts
                (id,institution_id,identity_subject,display_name,active,created_at)
                VALUES ('partner-north-demo','demo-institution-north','hu-demo-partner-north','North Partner Demo',1,datetime('now'))""")
        finally:
            connection.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            yield connection
        finally:
            connection.close()
