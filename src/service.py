from datetime import date, datetime, timezone
import hashlib
import json
import math
import sqlite3
import uuid
from typing import Any

from .database import Database
from .document_store import LocalDocumentStore
from .domain import DomainError, validate_submission
from .identity import Principal, require_membership, require_role


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _proposal(row: sqlite3.Row) -> dict[str, Any]:
    verified = row["status"] == "VERIFIED" or (
        "verification_status" in row.keys() and row["verification_status"] == "COMPLETE"
    )
    proposal = {
        "id": row["id"],
        "opportunity_id": row["opportunity_id"],
        "title": row["title"],
        "sponsor": row["sponsor"],
        "abstract": row["abstract"],
        "requested_amount": row["requested_amount"],
        "deadline": row["deadline"],
        "status": "VERIFIED" if verified else row["status"],
        "version": row["version"],
        "submitted_version_id": row["submitted_version_id"],
        "created_by": row["created_by"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if "opportunity_title" in row.keys():
        proposal["opportunity_title"] = row["opportunity_title"]
        proposal["opportunity_description"] = row["opportunity_description"]
    return proposal


class ProposalService:
    def __init__(self, database: Database, document_store: LocalDocumentStore):
        self.database = database
        self.document_store = document_store

    def create_opportunity(self, principal: Principal, title: str, description: str,
                           sponsor: str, deadline: date, requires_academic_review: bool = False,
                           requires_ethics_review: bool = False) -> dict[str, Any]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        if not title.strip() or not sponsor.strip() or deadline < date.today():
            raise DomainError("invalid_opportunity", "Title and sponsor are required and the deadline must be current or future", 422)
        opportunity_id, now = str(uuid.uuid4()), _now()
        with self.database.transaction() as connection:
            connection.execute("""INSERT INTO opportunities
                (id,title,description,sponsor,deadline,status,created_by) VALUES (?,?,?,?,?,'OPEN',?)""",
                (opportunity_id,title.strip(),description.strip(),sponsor.strip(),deadline.isoformat(),principal.id))
            requirements = [("Technical proposal",1,"Research plan and methods."),
                            ("Administrative documents",1,"Institutional documents."),
                            ("Budget",1,"Detailed requested budget.")]
            if requires_academic_review:
                requirements.append(("Academic commitments",1,"Required department or dean approval evidence."))
            if requires_ethics_review:
                requirements.append(("Ethics and compliance",1,"Required compliance or ethics documentation."))
            for name, required, detail in requirements:
                connection.execute("""INSERT INTO opportunity_document_requirements
                    (id,opportunity_id,name,description,required,allowed_extension,max_size_bytes,active)
                    VALUES (?,?,?,?,1,'.pdf',10485760,1)""",
                    (str(uuid.uuid4()),opportunity_id,name,detail))
            return {"id":opportunity_id,"title":title.strip(),"description":description.strip(),
                    "sponsor":sponsor.strip(),"deadline":deadline.isoformat(),"status":"OPEN","created_by":principal.id,
                    "academic_review_required":requires_academic_review,"ethics_review_required":requires_ethics_review}

    def update_opportunity(self, principal: Principal, opportunity_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        allowed = {"title", "description", "sponsor", "deadline", "status"}
        if not updates or set(updates) - allowed:
            raise DomainError("invalid_opportunity_update", "Provide supported opportunity fields", 422)
        if "status" in updates and updates["status"] not in {"OPEN", "CLOSED"}:
            raise DomainError("invalid_opportunity_status", "Status must be OPEN or CLOSED", 422)
        if "deadline" in updates and isinstance(updates["deadline"], date):
            updates["deadline"] = updates["deadline"].isoformat()
        if any(key in updates and isinstance(updates[key], str) and not updates[key].strip()
               for key in ("title", "sponsor")):
            raise DomainError("invalid_opportunity", "Title and sponsor cannot be empty", 422)
        with self.database.transaction() as connection:
            row = connection.execute("SELECT * FROM opportunities WHERE id=?", (opportunity_id,)).fetchone()
            if row is None:
                raise DomainError("opportunity_not_found", "Opportunity was not found", 404)
            if principal.role != "RESEARCH_OFFICE_COORDINATOR":
                raise DomainError("forbidden", "Only a research office coordinator may maintain opportunities", 403)
            assignments = ",".join(f"{key}=?" for key in updates)
            connection.execute(f"UPDATE opportunities SET {assignments} WHERE id=?", (*updates.values(),opportunity_id))
            return dict(connection.execute("SELECT * FROM opportunities WHERE id=?",(opportunity_id,)).fetchone())

    def create_proposal(self, principal: Principal, data: dict[str, Any]) -> dict[str, Any]:
        require_role(principal, "PI")
        requested_amount = data.get("requested_amount")
        if requested_amount is not None:
            try:
                requested_amount = float(requested_amount)
            except (TypeError, ValueError):
                raise DomainError("invalid_requested_amount", "Requested amount must be numeric", 422)
            if not math.isfinite(requested_amount) or requested_amount < 0:
                raise DomainError("invalid_requested_amount", "Requested amount must be finite and non-negative", 422)
        now = _now()
        proposal_id = str(uuid.uuid4())
        with self.database.transaction() as connection:
            opportunity = connection.execute(
                "SELECT id, sponsor, deadline, status FROM opportunities WHERE id = ?", (data["opportunity_id"],)
            ).fetchone()
            if opportunity is None:
                raise DomainError("opportunity_not_found", "Opportunity was not found", 404)
            if opportunity["status"] != "OPEN" or opportunity["deadline"] < date.today().isoformat():
                raise DomainError("opportunity_closed", "This funding opportunity is no longer open", 409)
            connection.execute(
                """
                INSERT INTO proposals (
                    id, opportunity_id, title, sponsor, abstract, requested_amount,
                    deadline, status, version, created_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'DRAFT', 0, ?, ?, ?)
                """,
                (
                    proposal_id,
                    data["opportunity_id"],
                    data.get("title"),
                    opportunity["sponsor"],
                    data.get("abstract"),
                    requested_amount,
                    opportunity["deadline"],
                    principal.id,
                    now,
                    now,
                ),
            )
            connection.execute(
                """
                INSERT INTO proposal_memberships (proposal_id, user_id, relationship)
                VALUES (?, ?, 'OWNER_PI')
                """,
                (proposal_id, principal.id),
            )
            connection.execute(
                """
                INSERT INTO document_verifications
                    (proposal_id, status, due_date, notes, updated_at)
                VALUES (?, 'PENDING', NULL, '', ?)
                """,
                (proposal_id, now),
            )
            self._audit(
                connection,
                principal.id,
                "proposal.created",
                proposal_id,
                {"status": "DRAFT"},
                now,
            )
            row = connection.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
            return _proposal(row)

    def list_proposals(self, principal: Principal, search: str | None = None,
                       status: str | None = None, sponsor: str | None = None) -> list[dict[str, Any]]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        clauses = ["m.user_id = ?"]
        parameters: list[Any] = [principal.id]
        if search:
            clauses.append("(p.title LIKE ? OR p.abstract LIKE ? OR o.title LIKE ? OR p.id LIKE ?)")
            pattern = f"%{search.strip()}%"
            parameters.extend([pattern, pattern, pattern, pattern])
        if status:
            allowed_statuses = {"DRAFT", "SUBMITTED", "VERIFIED"}
            if status not in allowed_statuses:
                raise DomainError("invalid_proposal_status", "Unsupported proposal status filter", 422)
            clauses.append("p.status = ?")
            parameters.append(status)
        if sponsor:
            clauses.append("p.sponsor LIKE ?")
            parameters.append(f"%{sponsor.strip()}%")
        with self.database.read() as connection:
            rows = connection.execute(
                f"""
                SELECT p.*, o.title AS opportunity_title,
                       o.description AS opportunity_description,
                       v.status AS verification_status
                FROM proposals p
                JOIN opportunities o ON o.id = p.opportunity_id
                JOIN proposal_memberships m ON m.proposal_id = p.id
                LEFT JOIN document_verifications v ON v.proposal_id = p.id
                WHERE {' AND '.join(clauses)} ORDER BY p.updated_at DESC
                """,
                parameters,
            ).fetchall()
            return [_proposal(row) for row in rows]

    def list_document_versions(self, principal: Principal, proposal_id: str,
                               requirement_id: str | None = None) -> list[dict[str, Any]]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            proposal = connection.execute("SELECT id FROM proposals WHERE id=?", (proposal_id,)).fetchone()
            if proposal is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            require_membership(connection, proposal_id, principal)
            sql = """SELECT d.id AS document_id,d.requirement_id,r.name AS requirement_name,d.version,
                d.original_filename AS filename,d.content_sha256,d.size_bytes,d.uploaded_by,d.uploaded_at
                FROM proposal_documents d JOIN opportunity_document_requirements r ON r.id=d.requirement_id
                WHERE d.proposal_id=?"""
            params: list[Any] = [proposal_id]
            if requirement_id:
                sql += " AND d.requirement_id=?"
                params.append(requirement_id)
            sql += " ORDER BY r.name,d.version"
            return [dict(row) for row in connection.execute(sql, params).fetchall()]

    def list_unassigned_proposals(self, principal: Principal) -> list[dict[str, Any]]:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            rows = connection.execute(
                """
                SELECT p.id, p.title, p.abstract, p.status, p.deadline,
                       o.title AS opportunity_title, o.description AS opportunity_description,
                       p.created_at
                FROM proposals p
                JOIN opportunities o ON o.id = p.opportunity_id
                WHERE p.status = 'SUBMITTED' AND NOT EXISTS (
                    SELECT 1 FROM proposal_memberships m
                    WHERE m.proposal_id = p.id AND m.relationship = 'ASSIGNED_COORDINATOR'
                )
                ORDER BY p.created_at
                """
            ).fetchall()
            return [dict(row) for row in rows]

    def assign_proposal_to_self(self, principal: Principal, proposal_id: str) -> dict[str, Any]:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        now = _now()
        with self.database.transaction() as connection:
            proposal = connection.execute(
                "SELECT id, status FROM proposals WHERE id = ?", (proposal_id,)
            ).fetchone()
            if proposal is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            if proposal["status"] != "SUBMITTED":
                raise DomainError(
                    "proposal_not_ready_for_assignment",
                    "A proposal must be sent to office review before coordinator assignment",
                    409,
                )
            assigned = connection.execute(
                """
                SELECT user_id FROM proposal_memberships
                WHERE proposal_id = ? AND relationship = 'ASSIGNED_COORDINATOR'
                """,
                (proposal_id,),
            ).fetchone()
            if assigned is not None:
                raise DomainError("coordinator_already_assigned", "Proposal already has an assigned coordinator", 409)
            connection.execute(
                """
                INSERT INTO proposal_memberships (proposal_id, user_id, relationship)
                VALUES (?, ?, 'ASSIGNED_COORDINATOR')
                """,
                (proposal_id, principal.id),
            )
            connection.execute(
                """
                INSERT OR IGNORE INTO document_verifications
                    (proposal_id, status, due_date, notes, updated_at)
                VALUES (?, 'PENDING', NULL, '', ?)
                """,
                (proposal_id, now),
            )
            self._audit(
                connection, principal.id, "proposal.coordinator_assigned", proposal_id,
                {"coordinator_id": principal.id}, now,
            )
            return {"proposal_id": proposal_id, "coordinator_id": principal.id, "assigned_at": now}

    def list_proposal_documents(self, principal: Principal, proposal_id: str) -> list[dict[str, Any]]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            proposal = connection.execute(
                "SELECT opportunity_id FROM proposals WHERE id = ?", (proposal_id,)
            ).fetchone()
            if proposal is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            require_membership(connection, proposal_id, principal)
            requirements = connection.execute(
                """
                SELECT r.id, r.name, r.description, r.required, r.max_size_bytes,
                       d.id AS document_id, d.version, d.original_filename,
                       d.content_sha256, d.size_bytes, d.uploaded_at
                FROM opportunity_document_requirements r
                LEFT JOIN proposal_documents d ON d.proposal_id = ?
                    AND d.requirement_id = r.id
                    AND d.version = (
                        SELECT MAX(d2.version) FROM proposal_documents d2
                        WHERE d2.proposal_id = ? AND d2.requirement_id = r.id
                    )
                WHERE r.opportunity_id = ? AND r.active = 1 AND r.required = 1
                ORDER BY r.required DESC, r.name
                """,
                (proposal_id, proposal_id, proposal["opportunity_id"]),
            ).fetchall()
            return [
                {
                    "requirement_id": row["id"], "name": row["name"],
                    "description": row["description"], "required": bool(row["required"]),
                    "max_size_bytes": row["max_size_bytes"], "uploaded": row["document_id"] is not None,
                    "document_id": row["document_id"], "version": row["version"],
                    "filename": row["original_filename"], "content_sha256": row["content_sha256"],
                    "size_bytes": row["size_bytes"], "uploaded_at": row["uploaded_at"],
                }
                for row in requirements
            ]

    def upload_proposal_document(
        self, principal: Principal, proposal_id: str, requirement_id: str,
        file_stream, filename: str | None,
    ) -> dict[str, Any]:
        require_role(principal, "PI")
        with self.database.read() as connection:
            proposal = connection.execute(
                "SELECT opportunity_id, status FROM proposals WHERE id = ?", (proposal_id,)
            ).fetchone()
            if proposal is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            require_membership(connection, proposal_id, principal, "OWNER_PI")
            if proposal["status"] != "DRAFT":
                raise DomainError("invalid_state_transition", "Documents can only be uploaded to a draft", 409)
            self._assert_not_verified(connection, proposal_id)
            requirement = connection.execute(
                """
                SELECT id, name, max_size_bytes FROM opportunity_document_requirements
                WHERE id = ? AND opportunity_id = ? AND active = 1 AND required = 1
                """,
                (requirement_id, proposal["opportunity_id"]),
            ).fetchone()
            if requirement is None:
                raise DomainError("document_requirement_not_found", "Document requirement was not found", 404)

        try:
            staged = self.document_store.stage_pdf(file_stream, filename, requirement["max_size_bytes"])
        except DomainError as error:
            with self.database.transaction() as connection:
                current = connection.execute(
                    "SELECT status FROM proposals WHERE id = ?", (proposal_id,)
                ).fetchone()
                if current is not None and current["status"] == "DRAFT":
                    try:
                        require_membership(connection, proposal_id, principal, "OWNER_PI")
                    except DomainError:
                        raise error
                    self._audit(
                        connection, principal.id, "proposal.document_upload_rejected", proposal_id,
                        {"requirement_id": requirement_id, "reason": error.code},
                        _now(), outcome="DENIED",
                    )
            raise
        final_path = None
        try:
            with self.database.transaction() as connection:
                proposal = connection.execute(
                    "SELECT opportunity_id, status FROM proposals WHERE id = ?", (proposal_id,)
                ).fetchone()
                if proposal is None:
                    raise DomainError("proposal_not_found", "Proposal was not found", 404)
                require_membership(connection, proposal_id, principal, "OWNER_PI")
                if proposal["status"] != "DRAFT":
                    raise DomainError("invalid_state_transition", "Documents can only be uploaded to a draft", 409)
                self._assert_not_verified(connection, proposal_id)
                current_requirement = connection.execute(
                    "SELECT id FROM opportunity_document_requirements WHERE id = ? AND opportunity_id = ? AND active = 1 AND required = 1",
                    (requirement_id, proposal["opportunity_id"]),
                ).fetchone()
                if current_requirement is None:
                    raise DomainError("document_requirement_not_found", "Document requirement was not found", 404)
                version = connection.execute(
                    "SELECT COALESCE(MAX(version), 0) + 1 FROM proposal_documents "
                    "WHERE proposal_id = ? AND requirement_id = ?",
                    (proposal_id, requirement_id),
                ).fetchone()[0]
                previous_document = connection.execute(
                    "SELECT version FROM proposal_documents WHERE proposal_id = ? AND requirement_id = ? ORDER BY version DESC LIMIT 1",
                    (proposal_id, requirement_id),
                ).fetchone()
                final_path = self.document_store.promote(staged)
                document_id = str(uuid.uuid4())
                now = _now()
                connection.execute(
                    """
                    INSERT INTO proposal_documents
                        (id, proposal_id, requirement_id, version, original_filename,
                         storage_key, content_sha256, content_type, size_bytes, uploaded_by, uploaded_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'application/pdf', ?, ?, ?)
                    """,
                    (document_id, proposal_id, requirement_id, version, staged.original_filename,
                     staged.storage_key, staged.content_sha256, staged.size_bytes, principal.id, now),
                )
                self._audit(
                    connection, principal.id, "proposal.document_uploaded", proposal_id,
                    {"document_id": document_id, "requirement_id": requirement_id,
                     "requirement_name": requirement["name"],
                     "filename": staged.original_filename,
                     "previous_version": previous_document["version"] if previous_document else None,
                     "version": version, "sha256": staged.content_sha256,
                     "size_bytes": staged.size_bytes,
                     "reason": "New document version" if previous_document else "Initial document upload",
                     "documents": self._latest_documents(connection, proposal_id)}, now,
                )
                return {
                    "id": document_id, "proposal_id": proposal_id,
                    "requirement_id": requirement_id, "version": version,
                    "filename": staged.original_filename,
                    "content_sha256": staged.content_sha256,
                    "size_bytes": staged.size_bytes, "uploaded_at": now,
                }
        except Exception:
            if final_path is not None:
                final_path.unlink(missing_ok=True)
            self.document_store.discard(staged)
            raise

    def get_document_download(self, principal: Principal, proposal_id: str, document_id: str):
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            proposal = connection.execute(
                "SELECT id FROM proposals WHERE id = ?", (proposal_id,)
            ).fetchone()
            if proposal is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            require_membership(connection, proposal_id, principal)
            document = connection.execute(
                "SELECT * FROM proposal_documents WHERE id = ? AND proposal_id = ?",
                (document_id, proposal_id),
            ).fetchone()
            if document is None:
                raise DomainError("document_not_found", "Document was not found", 404)
            path = self.document_store.object_path(document["storage_key"])
            if not path.is_file():
                raise DomainError("document_unavailable", "Stored document is unavailable", 404)
            return path, document["original_filename"]

    def get_document_verification(self, principal: Principal, proposal_id: str) -> dict[str, Any]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            proposal = connection.execute(
                "SELECT id FROM proposals WHERE id = ?", (proposal_id,)
            ).fetchone()
            if proposal is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            require_membership(connection, proposal_id, principal)
            row = connection.execute(
                "SELECT * FROM document_verifications WHERE proposal_id = ?", (proposal_id,)
            ).fetchone()
            if row is None:
                return {"proposal_id": proposal_id, "status": "PENDING", "due_date": None,
                        "notes": "", "updated_by": None, "updated_at": None}
            return dict(row)

    def update_document_verification(
        self, principal: Principal, proposal_id: str, status: str, notes: str,
        due_date: date | None,
    ) -> dict[str, Any]:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        allowed = {"PENDING", "COMPLETE", "CHANGES_REQUIRED"}
        if status not in allowed:
            raise DomainError("invalid_verification_status", "Invalid document verification status", 422)
        now = _now()
        with self.database.transaction() as connection:
            proposal = connection.execute(
                "SELECT id, deadline, status FROM proposals WHERE id = ?", (proposal_id,)
            ).fetchone()
            if proposal is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            require_membership(connection, proposal_id, principal, "ASSIGNED_COORDINATOR")
            previous = connection.execute(
                "SELECT due_date, status, notes FROM document_verifications WHERE proposal_id = ?", (proposal_id,)
            ).fetchone()
            if previous and previous["status"] == "COMPLETE":
                raise DomainError("proposal_locked_after_verification", "Verified proposals are final in this workflow stage", 409)
            if proposal["status"] != "SUBMITTED":
                raise DomainError(
                    "proposal_not_under_office_review",
                    "The proposal must be sent to office review before coordinator verification",
                    409,
                )
            document_manifest = self._latest_documents(connection, proposal_id)
            missing_documents = [item["name"] for item in document_manifest if not item["document_id"]]
            if status == "COMPLETE" and missing_documents:
                raise DomainError("missing_required_documents", f"Required documents are missing: {', '.join(missing_documents)}", 422)
            effective_due_date = (
                due_date.isoformat() if due_date else
                (previous["due_date"] if previous else None)
            )
            if status in {"PENDING", "CHANGES_REQUIRED"} and effective_due_date is None:
                raise DomainError(
                    "verification_deadline_required",
                    "Set a document-verification deadline for pending work",
                    422,
                )
            if effective_due_date and proposal["deadline"] and effective_due_date > proposal["deadline"]:
                raise DomainError(
                    "verification_deadline_after_opportunity",
                    "The internal verification deadline cannot be after the opportunity deadline",
                    422,
                )
            connection.execute(
                """
                INSERT INTO document_verifications
                    (proposal_id, status, due_date, notes, updated_by, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(proposal_id) DO UPDATE SET
                    status = excluded.status, notes = excluded.notes,
                    due_date = COALESCE(excluded.due_date, document_verifications.due_date),
                    updated_by = excluded.updated_by, updated_at = excluded.updated_at
                """,
                (proposal_id, status, effective_due_date,
                 notes.strip(), principal.id, now),
            )
            self._audit(
                connection, principal.id, "documents.verification_updated", proposal_id,
                {
                    "status": status,
                    "previous_status": previous["status"] if previous else None,
                    "notes": notes.strip(),
                    "previous_notes": previous["notes"] if previous else "",
                    "due_date": effective_due_date,
                    "reason": notes.strip() or (
                        "Documents verified; the proposal is locked"
                        if status == "COMPLETE" else
                        "Document correction requested"
                        if status == "CHANGES_REQUIRED" else
                        "Document verification follow-up"
                    ),
                    "documents": document_manifest,
                },
                now,
            )
            if status == "COMPLETE":
                changed = connection.execute(
                    "UPDATE proposals SET status = 'VERIFIED', updated_at = ? WHERE id = ? AND status = 'SUBMITTED'",
                    (now, proposal_id),
                ).rowcount
                if changed != 1:
                    raise DomainError(
                        "proposal_not_under_office_review",
                        "Only a proposal under office review can become verified",
                        409,
                    )
                # Departmental reviews start only after the office has confirmed
                # the submitted version is complete. This keeps reviewers from
                # acting on an incomplete package and scopes each assignment to
                # the exact version they will review.
                self._assign_departmental_reviews(connection, principal, proposal_id, now)
            if status == "CHANGES_REQUIRED":
                connection.execute(
                    """UPDATE proposals SET status = 'DRAFT', submitted_version_id = NULL,
                              updated_at = ? WHERE id = ? AND status = 'SUBMITTED'""",
                    (now, proposal_id),
                )
            row = connection.execute(
                "SELECT * FROM document_verifications WHERE proposal_id = ?", (proposal_id,)
            ).fetchone()
            return dict(row)

    def _assign_departmental_reviews(self, connection, principal: Principal,
                                     proposal_id: str, now: str) -> None:
        proposal = connection.execute("""SELECT opportunity_id,submitted_version_id
            FROM proposals WHERE id=?""", (proposal_id,)).fetchone()
        if proposal is None or not proposal["submitted_version_id"]:
            raise DomainError("submitted_version_required", "A submitted proposal version is required", 409)
        routes = [("FINANCE", "FINANCE_REPRESENTATIVE")]
        names = {row["name"].casefold() for row in connection.execute("""
            SELECT name FROM opportunity_document_requirements
            WHERE opportunity_id=? AND active=1 AND required=1""", (proposal["opportunity_id"],))}
        if any(any(term in name for term in ("academic", "chair", "dean", "académic", "academica")) for name in names):
            routes.append(("ACADEMIC", "DEPARTMENT_APPROVER"))
        if any(any(term in name for term in ("ethic", "compliance", "ética", "etica")) for name in names):
            routes.append(("ETHICS", "COMPLIANCE_REPRESENTATIVE"))
        for review_type, assigned_role in routes:
            exists = connection.execute("""SELECT 1 FROM proposal_review_steps
                WHERE proposal_id=? AND proposal_version_id=? AND review_type=?""",
                (proposal_id, proposal["submitted_version_id"], review_type)).fetchone()
            if exists:
                continue
            reviewer = connection.execute("""SELECT a.user_id FROM institutional_role_assignments a
                JOIN users u ON u.id=a.user_id AND u.active=1
                WHERE a.role=? AND a.role=(SELECT effective.role FROM institutional_role_assignments effective
                    WHERE effective.user_id=a.user_id
                    ORDER BY effective.is_primary DESC,effective.role LIMIT 1)
                ORDER BY a.is_primary DESC,a.assigned_at,a.user_id LIMIT 1""", (assigned_role,)).fetchone()
            if reviewer is None:
                raise DomainError("reviewer_not_configured",
                    f"No active reviewer is configured for role {assigned_role}", 409)
            connection.execute("""INSERT INTO proposal_review_steps
                (id,proposal_id,proposal_version_id,review_type,assigned_role,assigned_to,status,assigned_at)
                VALUES (?,?,?,?,?,?,'PENDING',?)""", (str(uuid.uuid4()), proposal_id,
                proposal["submitted_version_id"], review_type, assigned_role, reviewer["user_id"], now))

    def list_notifications(self, principal: Principal) -> list[dict[str, Any]]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        today = date.today()
        with self.database.read() as connection:
            rows = connection.execute(
                """
                SELECT p.id AS proposal_id, p.title, v.status, v.due_date
                FROM document_verifications v
                JOIN proposals p ON p.id = v.proposal_id
                JOIN proposal_memberships m ON m.proposal_id = p.id
                WHERE m.user_id = ? AND v.status IN ('PENDING', 'CHANGES_REQUIRED')
                  AND v.due_date IS NOT NULL
                ORDER BY v.due_date
                """,
                (principal.id,),
            ).fetchall()
            notices = []
            for row in rows:
                due = date.fromisoformat(row["due_date"])
                days = (due - today).days
                if days <= 7:
                    notices.append({
                        "proposal_id": row["proposal_id"], "title": row["title"],
                        "status": row["status"], "due_date": row["due_date"],
                        "days_remaining": days,
                        "message": "Deadline overdue" if days < 0 else
                                   "Deadline is today" if days == 0 else
                                   f"Document verification due in {days} days",
                    })
            clarification_rows = connection.execute("""SELECT c.id AS clarification_id,c.proposal_id,
                p.title,c.question,c.due_date FROM sponsor_clarifications c
                JOIN proposals p ON p.id=c.proposal_id
                JOIN proposal_memberships m ON m.proposal_id=p.id
                WHERE m.user_id=? AND c.status='OPEN' AND c.due_date IS NOT NULL ORDER BY c.due_date""",
                (principal.id,)).fetchall()
            for row in clarification_rows:
                due = date.fromisoformat(row["due_date"])
                days = (due-today).days
                if days <= 7:
                    notices.append({"kind":"SPONSOR_CLARIFICATION","proposal_id":row["proposal_id"],
                        "clarification_id":row["clarification_id"],"title":row["title"],"question":row["question"],
                        "due_date":row["due_date"],"days_remaining":days,
                        "message":"Sponsor clarification is overdue" if days<0 else "Sponsor clarification due soon"})
            return notices

    def list_workflow_notifications(self, principal: Principal) -> list[dict[str, Any]]:
        """Return current role-scoped next actions, without granting access to linked records."""
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            rows = connection.execute("""SELECT p.id AS proposal_id,p.title,p.status,p.submitted_version_id,
                v.status AS verification_status,
                (SELECT COUNT(*) FROM opportunity_document_requirements r
                    WHERE r.opportunity_id=p.opportunity_id AND r.active=1 AND r.required=1
                    AND NOT EXISTS (SELECT 1 FROM proposal_documents d
                        WHERE d.proposal_id=p.id AND d.requirement_id=r.id)) AS missing_documents,
                (SELECT COUNT(*) FROM proposal_review_steps r WHERE r.proposal_id=p.id
                    AND r.proposal_version_id=p.submitted_version_id AND r.status!='APPROVED') AS open_reviews,
                (SELECT COUNT(*) FROM proposal_institutional_authorizations a WHERE a.proposal_id=p.id
                    AND a.proposal_version_id=p.submitted_version_id) AS authorized,
                (SELECT COUNT(*) FROM proposal_submission_events s WHERE s.proposal_id=p.id
                    AND s.proposal_version_id=p.submitted_version_id) AS sponsor_submitted,
                (SELECT d.outcome FROM sponsor_decisions d WHERE d.proposal_id=p.id
                    AND d.proposal_version_id=p.submitted_version_id ORDER BY d.recorded_at DESC,d.rowid DESC LIMIT 1) AS sponsor_outcome,
                EXISTS (SELECT 1 FROM funded_projects f WHERE f.proposal_id=p.id) AS project_active
                FROM proposals p JOIN proposal_memberships m ON m.proposal_id=p.id
                LEFT JOIN document_verifications v ON v.proposal_id=p.id
                WHERE m.user_id=? ORDER BY p.updated_at DESC""", (principal.id,)).fetchall()
            notices = []
            for row in rows:
                item = dict(row)
                if principal.role == "PI":
                    if item["status"] == "DRAFT":
                        count = item["missing_documents"]
                        message = (f"{count} required document(s) are missing before the proposal can be submitted."
                                   if count else "The draft is ready to submit for review.")
                        notices.append({"kind": "PROPOSAL_ACTION", "proposal_id": item["proposal_id"],
                                        "title": item["title"] or "Untitled draft", "message": message,
                                        "action_required": bool(count)})
                    elif item["status"] == "SUBMITTED":
                        notices.append({"kind": "PROPOSAL_STATUS", "proposal_id": item["proposal_id"],
                                        "title": item["title"] or "Proposal", "message": "The office is reviewing the documents.",
                                        "action_required": False})
                    elif item["status"] == "VERIFIED":
                        if item["open_reviews"]:
                            message = "Institutional reviewers still have pending reviews."
                        elif not item["authorized"]:
                            message = "Documents are verified; institutional authorization is still required."
                        elif not item["sponsor_submitted"]:
                            message = "Proposal authorized; sponsor submission must be recorded."
                        elif item["sponsor_outcome"] is None:
                            message = "The proposal was submitted to the sponsor; a decision is pending."
                        elif item["sponsor_outcome"] == "AWARDED" and not item["project_active"]:
                            message = "Funding confirmed; the coordinator must activate the project."
                        else:
                            continue
                        notices.append({"kind": "PROPOSAL_STATUS", "proposal_id": item["proposal_id"],
                                        "title": item["title"] or "Proposal", "message": message,
                                        "action_required": False})
                elif item["status"] == "SUBMITTED" and item["verification_status"] != "COMPLETE":
                    notices.append({"kind": "PROPOSAL_ACTION", "proposal_id": item["proposal_id"],
                                    "title": item["title"] or "Proposal", "message": "Review documents and set the internal deadline.",
                                    "action_required": True})
                elif item["status"] == "VERIFIED":
                    if item["open_reviews"]:
                        message = f"There are {item['open_reviews']} pending institutional reviews."
                    elif not item["authorized"]:
                        message = "Record institutional authorization for the verified version."
                    elif not item["sponsor_submitted"]:
                        message = "Record the proposal submission to the sponsor."
                    elif item["sponsor_outcome"] is None:
                        message = "Record the sponsor's response."
                    elif item["sponsor_outcome"] == "AWARDED" and not item["project_active"]:
                        message = "Activate the funded project."
                    else:
                        continue
                    notices.append({"kind": "PROPOSAL_ACTION", "proposal_id": item["proposal_id"],
                                    "title": item["title"] or "Proposal", "message": message,
                                    "action_required": not item["open_reviews"] and
                                        (not item["authorized"] or not item["sponsor_submitted"] or
                                         (item["sponsor_outcome"] == "AWARDED" and not item["project_active"]))})
            return notices

    def list_recent_proposal_activity(self, principal: Principal, limit: int = 8) -> list[dict[str, Any]]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        limit = max(1, min(limit, 20))
        with self.database.read() as connection:
            rows = connection.execute("""SELECT a.event_type,a.occurred_at,p.id AS proposal_id,p.title
                FROM audit_events a JOIN proposals p ON p.id=a.entity_id
                JOIN proposal_memberships m ON m.proposal_id=p.id
                WHERE a.entity_type='Proposal' AND a.outcome='SUCCESS' AND m.user_id=?
                  AND a.event_type IN ('proposal.submitted','proposal.coordinator_assigned',
                    'documents.verification_updated','proposal.review_decided',
                    'proposal.institutionally_authorized','proposal.sponsor_submitted',
                    'sponsor.decision_recorded','sponsor.clarification_recorded',
                    'sponsor.clarification_responded')
                ORDER BY a.occurred_at DESC,a.id DESC LIMIT ?""", (principal.id, limit)).fetchall()
            labels = {
                "proposal.submitted": "The proposal was submitted for institutional review.",
                "proposal.coordinator_assigned": "A coordinator was assigned to the proposal.",
                "documents.verification_updated": "Document verification was updated.",
                "proposal.review_decided": "An institutional reviewer recorded a decision.",
                "proposal.institutionally_authorized": "Institutional authorization was recorded.",
                "proposal.sponsor_submitted": "Sponsor submission was recorded.",
                "sponsor.decision_recorded": "The sponsor decision was recorded.",
                "sponsor.clarification_recorded": "The sponsor requested clarification.",
                "sponsor.clarification_responded": "A response to sponsor clarification was recorded.",
            }
            return [{"kind": "PROPOSAL_ACTIVITY", "proposal_id": row["proposal_id"],
                     "title": row["title"] or "Proposal", "event_type": row["event_type"],
                     "occurred_at": row["occurred_at"], "message": labels[row["event_type"]]}
                    for row in rows]

    def get_proposal(self, principal: Principal, proposal_id: str) -> dict[str, Any]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            row = connection.execute(
                """SELECT p.*, o.title AS opportunity_title,
                          o.description AS opportunity_description,
                          v.status AS verification_status
                   FROM proposals p JOIN opportunities o ON o.id = p.opportunity_id
                   LEFT JOIN document_verifications v ON v.proposal_id = p.id
                   WHERE p.id = ?""",
                (proposal_id,),
            ).fetchone()
            if row is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            require_membership(connection, proposal_id, principal)
            return _proposal(row)

    def delete_proposal(self, principal: Principal, proposal_id: str) -> dict[str, Any]:
        require_role(principal, "PI")
        stored_files = []
        with self.database.transaction() as connection:
            proposal = connection.execute(
                """SELECT p.id, v.status AS verification_status FROM proposals p
                   LEFT JOIN document_verifications v ON v.proposal_id = p.id WHERE p.id = ?""", (proposal_id,)
            ).fetchone()
            if proposal is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            require_membership(connection, proposal_id, principal, "OWNER_PI")
            self._assert_not_verified(connection, proposal_id)
            connection.execute("PRAGMA defer_foreign_keys = ON")
            keys = connection.execute(
                "SELECT storage_key FROM proposal_documents WHERE proposal_id = ?",
                (proposal_id,),
            ).fetchall()
            stored_files = [self.document_store.object_path(row["storage_key"]) for row in keys]
            connection.execute(
                "DELETE FROM notification_outbox WHERE aggregate_id = ?", (proposal_id,)
            )
            connection.execute("DELETE FROM sponsor_clarifications WHERE proposal_id=?", (proposal_id,))
            connection.execute("DELETE FROM proposal_submission_events WHERE proposal_id=?", (proposal_id,))
            connection.execute("DELETE FROM proposal_review_steps WHERE proposal_id=?", (proposal_id,))
            connection.execute("DELETE FROM sponsor_decisions WHERE proposal_id=?", (proposal_id,))
            connection.execute(
                "DELETE FROM audit_events WHERE entity_type = 'Proposal' AND entity_id = ?",
                (proposal_id,),
            )
            connection.execute(
                "DELETE FROM proposal_documents WHERE proposal_id = ?", (proposal_id,)
            )
            connection.execute(
                "DELETE FROM proposal_versions WHERE proposal_id = ?", (proposal_id,)
            )
            connection.execute(
                "DELETE FROM document_verifications WHERE proposal_id = ?", (proposal_id,)
            )
            connection.execute(
                "DELETE FROM proposal_memberships WHERE proposal_id = ?", (proposal_id,)
            )
            connection.execute("DELETE FROM proposals WHERE id = ?", (proposal_id,))
        for path in stored_files:
            path.unlink(missing_ok=True)
        return {"proposal_id": proposal_id, "deleted": True}

    def update_draft(
        self,
        principal: Principal,
        proposal_id: str,
        updates: dict[str, Any],
        expected_version: int,
    ) -> dict[str, Any]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        if not updates:
            raise DomainError("empty_update", "At least one proposal field must be provided", 422)
        allowed_fields = {"title", "abstract", "requested_amount"}
        invalid_fields = set(updates) - allowed_fields
        if invalid_fields:
            raise DomainError(
                "invalid_update_fields",
                f"Fields cannot be updated: {', '.join(sorted(invalid_fields))}",
                422,
            )
        if "requested_amount" in updates and updates["requested_amount"] is not None:
            try:
                updates["requested_amount"] = float(updates["requested_amount"])
            except (TypeError, ValueError):
                raise DomainError("invalid_requested_amount", "Requested amount must be numeric", 422)
            if not math.isfinite(updates["requested_amount"]) or updates["requested_amount"] < 0:
                raise DomainError("invalid_requested_amount", "Requested amount must be finite and non-negative", 422)

        with self.database.transaction() as connection:
            row = connection.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
            if row is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            relationship = "OWNER_PI" if principal.role == "PI" else "ASSIGNED_COORDINATOR"
            require_membership(connection, proposal_id, principal, relationship)
            if row["version"] != expected_version:
                raise DomainError(
                    "stale_proposal_version",
                    f"Expected version {expected_version}; current version is {row['version']}",
                    409,
                )
            if row["status"] != "DRAFT":
                raise DomainError(
                    "invalid_state_transition",
                    f"A proposal in {row['status']} state cannot be edited",
                    409,
                )
            self._assert_not_verified(connection, proposal_id)
            field_changes = {
                field: {"from": row[field], "to": updates[field]} for field in updates
            }

            assignments = ", ".join(f"{field} = ?" for field in updates)
            now = _now()
            new_version = expected_version + 1
            changed = connection.execute(
                f"""
                UPDATE proposals
                SET {assignments}, version = ?, updated_at = ?
                WHERE id = ? AND status = 'DRAFT' AND version = ?
                """,
                (*updates.values(), new_version, now, proposal_id, expected_version),
            ).rowcount
            if changed != 1:
                raise DomainError(
                    "stale_proposal_version",
                    "Proposal changed while the update was being processed",
                    409,
                )

            self._audit(
                connection,
                principal.id,
                "proposal.updated",
                proposal_id,
                {
                    "fields": sorted(updates),
                    "changes": field_changes,
                    "version": new_version,
                    "reason": "The researcher updated the proposal details",
                    "documents": self._latest_documents(connection, proposal_id),
                },
                now,
            )
            updated = connection.execute(
                "SELECT * FROM proposals WHERE id = ?", (proposal_id,)
            ).fetchone()
            return _proposal(updated)

    def submit_proposal(
        self,
        principal: Principal,
        proposal_id: str,
        expected_version: int,
    ) -> dict[str, Any]:
        require_role(principal, "PI")
        now = _now()
        with self.database.transaction() as connection:
            row = connection.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
            if row is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            require_membership(connection, proposal_id, principal, "OWNER_PI")
            if row["version"] != expected_version:
                raise DomainError(
                    "stale_proposal_version",
                    f"Expected version {expected_version}; current version is {row['version']}",
                    409,
                )
            if row["status"] != "DRAFT":
                raise DomainError(
                    "invalid_state_transition",
                    f"A proposal in {row['status']} state cannot be submitted",
                    409,
                )
            self._assert_not_verified(connection, proposal_id)

            proposal = _proposal(row)
            validate_submission(proposal)
            requirements = connection.execute(
                """
                SELECT r.id, r.name FROM opportunity_document_requirements r
                WHERE r.opportunity_id = ? AND r.active = 1 AND r.required = 1
                ORDER BY r.name
                """,
                (proposal["opportunity_id"],),
            ).fetchall()
            missing_documents = []
            for requirement in requirements:
                latest = connection.execute(
                    """
                    SELECT id FROM proposal_documents
                    WHERE proposal_id = ? AND requirement_id = ?
                    ORDER BY version DESC LIMIT 1
                    """,
                    (proposal_id, requirement["id"]),
                ).fetchone()
                if latest is None:
                    missing_documents.append(requirement["name"])
            if missing_documents:
                raise DomainError(
                    "missing_required_documents",
                    f"Upload all required documents before submission: {', '.join(missing_documents)}",
                    422,
                )
            document_manifest = self._latest_documents(connection, proposal_id)
            snapshot = {
                "proposal_id": proposal["id"],
                "opportunity_id": proposal["opportunity_id"],
                "title": proposal["title"].strip(),
                "sponsor": proposal["sponsor"].strip(),
                "abstract": proposal["abstract"].strip(),
                "requested_amount": proposal["requested_amount"],
                "deadline": proposal["deadline"],
                "documents": document_manifest,
            }
            snapshot_json = _json(snapshot)
            content_hash = hashlib.sha256(snapshot_json.encode("utf-8")).hexdigest()
            version_id = str(uuid.uuid4())
            sequence = connection.execute(
                "SELECT COALESCE(MAX(sequence), 0) + 1 FROM proposal_versions WHERE proposal_id = ?",
                (proposal_id,),
            ).fetchone()[0]
            connection.execute(
                """
                INSERT INTO proposal_versions
                    (id, proposal_id, sequence, snapshot_json, content_hash, created_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (version_id, proposal_id, sequence, snapshot_json, content_hash, principal.id, now),
            )
            changed = connection.execute(
                """
                UPDATE proposals
                SET status = 'SUBMITTED', version = ?, submitted_version_id = ?, updated_at = ?
                WHERE id = ? AND status = 'DRAFT' AND version = ?
                """,
                (expected_version + 1, version_id, now, proposal_id, expected_version),
            ).rowcount
            if changed != 1:
                raise DomainError(
                    "stale_proposal_version",
                    "Proposal changed while submission was being processed",
                    409,
                )

            audit_id = self._audit(
                connection,
                principal.id,
                "proposal.submitted",
                proposal_id,
                {"version_id": version_id, "content_hash": content_hash,
                 "reason": "The proposal was submitted for office review with these documents",
                 "documents": document_manifest},
                now,
            )
            connection.execute(
                """
                INSERT INTO notification_outbox
                    (id, event_key, event_type, aggregate_id, payload_json, created_at)
                VALUES (?, ?, 'proposal.submitted', ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    audit_id,
                    proposal_id,
                    _json({"proposal_id": proposal_id, "version_id": version_id}),
                    now,
                ),
            )
            connection.execute(
                """UPDATE document_verifications
                   SET status = 'PENDING', notes = '', updated_by = ?, updated_at = ?
                   WHERE proposal_id = ?""",
                (principal.id, now, proposal_id),
            )
            submitted = connection.execute(
                "SELECT * FROM proposals WHERE id = ?", (proposal_id,)
            ).fetchone()
            return _proposal(submitted)

    def get_proposal_reviews(self, principal: Principal, proposal_id: str) -> list[dict[str, Any]]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            if connection.execute("SELECT 1 FROM proposals WHERE id=?", (proposal_id,)).fetchone() is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            require_membership(connection, proposal_id, principal)
            return [dict(row) for row in connection.execute("""SELECT id,proposal_version_id,review_type,
                assigned_role,status,notes,assigned_at,reviewed_by,reviewed_at FROM proposal_review_steps
                WHERE proposal_id=? ORDER BY assigned_at,review_type""", (proposal_id,)).fetchall()]

    def list_my_reviews(self, principal: Principal) -> list[dict[str, Any]]:
        require_role(principal, "FINANCE_REPRESENTATIVE", "DEPARTMENT_APPROVER", "COMPLIANCE_REPRESENTATIVE")
        with self.database.read() as connection:
            rows = connection.execute("""SELECT r.id AS review_id,r.proposal_id,
                r.proposal_version_id,r.review_type,r.assigned_role,r.status,r.notes,r.assigned_at,
                p.title,p.sponsor,p.requested_amount,p.deadline
                FROM proposal_review_steps r JOIN proposals p ON p.id=r.proposal_id
                WHERE r.assigned_role=? AND r.assigned_to=? AND r.status='PENDING'
                  AND r.proposal_version_id=p.submitted_version_id
                  AND p.status='VERIFIED'
                  AND EXISTS (SELECT 1 FROM document_verifications v
                              WHERE v.proposal_id=p.id AND v.status='COMPLETE')
                ORDER BY r.assigned_at""", (principal.role, principal.id)).fetchall()
            reviews = []
            expected = {"FINANCE": ("budget", "presupuesto", "financial"),
                        "ACADEMIC": ("academic", "chair", "dean", "revisión", "compromiso"),
                        "ETHICS": ("ethic", "compliance", "ética")}
            for row in rows:
                review = dict(row)
                terms = expected.get(row["review_type"], ())
                version = connection.execute("SELECT snapshot_json FROM proposal_versions WHERE id=? AND proposal_id=?",
                    (row["proposal_version_id"], row["proposal_id"])).fetchone()
                manifest = json.loads(version["snapshot_json"]).get("documents", []) if version else []
                doc_ids = [item.get("document_id") for item in manifest if item.get("document_id")]
                doc = connection.execute("""SELECT d.id AS document_id,d.original_filename AS filename,
                    req.name AS requirement_name,d.version FROM proposal_documents d
                    JOIN opportunity_document_requirements req ON req.id=d.requirement_id
                    WHERE d.proposal_id=? AND d.id IN (SELECT value FROM json_each(?))
                    ORDER BY d.uploaded_at DESC""", (row["proposal_id"], json.dumps(doc_ids))).fetchall()
                matching = next((dict(d) for d in doc if any(term in d["requirement_name"].lower() for term in terms)), None)
                review["document"] = matching
                reviews.append(review)
            return reviews

    def list_my_review_history(self, principal: Principal) -> list[dict[str, Any]]:
        """Return completed decisions made by this reviewer, scoped to their assignments."""
        require_role(principal, "FINANCE_REPRESENTATIVE", "DEPARTMENT_APPROVER", "COMPLIANCE_REPRESENTATIVE")
        with self.database.read() as connection:
            rows = connection.execute("""SELECT r.id AS review_id,r.proposal_id,r.proposal_version_id,
                r.review_type,r.assigned_role,r.status,r.notes,r.assigned_at,r.reviewed_by,r.reviewed_at,
                p.title,p.sponsor
                FROM proposal_review_steps r JOIN proposals p ON p.id=r.proposal_id
                WHERE r.assigned_role=? AND r.assigned_to=? AND r.status!='PENDING'
                ORDER BY r.reviewed_at DESC,r.assigned_at DESC""", (principal.role, principal.id)).fetchall()
            return [dict(row) for row in rows]

    def get_review_document_download(self, principal: Principal, review_id: str):
        require_role(principal, "FINANCE_REPRESENTATIVE", "DEPARTMENT_APPROVER", "COMPLIANCE_REPRESENTATIVE")
        with self.database.read() as connection:
            review = connection.execute("""SELECT * FROM proposal_review_steps
                WHERE id=? AND assigned_to=? AND assigned_role=? AND status='PENDING'
                  AND EXISTS (SELECT 1 FROM proposals p WHERE p.id=proposal_review_steps.proposal_id
                              AND p.status='VERIFIED' AND p.submitted_version_id=proposal_review_steps.proposal_version_id)
                  AND EXISTS (SELECT 1 FROM document_verifications v
                              WHERE v.proposal_id=proposal_review_steps.proposal_id AND v.status='COMPLETE')""",
                (review_id, principal.id, principal.role)).fetchone()
            if review is None:
                raise DomainError("review_not_found", "No pending review assigned to this account", 404)
            terms = {"FINANCE": ("budget", "presupuesto", "financial"),
                     "ACADEMIC": ("academic", "chair", "dean", "revisión", "compromiso"),
                     "ETHICS": ("ethic", "compliance", "ética")}.get(review["review_type"], ())
            version = connection.execute("SELECT snapshot_json FROM proposal_versions WHERE id=? AND proposal_id=?",
                (review["proposal_version_id"], review["proposal_id"])).fetchone()
            manifest = json.loads(version["snapshot_json"]).get("documents", []) if version else []
            doc_ids = [item.get("document_id") for item in manifest if item.get("document_id")]
            documents = connection.execute("""SELECT d.*,req.name AS requirement_name FROM proposal_documents d
                JOIN opportunity_document_requirements req ON req.id=d.requirement_id
                WHERE d.proposal_id=? AND d.id IN (SELECT value FROM json_each(?))
                ORDER BY d.uploaded_at DESC""", (review["proposal_id"], json.dumps(doc_ids))).fetchall()
            doc = next((d for d in documents if any(t in d["requirement_name"].lower() for t in terms)), None)
            if doc is None:
                raise DomainError("review_document_not_found", "The document for this review is unavailable", 404)
            path = self.document_store.object_path(doc["storage_key"])
            if not path.is_file():
                raise DomainError("document_unavailable", "Stored document is unavailable", 404)
            return path, doc["original_filename"]

    def decide_review(self, principal: Principal, review_id: str, decision: str, notes: str = "") -> dict[str, Any]:
        require_role(principal, "FINANCE_REPRESENTATIVE", "DEPARTMENT_APPROVER", "COMPLIANCE_REPRESENTATIVE")
        if decision not in {"APPROVED", "REJECTED", "CHANGES_REQUIRED"}:
            raise DomainError("invalid_review_decision", "Unsupported review decision", 422)
        now = _now()
        with self.database.transaction() as connection:
            review = connection.execute("SELECT * FROM proposal_review_steps WHERE id=?", (review_id,)).fetchone()
            if review is None:
                raise DomainError("review_not_found", "Review assignment was not found", 404)
            if review["assigned_role"] != principal.role or review["assigned_to"] != principal.id:
                raise DomainError("forbidden", "This review is assigned to a different reviewer", 403)
            proposal = connection.execute("SELECT submitted_version_id,status FROM proposals WHERE id=?", (review["proposal_id"],)).fetchone()
            if proposal["submitted_version_id"] != review["proposal_version_id"]:
                raise DomainError("stale_review", "This review is for an older proposal version", 409)
            verification = connection.execute("SELECT status FROM document_verifications WHERE proposal_id=?",
                (review["proposal_id"],)).fetchone()
            if proposal["status"] != "VERIFIED" or verification is None or verification["status"] != "COMPLETE":
                raise DomainError("documents_not_verified", "Office verification must be complete before departmental review", 409)
            if review["status"] != "PENDING":
                raise DomainError("review_already_decided", "This review has already been decided", 409)
            connection.execute("UPDATE proposal_review_steps SET status=?,notes=?,reviewed_by=?,reviewed_at=? WHERE id=?",
                               (decision, notes.strip(), principal.id, now, review_id))
            if decision == "CHANGES_REQUIRED":
                connection.execute(
                    """UPDATE proposals SET status = 'DRAFT', submitted_version_id = NULL,
                              updated_at = ? WHERE id = ? AND status = 'VERIFIED'""",
                    (now, review["proposal_id"]),
                )
                review_notes = notes.strip() or f"{review['review_type'].title()} review requested changes"
                connection.execute(
                    """UPDATE document_verifications
                       SET status = 'CHANGES_REQUIRED', notes = ?, updated_by = ?, updated_at = ?
                       WHERE proposal_id = ?""",
                    (review_notes, principal.id, now, review["proposal_id"]),
                )
            self._audit(connection, principal.id, "proposal.review_decided", review["proposal_id"],
                        {"review_id": review_id, "review_type": review["review_type"],
                         "proposal_version_id": review["proposal_version_id"], "decision": decision,
                         "notes": notes.strip()}, now)
        return {"review_id": review_id, "decision": decision, "reviewed_at": now}

    def get_submitted_version(
        self,
        principal: Principal,
        proposal_id: str,
        version_id: str,
    ) -> dict[str, Any]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            proposal = connection.execute(
                "SELECT id FROM proposals WHERE id = ?", (proposal_id,)
            ).fetchone()
            if proposal is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            require_membership(connection, proposal_id, principal)
            row = connection.execute(
                "SELECT * FROM proposal_versions WHERE id = ? AND proposal_id = ?",
                (version_id, proposal_id),
            ).fetchone()
            if row is None:
                raise DomainError("proposal_version_not_found", "Proposal version was not found", 404)
            return {
                "id": row["id"],
                "proposal_id": row["proposal_id"],
                "sequence": row["sequence"],
                "snapshot": json.loads(row["snapshot_json"]),
                "content_hash": row["content_hash"],
                "created_by": row["created_by"],
                "created_at": row["created_at"],
            }

    def get_audit_events(self, principal: Principal, proposal_id: str) -> list[dict[str, Any]]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as connection:
            proposal = connection.execute(
                "SELECT id FROM proposals WHERE id = ?", (proposal_id,)
            ).fetchone()
            if proposal is None:
                raise DomainError("proposal_not_found", "Proposal was not found", 404)
            require_membership(connection, proposal_id, principal)
            rows = connection.execute(
                """
                SELECT id, actor_id, event_type, entity_type, entity_id, outcome,
                       details_json, occurred_at
                FROM audit_events
                WHERE entity_type = 'Proposal' AND entity_id = ?
                ORDER BY occurred_at, id
                """,
                (proposal_id,),
            ).fetchall()
            return [
                {
                    "id": row["id"],
                    "actor_id": row["actor_id"],
                    "event_type": row["event_type"],
                    "entity_type": row["entity_type"],
                    "entity_id": row["entity_id"],
                    "outcome": row["outcome"],
                    "details": json.loads(row["details_json"]),
                    "occurred_at": row["occurred_at"],
                }
                for row in rows
            ]

    def _latest_documents(self, connection: sqlite3.Connection, proposal_id: str) -> list[dict[str, Any]]:
        return [
            dict(row)
            for row in connection.execute(
                """
                SELECT r.id AS requirement_id, r.name, r.required, d.id AS document_id,
                       d.version, d.original_filename AS filename, d.content_sha256,
                       d.size_bytes, d.uploaded_at
                FROM opportunity_document_requirements r
                LEFT JOIN proposal_documents d ON d.proposal_id = ? AND d.requirement_id = r.id
                  AND d.version = (
                      SELECT MAX(d2.version) FROM proposal_documents d2
                      WHERE d2.proposal_id = ? AND d2.requirement_id = r.id
                  )
                WHERE r.opportunity_id = (SELECT opportunity_id FROM proposals WHERE id = ?)
                  AND r.active = 1 AND r.required = 1
                ORDER BY r.name
                """,
                (proposal_id, proposal_id, proposal_id),
            ).fetchall()
        ]

    @staticmethod
    def _assert_not_verified(connection: sqlite3.Connection, proposal_id: str) -> None:
        row = connection.execute(
            "SELECT status FROM document_verifications WHERE proposal_id = ?",
            (proposal_id,),
        ).fetchone()
        if row and row["status"] == "COMPLETE":
            raise DomainError(
                "proposal_locked_after_verification",
                "Verified proposals cannot be changed or deleted in this workflow stage",
                409,
            )

    @staticmethod
    def _audit(
        connection: sqlite3.Connection,
        actor_id: str,
        event_type: str,
        proposal_id: str,
        details: dict[str, Any],
        occurred_at: str,
        outcome: str = "SUCCESS",
    ) -> str:
        audit_id = str(uuid.uuid4())
        connection.execute(
            """
            INSERT INTO audit_events (
                id, actor_id, event_type, entity_type, entity_id, outcome, details_json, occurred_at
            ) VALUES (?, ?, ?, 'Proposal', ?, ?, ?, ?)
            """,
            (audit_id, actor_id, event_type, proposal_id, outcome, _json(details), occurred_at),
        )
        return audit_id
