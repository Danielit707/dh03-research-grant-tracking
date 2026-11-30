"""Small funded-project lifecycle and project-specific deliverable metadata."""
from datetime import date, datetime, timezone
import json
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

    def authorize_institutional_submission(self, principal: Principal, proposal_id: str,
                                           proposal_version_id: str, notes: str = "") -> dict:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        now, authorization_id = _now(), str(uuid.uuid4())
        with self.database.transaction() as connection:
            proposal = connection.execute("SELECT status,submitted_version_id FROM proposals WHERE id=?", (proposal_id,)).fetchone()
            if proposal is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            assigned = connection.execute("SELECT 1 FROM proposal_memberships WHERE proposal_id=? AND user_id=? AND relationship='ASSIGNED_COORDINATOR'", (proposal_id, principal.id)).fetchone()
            if assigned is None:
                raise DomainError("forbidden", "Only the assigned coordinator may authorize submission", 403)
            if proposal["status"] != "VERIFIED" or proposal["submitted_version_id"] != proposal_version_id:
                raise DomainError("proposal_not_ready", "Authorization must reference the verified current version", 409)
            verification = connection.execute("SELECT status FROM document_verifications WHERE proposal_id=?", (proposal_id,)).fetchone()
            if verification is None or verification["status"] != "COMPLETE":
                raise DomainError("proposal_not_ready", "Document completeness must be verified before institutional authorization", 409)
            pending = connection.execute("SELECT COUNT(*) FROM proposal_review_steps WHERE proposal_id=? AND proposal_version_id=? AND status!='APPROVED'", (proposal_id, proposal_version_id)).fetchone()[0]
            if pending:
                raise DomainError("proposal_reviews_pending", "All assigned departmental reviews must be approved first", 409)
            try:
                connection.execute("INSERT INTO proposal_institutional_authorizations (id,proposal_id,proposal_version_id,authorized_by,authorized_at,notes) VALUES (?,?,?,?,?,?)",
                                   (authorization_id, proposal_id, proposal_version_id, principal.id, now, notes.strip()))
            except Exception as exc:
                if "UNIQUE" in str(exc):
                    raise DomainError("already_authorized", "This verified version is already authorized", 409)
                raise
            ProposalService._audit(connection, principal.id, "proposal.institutionally_authorized", proposal_id,
                                   {"authorization_id": authorization_id, "proposal_version_id": proposal_version_id,
                                    "notes": notes.strip()}, now)
        return {"authorization_id": authorization_id, "proposal_id": proposal_id,
                "proposal_version_id": proposal_version_id, "authorized_at": now, "notes": notes.strip()}

    def get_institutional_authorization(self, principal: Principal, proposal_id: str) -> dict | None:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            if connection.execute("SELECT 1 FROM proposals WHERE id=?", (proposal_id,)).fetchone() is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            from .identity import require_membership
            require_membership(connection, proposal_id, principal)
            row = connection.execute("SELECT * FROM proposal_institutional_authorizations WHERE proposal_id=? ORDER BY authorized_at DESC LIMIT 1", (proposal_id,)).fetchone()
            return dict(row) if row else None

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
            pending_reviews = connection.execute("""SELECT COUNT(*) FROM proposal_review_steps
                WHERE proposal_id=? AND proposal_version_id=? AND status!='APPROVED'""",
                (proposal_id, proposal_version_id)).fetchone()[0]
            if pending_reviews:
                raise DomainError("proposal_reviews_pending", "Required institutional reviews must be approved before sponsor outcomes are recorded", 409)
            submitted_to_sponsor = connection.execute("SELECT 1 FROM proposal_submission_events WHERE proposal_id=? AND proposal_version_id=? LIMIT 1",
                                                       (proposal_id, proposal_version_id)).fetchone()
            if submitted_to_sponsor is None:
                raise DomainError("sponsor_submission_required", "Record the external sponsor submission for this version before its decision", 409)
            if connection.execute("SELECT 1 FROM funded_projects WHERE proposal_id=?", (proposal_id,)).fetchone():
                raise DomainError("project_already_active", "Sponsor decisions cannot change after project activation", 409)
            clean_notes = notes.strip()
            latest = connection.execute("""SELECT outcome,notes FROM sponsor_decisions
                WHERE proposal_id=? AND proposal_version_id=? ORDER BY recorded_at DESC,rowid DESC LIMIT 1""",
                (proposal_id, proposal_version_id)).fetchone()
            if latest and latest["outcome"] == outcome and latest["notes"].strip() == clean_notes:
                raise DomainError("sponsor_decision_already_recorded", "This sponsor decision is already recorded", 409)
            decision_id = str(uuid.uuid4())
            connection.execute("""INSERT INTO sponsor_decisions
                (id, proposal_id, proposal_version_id, outcome, notes, recorded_by, recorded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (decision_id, proposal_id, proposal_version_id, outcome, clean_notes, principal.id, now))
            ProposalService._audit(connection, principal.id, "sponsor.decision_recorded", proposal_id,
                                   {"decision_id": decision_id, "proposal_version_id": proposal_version_id,
                                    "outcome": outcome, "notes": notes.strip()}, now)
            return {"decision_id": decision_id, "proposal_id": proposal_id,
                    "proposal_version_id": proposal_version_id, "outcome": outcome, "recorded_at": now}

    def record_sponsor_submission(self, principal: Principal, proposal_id: str, proposal_version_id: str,
                                   external_reference: str = "", notes: str = "") -> dict:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        now, event_id = _now(), str(uuid.uuid4())
        with self.database.transaction() as connection:
            proposal = connection.execute("SELECT status,submitted_version_id,sponsor FROM proposals WHERE id=?", (proposal_id,)).fetchone()
            if proposal is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            assigned = connection.execute("SELECT 1 FROM proposal_memberships WHERE proposal_id=? AND user_id=? AND relationship='ASSIGNED_COORDINATOR'", (proposal_id, principal.id)).fetchone()
            if assigned is None:
                raise DomainError("forbidden", "Only the assigned coordinator may record sponsor submission", 403)
            if proposal["status"] != "VERIFIED" or proposal["submitted_version_id"] != proposal_version_id:
                raise DomainError("proposal_not_ready", "Sponsor submission must reference the verified current version", 409)
            pending = connection.execute("SELECT COUNT(*) FROM proposal_review_steps WHERE proposal_id=? AND proposal_version_id=? AND status!='APPROVED'",(proposal_id,proposal_version_id)).fetchone()[0]
            if pending:
                raise DomainError("proposal_reviews_pending", "Required institutional reviews must be approved before sponsor submission", 409)
            authorized = connection.execute("SELECT 1 FROM proposal_institutional_authorizations WHERE proposal_id=? AND proposal_version_id=?", (proposal_id, proposal_version_id)).fetchone()
            if authorized is None:
                raise DomainError("institutional_authorization_required", "Record institutional authorization before sponsor submission", 409)
            if connection.execute("SELECT 1 FROM proposal_submission_events WHERE proposal_id=? AND proposal_version_id=? LIMIT 1",
                                  (proposal_id, proposal_version_id)).fetchone():
                raise DomainError("sponsor_submission_already_recorded", "This proposal version was already submitted to the sponsor", 409)
            connection.execute("""INSERT INTO proposal_submission_events
                (id,proposal_id,proposal_version_id,sponsor,external_reference,notes,recorded_by,submitted_at)
                VALUES (?,?,?,?,?,?,?,?)""", (event_id,proposal_id,proposal_version_id,proposal["sponsor"],
                external_reference.strip(),notes.strip(),principal.id,now))
            ProposalService._audit(connection,principal.id,"proposal.sponsor_submitted",proposal_id,
                {"submission_event_id":event_id,"proposal_version_id":proposal_version_id,
                 "external_reference":external_reference.strip(),"notes":notes.strip()},now)
        return {"submission_event_id":event_id,"proposal_id":proposal_id,"proposal_version_id":proposal_version_id,
                "sponsor":proposal["sponsor"],"external_reference":external_reference.strip(),"submitted_at":now}

    def list_sponsor_events(self, principal: Principal, proposal_id: str) -> list[dict]:
        require_role(principal,"PI","RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            if connection.execute("SELECT 1 FROM proposals WHERE id=?",(proposal_id,)).fetchone() is None:
                raise DomainError("proposal_not_found","Proposal was not found",404)
            from .identity import require_membership
            require_membership(connection,proposal_id,principal)
            return [dict(r) for r in connection.execute("SELECT * FROM proposal_submission_events WHERE proposal_id=? ORDER BY submitted_at",(proposal_id,)).fetchall()]

    def list_sponsor_decisions(self, principal: Principal, proposal_id: str) -> list[dict]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            if connection.execute("SELECT 1 FROM proposals WHERE id=?", (proposal_id,)).fetchone() is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            from .identity import require_membership
            require_membership(connection, proposal_id, principal)
            return [dict(row) for row in connection.execute("""SELECT * FROM sponsor_decisions
                WHERE proposal_id=? ORDER BY recorded_at,rowid""", (proposal_id,)).fetchall()]

    def record_clarification(self, principal: Principal, proposal_id: str, proposal_version_id: str,
                             question: str, due_date: date | None = None) -> dict:
        require_role(principal,"RESEARCH_OFFICE_COORDINATOR")
        if not question.strip():
            raise DomainError("invalid_clarification","A sponsor question is required",422)
        now, item_id = _now(), str(uuid.uuid4())
        with self.database.transaction() as connection:
            proposal = connection.execute("SELECT status,submitted_version_id FROM proposals WHERE id=?",(proposal_id,)).fetchone()
            if proposal is None:
                raise DomainError("proposal_not_found","Proposal was not found",404)
            assigned = connection.execute("SELECT 1 FROM proposal_memberships WHERE proposal_id=? AND user_id=? AND relationship='ASSIGNED_COORDINATOR'",(proposal_id,principal.id)).fetchone()
            if assigned is None:
                raise DomainError("forbidden","Only the assigned coordinator may record sponsor clarification",403)
            if proposal["status"]!="VERIFIED" or proposal["submitted_version_id"]!=proposal_version_id:
                raise DomainError("version_mismatch","Clarification must reference the current verified version",409)
            connection.execute("""INSERT INTO sponsor_clarifications
                (id,proposal_id,proposal_version_id,question,due_date,recorded_by,recorded_at)
                VALUES (?,?,?,?,?,?,?)""",(item_id,proposal_id,proposal_version_id,question.strip(),due_date.isoformat() if due_date else None,principal.id,now))
            ProposalService._audit(connection,principal.id,"sponsor.clarification_recorded",proposal_id,
                {"clarification_id":item_id,"proposal_version_id":proposal_version_id,"due_date":due_date.isoformat() if due_date else None},now)
        return {"clarification_id":item_id,"proposal_id":proposal_id,"proposal_version_id":proposal_version_id,
                "question":question.strip(),"due_date":due_date.isoformat() if due_date else None,"status":"OPEN"}

    def list_clarifications(self, principal: Principal, proposal_id: str) -> list[dict]:
        require_role(principal,"PI","RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            if connection.execute("SELECT 1 FROM proposals WHERE id=?",(proposal_id,)).fetchone() is None:
                raise DomainError("proposal_not_found","Proposal was not found",404)
            from .identity import require_membership
            require_membership(connection,proposal_id,principal)
            return [dict(r) for r in connection.execute("SELECT * FROM sponsor_clarifications WHERE proposal_id=? ORDER BY recorded_at",(proposal_id,)).fetchall()]

    def respond_to_clarification(self, principal: Principal, clarification_id: str, response: str) -> dict:
        require_role(principal,"PI","RESEARCH_OFFICE_COORDINATOR")
        if not response.strip():
            raise DomainError("invalid_clarification_response","A response is required",422)
        now = _now()
        with self.database.transaction() as connection:
            item = connection.execute("SELECT * FROM sponsor_clarifications WHERE id=?",(clarification_id,)).fetchone()
            if item is None:
                raise DomainError("clarification_not_found","Sponsor clarification was not found",404)
            member = connection.execute("SELECT relationship FROM proposal_memberships WHERE proposal_id=? AND user_id=?",(item["proposal_id"],principal.id)).fetchone()
            if member is None or member["relationship"] not in {"OWNER_PI","ASSIGNED_COORDINATOR"}:
                raise DomainError("forbidden","The user is not authorized to respond to this clarification",403)
            if item["status"]!="OPEN":
                raise DomainError("clarification_closed","This clarification is no longer open",409)
            connection.execute("UPDATE sponsor_clarifications SET status='RESPONDED',response=?,responded_by=?,responded_at=? WHERE id=?",
                (response.strip(),principal.id,now,clarification_id))
            ProposalService._audit(connection,principal.id,"sponsor.clarification_responded",item["proposal_id"],
                {"clarification_id":clarification_id,"proposal_version_id":item["proposal_version_id"]},now)
        return {"clarification_id":clarification_id,"status":"RESPONDED","responded_at":now}

    def activate(self, principal: Principal, proposal_id: str) -> dict:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        now = _now()
        with self.database.transaction() as connection:
            proposal = connection.execute("""SELECT p.id, p.title, p.abstract, p.requested_amount, p.deadline,
                p.status, p.submitted_version_id,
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
            team = [row["user_id"] for row in connection.execute(
                "SELECT user_id FROM proposal_memberships WHERE proposal_id=? AND relationship='OWNER_PI'",
                (proposal_id,)).fetchall()]
            connection.execute("""INSERT INTO project_state
                (project_id,scope_text,schedule_json,team_json,budget,updated_by,updated_at)
                VALUES (?,?,?,?,?,?,?)""", (project_id, proposal["abstract"] or "",
                json.dumps({"proposal_deadline":proposal["deadline"]},sort_keys=True),
                json.dumps(team,sort_keys=True), proposal["requested_amount"], principal.id, now))
            ProposalService._audit(connection, principal.id, "project.activated", project_id,
                                   {"proposal_id": proposal_id,
                                    "accepted_version_id": proposal["submitted_version_id"]}, now)
            return {"project_id": project_id, "proposal_id": proposal_id,
                    "title": proposal["title"] or "Funded research project", "status": "ACTIVE", "activated_at": now}

    def list_projects(self, principal: Principal, search: str | None = None,
                      status: str | None = None) -> list[dict]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        if status and status not in {"ACTIVE", "CLOSED"}:
            raise DomainError("invalid_project_status", "Status filter must be ACTIVE or CLOSED", 422)
        clauses = ["(EXISTS (SELECT 1 FROM proposal_memberships m WHERE m.proposal_id=f.proposal_id AND m.user_id=?) OR EXISTS (SELECT 1 FROM project_memberships pm WHERE pm.project_id=f.id AND pm.user_id=?))"]
        params: list = [principal.id, principal.id]
        if status:
            clauses.append("f.status=?")
            params.append(status)
        if search:
            clauses.append("(f.title LIKE ? OR f.id LIKE ? OR f.proposal_id LIKE ?)")
            pattern = f"%{search.strip()}%"
            params.extend([pattern, pattern, pattern])
        with self.database.read() as connection:
            return [dict(row) for row in connection.execute(f"""SELECT f.id AS project_id, f.proposal_id,
                f.title, f.status, f.activated_at FROM funded_projects f WHERE {' AND '.join(clauses)}
                ORDER BY f.activated_at DESC""",params).fetchall()]

    def add_deliverable(self, principal: Principal, project_id: str, document_id: str,
                        title: str, due_date: date | None) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        if not title.strip():
            raise DomainError("invalid_deliverable_title", "A deliverable title is required", 422)
        now = _now()
        with self.database.transaction() as connection:
            project = connection.execute("SELECT proposal_id, status FROM funded_projects WHERE id=?", (project_id,)).fetchone()
            if project is None:
                raise DomainError("project_not_found", "Funded project was not found", 404)
            if not self._project_member(connection, project_id, principal.id):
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
                                due_date: date | None, stream, filename: str,
                                category: str = "TECHNICAL", required: bool = True) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        if not title.strip():
            raise DomainError("invalid_deliverable_title", "A deliverable title is required", 422)
        if category not in {"TECHNICAL", "FINANCIAL", "OTHER"}:
            raise DomainError("invalid_deliverable_category", "Category must be TECHNICAL, FINANCIAL, or OTHER", 422)
        staged = self.document_store.stage_pdf(stream, filename, MAX_DOCUMENT_BYTES)
        promoted = None
        now = _now()
        try:
            with self.database.transaction() as connection:
                project = connection.execute("SELECT proposal_id, status FROM funded_projects WHERE id=?", (project_id,)).fetchone()
                if project is None:
                    raise DomainError("project_not_found", "Funded project was not found", 404)
                if not self._project_member(connection, project_id, principal.id):
                    raise DomainError("forbidden", "The user is not authorized for this project", 403)
                if project["status"] != "ACTIVE":
                    raise DomainError("project_not_active", "Deliverables can only be added to an active project", 409)
                deliverable_id = str(uuid.uuid4())
                connection.execute("""INSERT INTO project_deliverable_records
                    (id, project_id, title, due_date, category, required, created_by, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (deliverable_id, project_id, title.strip(), due_date.isoformat() if due_date else None,
                     category, int(required), principal.id, now))
                version_id = str(uuid.uuid4())
                connection.execute("UPDATE project_deliverable_records SET review_status='PENDING' WHERE id=?",(deliverable_id,))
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
                        "due_date": due_date.isoformat() if due_date else None, "category": category,
                        "required": required}
        except Exception:
            if promoted is not None:
                promoted.unlink(missing_ok=True)
            else:
                self.document_store.discard(staged)
            raise

    def upload_deliverable_version(self, principal: Principal, deliverable_id: str,
                                   stream, filename: str) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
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
                if not self._project_member(connection, record["project_id"], principal.id):
                    raise DomainError("forbidden", "The user is not authorized for this project", 403)
                if record["status"] != "ACTIVE":
                    raise DomainError("project_not_active", "Deliverable versions can only be added to an active project", 409)
                version = connection.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM project_deliverable_versions WHERE deliverable_id=?",
                                             (deliverable_id,)).fetchone()[0]
                version_id = str(uuid.uuid4())
                connection.execute("UPDATE project_deliverable_records SET review_status='PENDING' WHERE id=?",(deliverable_id,))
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
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        with self.database.read() as connection:
            project = connection.execute("SELECT proposal_id FROM funded_projects WHERE id=?", (project_id,)).fetchone()
            if project is None:
                raise DomainError("project_not_found", "Funded project was not found", 404)
            if not self._project_member(connection, project_id, principal.id):
                raise DomainError("forbidden", "The user is not authorized for this project", 403)
            rows = connection.execute("""SELECT r.id AS deliverable_id, r.title, r.due_date, r.review_status, r.category,
                v.id AS version_id, v.version, v.original_filename AS filename, v.content_sha256,
                v.size_bytes, v.uploaded_at FROM project_deliverable_records r
                JOIN project_deliverable_versions v ON v.deliverable_id=r.id
                WHERE r.project_id=? ORDER BY r.created_at, v.version""", (project_id,)).fetchall()
            return [dict(row) for row in rows]

    def get_deliverable_download(self, principal: Principal, version_id: str):
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        with self.database.read() as connection:
            row = connection.execute("""SELECT v.storage_key, v.original_filename, p.proposal_id, r.project_id
                FROM project_deliverable_versions v
                JOIN project_deliverable_records r ON r.id=v.deliverable_id
                JOIN funded_projects p ON p.id=r.project_id WHERE v.id=?""", (version_id,)).fetchone()
            if row is None:
                raise DomainError("deliverable_not_found", "Project deliverable version was not found", 404)
            if not self._project_member(connection, row["project_id"], principal.id):
                raise DomainError("forbidden", "The user is not authorized for this project", 403)
            path = self.document_store.object_path(row["storage_key"])
            if not path.is_file():
                raise DomainError("document_unavailable", "Stored deliverable is unavailable", 404)
            return path, row["original_filename"]

    @staticmethod
    def _project_member(connection, project_id: str, user_id: str) -> bool:
        return connection.execute("""SELECT 1 FROM funded_projects p WHERE p.id=? AND (
            EXISTS (SELECT 1 FROM proposal_memberships m WHERE m.proposal_id=p.proposal_id AND m.user_id=?)
            OR EXISTS (SELECT 1 FROM project_memberships pm WHERE pm.project_id=p.id AND pm.user_id=?))""",
            (project_id,user_id,user_id)).fetchone() is not None
