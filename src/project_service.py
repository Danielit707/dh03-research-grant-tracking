"""Small funded-project lifecycle and project-specific deliverable metadata."""
from datetime import date, datetime, timezone
import uuid

from .database import Database
from .domain import DomainError
from .identity import Principal, require_role


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class ProjectService:
    def __init__(self, database: Database):
        self.database = database

    def activate(self, principal: Principal, proposal_id: str) -> dict:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        now = _now()
        with self.database.transaction() as connection:
            proposal = connection.execute("""SELECT p.id, p.title, p.status, v.status AS verification_status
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
            project_id = str(uuid.uuid4())
            connection.execute("""INSERT INTO funded_projects
                (id, proposal_id, title, status, activated_by, activated_at)
                VALUES (?, ?, ?, 'ACTIVE', ?, ?)""",
                (project_id, proposal_id, proposal["title"] or "Funded research project", principal.id, now))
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
