"""Small funded-project lifecycle and project-specific deliverable metadata."""
from datetime import date, datetime, timezone
import uuid

from .database import Database
from .identity import Principal, require_role
from .document_store import LocalDocumentStore, MAX_DOCUMENT_BYTES
from .domain import DomainError
from .service import ProposalService


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class ProjectService:
    def __init__(self, database: Database, document_store: LocalDocumentStore):
        self.database = database
        self.document_store = document_store

    def record_sponsor_decision(self, principal: Principal, proposal_id: str,
                                proposal_version_id: str, outcome: str, notes: str) -> dict:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        if outcome not in {"AWARDED", "DECLINED", "REVISION_REQUESTED"}:
            raise DomainError("invalid_sponsor_decision", "Unsupported sponsor decision", 422)
        now = _now()
        with self.database.transaction() as connection:
            proposal = connection.execute("SELECT status, submitted_version_id FROM proposals WHERE id=?", (proposal_id,)).fetchone()
            if proposal is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            assigned = connection.execute("SELECT 1 FROM proposal_memberships WHERE proposal_id=? AND user_id=? AND relationship='ASSIGNED_COORDINATOR'",
                                          (proposal_id, principal.id)).fetchone()
            if assigned is None:
                raise DomainError("forbidden", "Only the assigned coordinator may record the sponsor decision", 403)
            if proposal["status"] != "VERIFIED" or not proposal["submitted_version_id"]:
                raise DomainError("proposal_not_ready", "Sponsor decisions require a verified proposal", 409)
            if proposal_version_id != proposal["submitted_version_id"]:
                raise DomainError("version_mismatch", "Decision must reference the verified submitted version", 409)
            if connection.execute("SELECT 1 FROM funded_projects WHERE proposal_id=?", (proposal_id,)).fetchone():
                raise DomainError("project_already_active", "Sponsor decisions cannot change after project activation", 409)
            decision_id = str(uuid.uuid4())
            connection.execute("""INSERT INTO sponsor_decisions
                (id, proposal_id, proposal_version_id, outcome, notes, recorded_by, recorded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (decision_id, proposal_id, proposal_version_id, outcome, notes.strip(), principal.id, now))
            ProposalService._audit(connection, principal.id, "sponsor.decision_recorded", proposal_id,
                                   {"decision_id": decision_id, "proposal_version_id": proposal_version_id,
                                    "outcome": outcome, "notes": notes.strip()}, now)
            return {"decision_id": decision_id, "proposal_id": proposal_id,
                    "proposal_version_id": proposal_version_id, "outcome": outcome, "recorded_at": now}

    def activate(self, principal: Principal, proposal_id: str) -> dict:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        now = _now()
        with self.database.transaction() as connection:
            proposal = connection.execute("""SELECT p.id, p.title, p.status, p.submitted_version_id,
                v.status AS verification_status
                FROM proposals p LEFT JOIN document_verifications v ON v.proposal_id=p.id WHERE p.id=?""",
                (proposal_id,)).fetchone()
            if proposal is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            member = connection.execute("SELECT relationship FROM proposal_memberships WHERE proposal_id=? AND user_id=?",
                                        (proposal_id, principal.id)).fetchone()
            if member is None or member["relationship"] != "ASSIGNED_COORDINATOR":
                raise DomainError("forbidden", "Only the assigned coordinator may activate this award", 403)
            if proposal["status"] != "VERIFIED" or proposal["verification_status"] != "COMPLETE":
                raise DomainError("proposal_not_ready", "Only a fully verified proposal can be activated", 409)
            decision = connection.execute("""SELECT proposal_version_id, outcome FROM sponsor_decisions
                WHERE proposal_id=? ORDER BY recorded_at DESC, rowid DESC LIMIT 1""", (proposal_id,)).fetchone()
            if decision is None or decision["outcome"] != "AWARDED" or decision["proposal_version_id"] != proposal["submitted_version_id"]:
                raise DomainError("award_not_recorded", "An award decision for the verified submitted version is required", 409)
            if connection.execute("SELECT 1 FROM funded_projects WHERE proposal_id=?", (proposal_id,)).fetchone():
                raise DomainError("project_already_active", "This proposal already has an active funded project", 409)
            project_id = str(uuid.uuid4())
            connection.execute("""INSERT INTO funded_projects
                (id, proposal_id, title, status, activated_by, activated_at, accepted_version_id)
                VALUES (?, ?, ?, 'ACTIVE', ?, ?, ?)""",
                (project_id, proposal_id, proposal["title"] or "Funded research project", principal.id, now,
                 proposal["submitted_version_id"]))
            ProposalService._audit(connection, principal.id, "project.activated", project_id,
                                   {"proposal_id": proposal_id,
                                    "accepted_version_id": proposal["submitted_version_id"]}, now)
            return {"project_id": project_id, "proposal_id": proposal_id,
                    "title": proposal["title"] or "Funded research project", "status": "ACTIVE", "activated_at": now}

    def list_projects(self, principal: Principal) -> list[dict]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            return [dict(row) for row in connection.execute("""SELECT f.id AS project_id, f.proposal_id,
                f.title, f.status, f.activated_at FROM funded_projects f JOIN proposal_memberships m
                ON m.proposal_id=f.proposal_id WHERE m.user_id=? ORDER BY f.activated_at DESC""",
                (principal.id,)).fetchall()]

    def add_deliverable(self, principal: Principal, project_id: str, document_id: str,
                        title: str, due_date: date | None) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        if not title.strip():
            raise DomainError("invalid_deliverable_title", "A deliverable title is required", 422)
        now = _now()
        with self.database.transaction() as connection:
            project = connection.execute("SELECT proposal_id, status FROM funded_projects WHERE id=?", (project_id,)).fetchone()
            if project is None:
                raise DomainError("project_not_found", "Funded project was not found", 404)
            member = connection.execute("SELECT relationship FROM proposal_memberships WHERE proposal_id=? AND user_id=?",
                                        (project["proposal_id"], principal.id)).fetchone()
            if member is None or member["relationship"] not in {"OWNER_PI", "ASSIGNED_COORDINATOR"}:
                raise DomainError("forbidden", "The user is not authorized for this project", 403)
            if project["status"] != "ACTIVE":
                raise DomainError("project_not_active", "Deliverables can only be added to an active project", 409)
            document = connection.execute("SELECT proposal_id FROM proposal_documents WHERE id=?", (document_id,)).fetchone()
            if document is None or document["proposal_id"] != project["proposal_id"]:
                raise DomainError("document_not_found", "Document was not found for this project", 404)
            deliverable_id = str(uuid.uuid4())
            connection.execute("""INSERT INTO project_deliverables
                (id, project_id, document_id, title, due_date, created_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (deliverable_id, project_id, document_id, title.strip(), due_date.isoformat() if due_date else None,
                 principal.id, now))
            return {"deliverable_id": deliverable_id, "project_id": project_id,
                    "document_id": document_id, "title": title.strip(),
                    "due_date": due_date.isoformat() if due_date else None}

    def create_deliverable_file(self, principal: Principal, project_id: str, title: str,
                                due_date: date | None, stream, filename: str) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        if not title.strip():
            raise DomainError("invalid_deliverable_title", "A deliverable title is required", 422)
        staged = self.document_store.stage_pdf(stream, filename, MAX_DOCUMENT_BYTES)
        promoted = None
        now = _now()
        try:
            with self.database.transaction() as connection:
                project = connection.execute("SELECT proposal_id, status FROM funded_projects WHERE id=?", (project_id,)).fetchone()
                if project is None:
                    raise DomainError("project_not_found", "Funded project was not found", 404)
                member = connection.execute("SELECT 1 FROM proposal_memberships WHERE proposal_id=? AND user_id=?",
                                            (project["proposal_id"], principal.id)).fetchone()
                if member is None:
                    raise DomainError("forbidden", "The user is not authorized for this project", 403)
                if project["status"] != "ACTIVE":
                    raise DomainError("project_not_active", "Deliverables can only be added to an active project", 409)
                deliverable_id = str(uuid.uuid4())
                connection.execute("""INSERT INTO project_deliverable_records
                    (id, project_id, title, due_date, created_by, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                    (deliverable_id, project_id, title.strip(), due_date.isoformat() if due_date else None,
                     principal.id, now))
                version_id = str(uuid.uuid4())
                connection.execute("""INSERT INTO project_deliverable_versions
                    (id, deliverable_id, version, storage_key, original_filename, content_sha256,
                     content_type, size_bytes, uploaded_by, uploaded_at)
                    VALUES (?, ?, 1, ?, ?, ?, 'application/pdf', ?, ?, ?)""",
                    (version_id, deliverable_id, staged.storage_key, staged.original_filename,
                     staged.content_sha256, staged.size_bytes, principal.id, now))
                promoted = self.document_store.promote(staged)
                return {"deliverable_id": deliverable_id, "version_id": version_id,
                        "project_id": project_id, "version": 1, "title": title.strip(),
                        "filename": staged.original_filename, "content_sha256": staged.content_sha256,
                        "due_date": due_date.isoformat() if due_date else None}
        except Exception:
            if promoted is not None:
                promoted.unlink(missing_ok=True)
            else:
                self.document_store.discard(staged)
            raise

    def upload_deliverable_version(self, principal: Principal, deliverable_id: str,
                                   stream, filename: str) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        staged = self.document_store.stage_pdf(stream, filename, MAX_DOCUMENT_BYTES)
        promoted = None
        now = _now()
        try:
            with self.database.transaction() as connection:
                record = connection.execute("""SELECT r.project_id, p.proposal_id, p.status
                    FROM project_deliverable_records r JOIN funded_projects p ON p.id=r.project_id
                    WHERE r.id=?""", (deliverable_id,)).fetchone()
                if record is None:
                    raise DomainError("deliverable_not_found", "Project deliverable was not found", 404)
                member = connection.execute("SELECT 1 FROM proposal_memberships WHERE proposal_id=? AND user_id=?",
                                            (record["proposal_id"], principal.id)).fetchone()
                if member is None:
                    raise DomainError("forbidden", "The user is not authorized for this project", 403)
                if record["status"] != "ACTIVE":
                    raise DomainError("project_not_active", "Deliverable versions can only be added to an active project", 409)
                version = connection.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM project_deliverable_versions WHERE deliverable_id=?",
                                             (deliverable_id,)).fetchone()[0]
                version_id = str(uuid.uuid4())
                connection.execute("""INSERT INTO project_deliverable_versions
                    (id, deliverable_id, version, storage_key, original_filename, content_sha256,
                     content_type, size_bytes, uploaded_by, uploaded_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'application/pdf', ?, ?, ?)""",
                    (version_id, deliverable_id, version, staged.storage_key, staged.original_filename,
                     staged.content_sha256, staged.size_bytes, principal.id, now))
                promoted = self.document_store.promote(staged)
                return {"deliverable_id": deliverable_id, "version_id": version_id,
                        "version": version, "filename": staged.original_filename,
                        "content_sha256": staged.content_sha256}
        except Exception:
            if promoted is not None:
                promoted.unlink(missing_ok=True)
            else:
                self.document_store.discard(staged)
            raise

    def list_deliverables(self, principal: Principal, project_id: str) -> list[dict]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            project = connection.execute("SELECT proposal_id FROM funded_projects WHERE id=?", (project_id,)).fetchone()
            if project is None:
                raise DomainError("project_not_found", "Funded project was not found", 404)
            member = connection.execute("SELECT 1 FROM proposal_memberships WHERE proposal_id=? AND user_id=?",
                                        (project["proposal_id"], principal.id)).fetchone()
            if member is None:
                raise DomainError("forbidden", "The user is not authorized for this project", 403)
            rows = connection.execute("""SELECT r.id AS deliverable_id, r.title, r.due_date,
                v.id AS version_id, v.version, v.original_filename AS filename, v.content_sha256,
                v.size_bytes, v.uploaded_at FROM project_deliverable_records r
                JOIN project_deliverable_versions v ON v.deliverable_id=r.id
                WHERE r.project_id=? ORDER BY r.created_at, v.version""", (project_id,)).fetchall()
            return [dict(row) for row in rows]

    def get_deliverable_download(self, principal: Principal, version_id: str):
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            row = connection.execute("""SELECT v.storage_key, v.original_filename, p.proposal_id
                FROM project_deliverable_versions v
                JOIN project_deliverable_records r ON r.id=v.deliverable_id
                JOIN funded_projects p ON p.id=r.project_id WHERE v.id=?""", (version_id,)).fetchone()
            if row is None:
                raise DomainError("deliverable_not_found", "Project deliverable version was not found", 404)
            member = connection.execute("SELECT 1 FROM proposal_memberships WHERE proposal_id=? AND user_id=?",
                                        (row["proposal_id"], principal.id)).fetchone()
            if member is None:
                raise DomainError("forbidden", "The user is not authorized for this project", 403)
            path = self.document_store.object_path(row["storage_key"])
            if not path.is_file():
                raise DomainError("document_unavailable", "Stored deliverable is unavailable", 404)
            return path, row["original_filename"]
