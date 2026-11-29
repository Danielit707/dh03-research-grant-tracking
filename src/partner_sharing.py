"""CR-03 partner sharing, revocation, listing and protected document delivery."""
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import uuid
from .database import Database
from .document_store import LocalDocumentStore
from .domain import DomainError
from .identity import Principal, require_role
from .partner_identity import PartnerPrincipal

def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")

class PartnerSharingService:
    def __init__(self, database: Database, document_store: LocalDocumentStore):
        self.database = database
        self.document_store = document_store

    def share_document(self, principal: Principal, document_id: str, partner_institution_id: str) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        now = _now()
        with self.database.transaction() as connection:
            document = connection.execute("SELECT id, proposal_id FROM proposal_documents WHERE id = ?", (document_id,)).fetchone()
            if document is None:
                raise DomainError("document_not_found", "Document was not found", 404)
            membership = connection.execute("SELECT relationship FROM proposal_memberships WHERE proposal_id = ? AND user_id = ?", (document["proposal_id"], principal.id)).fetchone()
            if membership is None or membership["relationship"] not in {"OWNER_PI", "ASSIGNED_COORDINATOR"}:
                raise DomainError("forbidden", "The user is not authorized for this proposal", 403)
            institution = connection.execute("""SELECT i.id FROM institutions i
                WHERE i.id=? AND i.active=1 AND EXISTS (
                    SELECT 1 FROM partner_accounts p WHERE p.institution_id=i.id AND p.active=1)""",
                (partner_institution_id,)).fetchone()
            if institution is None:
                raise DomainError("partner_institution_not_found", "Active partner institution was not found", 404)
            existing = connection.execute("""SELECT id FROM document_share_grants
                WHERE document_id=? AND institution_id=? AND revoked_at IS NULL""",
                (document_id, partner_institution_id)).fetchone()
            if existing:
                raise DomainError("share_already_active", "This document is already shared with the institution", 409)
            audience_anchor = connection.execute("""SELECT id FROM partner_accounts
                WHERE institution_id=? AND active=1 ORDER BY id LIMIT 1""",
                (partner_institution_id,)).fetchone()["id"]
            grant_id = str(uuid.uuid4())
            connection.execute("""INSERT INTO document_share_grants
                (id, document_id, proposal_id, partner_account_id, institution_id, share_scope, granted_by, granted_at)
                VALUES (?, ?, ?, ?, ?, 'INSTITUTION', ?, ?)""",
                (grant_id, document_id, document["proposal_id"], audience_anchor,
                 partner_institution_id, principal.id, now))
            return {"grant_id": grant_id, "document_id": document_id,
                    "partner_institution_id": partner_institution_id, "granted_at": now}

    def share_project_deliverable(self, principal: Principal, version_id: str,
                                  partner_institution_id: str) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        now = _now()
        with self.database.transaction() as connection:
            record = connection.execute("""SELECT r.id, p.proposal_id FROM project_deliverable_versions v
                JOIN project_deliverable_records r ON r.id=v.deliverable_id
                JOIN funded_projects p ON p.id=r.project_id AND p.status='ACTIVE' WHERE v.id=?""",
                (version_id,)).fetchone()
            if record is None:
                raise DomainError("deliverable_not_found", "Project deliverable version was not found", 404)
            membership = connection.execute("SELECT relationship FROM proposal_memberships WHERE proposal_id=? AND user_id=?",
                                            (record["proposal_id"], principal.id)).fetchone()
            if membership is None or membership["relationship"] not in {"OWNER_PI", "ASSIGNED_COORDINATOR"}:
                raise DomainError("forbidden", "The user is not authorized for this project", 403)
            institution = connection.execute("""SELECT i.id FROM institutions i WHERE i.id=? AND i.active=1
                AND EXISTS (SELECT 1 FROM partner_accounts a WHERE a.institution_id=i.id AND a.active=1)""",
                (partner_institution_id,)).fetchone()
            if institution is None:
                raise DomainError("partner_institution_not_found", "Active partner institution was not found", 404)
            existing = connection.execute("""SELECT id FROM project_deliverable_share_grants
                WHERE deliverable_version_id=? AND institution_id=? AND revoked_at IS NULL""",
                (version_id, partner_institution_id)).fetchone()
            if existing:
                raise DomainError("share_already_active", "This deliverable version is already shared", 409)
            anchor = connection.execute("SELECT id FROM partner_accounts WHERE institution_id=? AND active=1 ORDER BY id LIMIT 1",
                                        (partner_institution_id,)).fetchone()["id"]
            grant_id = str(uuid.uuid4())
            connection.execute("""INSERT INTO project_deliverable_share_grants
                (id, deliverable_version_id, partner_account_id, institution_id, share_scope, granted_by, granted_at)
                VALUES (?, ?, ?, ?, 'INSTITUTION', ?, ?)""",
                (grant_id, version_id, anchor, partner_institution_id, principal.id, now))
            return {"grant_id": grant_id, "deliverable_version_id": version_id,
                    "partner_institution_id": partner_institution_id, "granted_at": now}

    def revoke_project_deliverable_share(self, principal: Principal, grant_id: str) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        now = _now()
        with self.database.transaction() as connection:
            grant = connection.execute("""SELECT g.id, p.proposal_id FROM project_deliverable_share_grants g
                JOIN project_deliverable_versions v ON v.id=g.deliverable_version_id
                JOIN project_deliverable_records r ON r.id=v.deliverable_id
                JOIN funded_projects p ON p.id=r.project_id WHERE g.id=? AND g.revoked_at IS NULL""",
                (grant_id,)).fetchone()
            if grant is None:
                raise DomainError("active_share_not_found", "Active share was not found", 404)
            membership = connection.execute("SELECT relationship FROM proposal_memberships WHERE proposal_id=? AND user_id=?",
                                            (grant["proposal_id"], principal.id)).fetchone()
            if membership is None or membership["relationship"] not in {"OWNER_PI", "ASSIGNED_COORDINATOR"}:
                raise DomainError("forbidden", "The user is not authorized for this project", 403)
            connection.execute("UPDATE project_deliverable_share_grants SET revoked_by=?, revoked_at=? WHERE id=?",
                               (principal.id, now, grant_id))
            return {"grant_id": grant_id, "revoked": True, "revoked_at": now}

    def revoke_share(self, principal: Principal, grant_id: str) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR")
        now = _now()
        with self.database.transaction() as connection:
            grant = connection.execute("SELECT id, proposal_id FROM document_share_grants WHERE id=? AND revoked_at IS NULL", (grant_id,)).fetchone()
            if grant is None:
                raise DomainError("active_share_not_found", "Active share was not found", 404)
            membership = connection.execute("SELECT relationship FROM proposal_memberships WHERE proposal_id=? AND user_id=?", (grant["proposal_id"], principal.id)).fetchone()
            if membership is None or membership["relationship"] not in {"OWNER_PI", "ASSIGNED_COORDINATOR"}:
                raise DomainError("forbidden", "The user is not authorized for this proposal", 403)
            connection.execute("UPDATE document_share_grants SET revoked_by=?, revoked_at=? WHERE id=?", (principal.id, now, grant_id))
            return {"grant_id": grant_id, "revoked": True, "revoked_at": now}

    def list_partner_documents(self, partner: PartnerPrincipal) -> list[dict]:
        now = _now()
        with self.database.transaction() as connection:
            rows = connection.execute("""SELECT g.id AS grant_id, d.id AS document_id,
                d.original_filename AS filename, d.content_type, d.size_bytes, d.content_sha256, g.granted_at,
                CASE WHEN f.id IS NOT NULL THEN pd.id END AS deliverable_id,
                CASE WHEN f.id IS NOT NULL THEN pd.title END AS deliverable_title,
                CASE WHEN f.id IS NOT NULL THEN pd.due_date END AS deliverable_due_date,
                f.id AS project_id, f.title AS project_title
                FROM document_share_grants g JOIN proposal_documents d ON d.id=g.document_id
                LEFT JOIN project_deliverables pd ON pd.document_id=d.id
                LEFT JOIN funded_projects f ON f.id=pd.project_id AND f.status='ACTIVE'
                JOIN partner_accounts p ON p.id=? AND p.active=1
                JOIN institutions i ON i.id=p.institution_id AND i.active=1
                WHERE g.revoked_at IS NULL AND (
                    (g.share_scope='INSTITUTION' AND g.institution_id=i.id) OR
                    (g.share_scope='ACCOUNT' AND g.partner_account_id=p.id))
                ORDER BY g.granted_at DESC""", (partner.id,)).fetchall()
            result = [dict(row) for row in rows]
            for item in result:
                connection.execute("""INSERT INTO partner_access_events
                    (id, partner_account_id, document_id, grant_id, event_type, outcome, occurred_at)
                    VALUES (?, ?, ?, ?, 'document.listed', 'SUCCESS', ?)""", (str(uuid.uuid4()), partner.id, item["document_id"], item["grant_id"], now))
            return result

    def get_partner_download(self, partner: PartnerPrincipal, document_id: str) -> tuple[Path, str]:
        now = _now()
        denied = False
        result: tuple[Path, str] | None = None
        with self.database.transaction() as connection:
            row = connection.execute("""SELECT g.id AS grant_id, d.storage_key, d.original_filename
                FROM document_share_grants g JOIN proposal_documents d ON d.id=g.document_id
                JOIN partner_accounts p ON p.id=? AND p.active=1
                JOIN institutions i ON i.id=p.institution_id AND i.active=1
                WHERE d.id=? AND g.revoked_at IS NULL AND (
                    (g.share_scope='INSTITUTION' AND g.institution_id=i.id) OR
                    (g.share_scope='ACCOUNT' AND g.partner_account_id=p.id))""", (partner.id, document_id)).fetchone()
            if row is None:
                connection.execute("""INSERT INTO partner_access_events
                    (id, partner_account_id, document_id, event_type, outcome, occurred_at)
                    VALUES (?, ?, ?, 'document.denied', 'DENIED', ?)""", (str(uuid.uuid4()), partner.id, document_id, now))
                denied = True
            else:
                path = self.document_store.object_path(row["storage_key"])
                if not path.is_file():
                    raise DomainError("document_unavailable", "Stored document is unavailable", 404)
                connection.execute("""INSERT INTO partner_access_events
                    (id, partner_account_id, document_id, grant_id, event_type, outcome, occurred_at)
                    VALUES (?, ?, ?, ?, 'document.downloaded', 'SUCCESS', ?)""", (str(uuid.uuid4()), partner.id, document_id, row["grant_id"], now))
                result = (path, row["original_filename"])
        if denied:
            # Raise after the transaction commits so the denied-access event is retained.
            raise DomainError("document_not_shared", "Document is unavailable to this partner", 404)
        assert result is not None
        return result

    def list_partner_project_deliverables(self, partner: PartnerPrincipal) -> list[dict]:
        now = _now()
        with self.database.transaction() as connection:
            rows = connection.execute("""SELECT g.id AS grant_id, v.id AS version_id,
                r.id AS deliverable_id, r.title AS deliverable_title, r.due_date,
                v.version, v.original_filename AS filename, v.content_type, v.size_bytes,
                v.content_sha256, p.id AS project_id, p.title AS project_title, g.granted_at
                FROM project_deliverable_share_grants g
                JOIN project_deliverable_versions v ON v.id=g.deliverable_version_id
                JOIN project_deliverable_records r ON r.id=v.deliverable_id
                JOIN funded_projects p ON p.id=r.project_id AND p.status='ACTIVE'
                JOIN partner_accounts a ON a.id=? AND a.active=1
                JOIN institutions i ON i.id=a.institution_id AND i.active=1
                WHERE g.revoked_at IS NULL AND ((g.share_scope='INSTITUTION' AND g.institution_id=i.id)
                    OR (g.share_scope='ACCOUNT' AND g.partner_account_id=a.id))
                ORDER BY g.granted_at DESC""", (partner.id,)).fetchall()
            result = [dict(row) for row in rows]
            for item in result:
                connection.execute("""INSERT INTO project_deliverable_access_events
                    (id, partner_account_id, deliverable_version_id, grant_id, event_type, outcome, occurred_at)
                    VALUES (?, ?, ?, ?, 'deliverable.listed', 'SUCCESS', ?)""",
                    (str(uuid.uuid4()), partner.id, item["version_id"], item["grant_id"], now))
            return result

    def get_partner_project_deliverable_download(self, partner: PartnerPrincipal,
                                                version_id: str) -> tuple[Path, str]:
        now = _now()
        denied = False
        result: tuple[Path, str] | None = None
        with self.database.transaction() as connection:
            row = connection.execute("""SELECT g.id AS grant_id, v.storage_key, v.original_filename
                FROM project_deliverable_share_grants g
                JOIN project_deliverable_versions v ON v.id=g.deliverable_version_id
                JOIN project_deliverable_records r ON r.id=v.deliverable_id
                JOIN funded_projects f ON f.id=r.project_id AND f.status='ACTIVE'
                JOIN partner_accounts a ON a.id=? AND a.active=1
                JOIN institutions i ON i.id=a.institution_id AND i.active=1
                WHERE v.id=? AND g.revoked_at IS NULL AND ((g.share_scope='INSTITUTION' AND g.institution_id=i.id)
                    OR (g.share_scope='ACCOUNT' AND g.partner_account_id=a.id))""", (partner.id, version_id)).fetchone()
            if row is None:
                connection.execute("""INSERT INTO project_deliverable_access_events
                    (id, partner_account_id, deliverable_version_id, event_type, outcome, occurred_at)
                    VALUES (?, ?, ?, 'deliverable.denied', 'DENIED', ?)""",
                    (str(uuid.uuid4()), partner.id, version_id, now))
                denied = True
            else:
                path = self.document_store.object_path(row["storage_key"])
                if not path.is_file():
                    raise DomainError("document_unavailable", "Stored deliverable is unavailable", 404)
                connection.execute("""INSERT INTO project_deliverable_access_events
                    (id, partner_account_id, deliverable_version_id, grant_id, event_type, outcome, occurred_at)
                    VALUES (?, ?, ?, ?, 'deliverable.downloaded', 'SUCCESS', ?)""",
                    (str(uuid.uuid4()), partner.id, version_id, row["grant_id"], now))
                result = (path, row["original_filename"])
        if denied:
            raise DomainError("deliverable_not_shared", "Deliverable is unavailable to this partner", 404)
        assert result is not None
        return result
