"""Monitoring, controlled change, and closure services for funded projects."""
from datetime import date, datetime, timezone
import json
import math
import uuid

from .database import Database
from .domain import DomainError
from .identity import Principal, require_role


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class ProjectLifecycleService:
    def __init__(self, database: Database):
        self.database = database

    @staticmethod
    def _member(connection, project_id: str, principal: Principal, active: bool = False):
        row = connection.execute("""SELECT p.id,p.proposal_id,p.title,p.status FROM funded_projects p
            WHERE p.id=? AND (EXISTS (SELECT 1 FROM proposal_memberships m WHERE m.proposal_id=p.proposal_id AND m.user_id=?)
            OR EXISTS (SELECT 1 FROM project_memberships pm WHERE pm.project_id=p.id AND pm.user_id=?))""",
            (project_id, principal.id, principal.id)).fetchone()
        if row is None:
            exists = connection.execute("SELECT 1 FROM funded_projects WHERE id=?", (project_id,)).fetchone()
            if not exists:
                raise DomainError("project_not_found", "Funded project was not found", 404)
            raise DomainError("forbidden", "The user is not authorized for this project", 403)
        if active and row["status"] != "ACTIVE":
            raise DomainError("project_not_active", "This project is not active", 409)
        return row

    @staticmethod
    def _event(connection, project_id: str, principal: Principal, event_type: str,
               entity_type: str, entity_id: str, details: dict, now: str):
        connection.execute("""INSERT INTO project_audit_events
            (id,project_id,actor_id,event_type,entity_type,entity_id,details_json,occurred_at)
            VALUES (?,?,?,?,?,?,?,?)""", (str(uuid.uuid4()), project_id, principal.id, event_type,
            entity_type, entity_id, json.dumps(details, sort_keys=True, ensure_ascii=False), now))

    def create_milestone(self, principal: Principal, project_id: str, title: str,
                         due_date: date, description: str = "", required: bool = True) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        if not title.strip():
            raise DomainError("invalid_milestone_title", "A milestone title is required", 422)
        now, item_id = _now(), str(uuid.uuid4())
        with self.database.transaction() as db:
            self._member(db, project_id, principal, active=True)
            db.execute("""INSERT INTO project_milestones
                (id,project_id,title,description,due_date,required,created_by,created_at)
                VALUES (?,?,?,?,?,?,?,?)""", (item_id, project_id, title.strip(), description.strip(),
                due_date.isoformat(), int(required), principal.id, now))
            self._event(db, project_id, principal, "milestone.created", "Milestone", item_id,
                        {"title": title.strip(), "due_date": due_date.isoformat(), "required": required}, now)
        return {"id": item_id, "project_id": project_id, "title": title.strip(),
                "description": description.strip(), "due_date": due_date.isoformat(), "status": "PLANNED",
                "required": required}

    def list_milestones(self, principal: Principal, project_id: str) -> list[dict]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        with self.database.read() as db:
            self._member(db, project_id, principal, active=True)
            return [dict(r) for r in db.execute("""SELECT id,title,description,due_date,status,required,
                created_at,completed_at FROM project_milestones WHERE project_id=? ORDER BY due_date,title""",
                (project_id,)).fetchall()]

    def set_milestone_status(self, principal: Principal, milestone_id: str, status: str) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        if status not in {"PLANNED", "IN_PROGRESS", "COMPLETED", "CANCELLED"}:
            raise DomainError("invalid_milestone_status", "Unsupported milestone status", 422)
        now = _now()
        with self.database.transaction() as db:
            milestone = db.execute("SELECT project_id FROM project_milestones WHERE id=?", (milestone_id,)).fetchone()
            if not milestone:
                raise DomainError("milestone_not_found", "Milestone was not found", 404)
            self._member(db, milestone["project_id"], principal, active=True)
            db.execute("UPDATE project_milestones SET status=?,completed_at=? WHERE id=?",
                       (status, now if status == "COMPLETED" else None, milestone_id))
            self._event(db, milestone["project_id"], principal, "milestone.status_changed", "Milestone",
                        milestone_id, {"status": status}, now)
        return {"id": milestone_id, "status": status}

    def create_date(self, principal: Principal, project_id: str, title: str,
                    category: str, due_date: date) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        if category not in {"REPORTING", "SPONSOR", "INSTITUTIONAL", "OTHER"}:
            raise DomainError("invalid_date_category", "Unsupported important-date category", 422)
        if not title.strip():
            raise DomainError("invalid_date_title", "An important-date title is required", 422)
        now, item_id = _now(), str(uuid.uuid4())
        with self.database.transaction() as db:
            self._member(db, project_id, principal, active=True)
            db.execute("""INSERT INTO project_important_dates
                (id,project_id,title,category,due_date,created_by,created_at) VALUES (?,?,?,?,?,?,?)""",
                (item_id, project_id, title.strip(), category, due_date.isoformat(), principal.id, now))
            self._event(db, project_id, principal, "important_date.created", "ImportantDate", item_id,
                        {"category": category, "due_date": due_date.isoformat()}, now)
        return {"id": item_id, "project_id": project_id, "title": title.strip(), "category": category,
                "due_date": due_date.isoformat(), "status": "OPEN"}

    def list_dates(self, principal: Principal, project_id: str | None = None,
                   include_completed: bool = False) -> list[dict]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        project_filter = " AND p.id=?" if project_id else ""
        completion = int(include_completed)
        per_source = [principal.id, principal.id]
        if project_id:
            per_source.append(project_id)
        per_source.append(completion)
        with self.database.read() as db:
            if project_id:
                self._member(db, project_id, principal)
            rows = db.execute(f"""SELECT p.id AS project_id,p.title AS project_title,d.id AS item_id,
                d.title,d.category,d.due_date,d.status,'IMPORTANT_DATE' AS source FROM project_important_dates d
                JOIN funded_projects p ON p.id=d.project_id
                WHERE (EXISTS (SELECT 1 FROM proposal_memberships m WHERE m.proposal_id=p.proposal_id AND m.user_id=?)
                OR EXISTS (SELECT 1 FROM project_memberships pm WHERE pm.project_id=p.id AND pm.user_id=?)){project_filter} AND (?=1 OR d.status='OPEN')
                UNION ALL SELECT p.id,p.title,x.id,x.title,'MILESTONE',x.due_date,x.status,'MILESTONE'
                FROM project_milestones x JOIN funded_projects p ON p.id=x.project_id
                WHERE (EXISTS (SELECT 1 FROM proposal_memberships m WHERE m.proposal_id=p.proposal_id AND m.user_id=?)
                OR EXISTS (SELECT 1 FROM project_memberships pm WHERE pm.project_id=p.id AND pm.user_id=?)){project_filter} AND (?=1 OR x.status NOT IN ('COMPLETED','CANCELLED'))
                UNION ALL SELECT p.id,p.title,r.id,r.title,'DELIVERABLE',r.due_date,
                    CASE WHEN r.review_status='ACCEPTED' THEN 'COMPLETED' ELSE 'OPEN' END,'DELIVERABLE'
                FROM project_deliverable_records r JOIN funded_projects p ON p.id=r.project_id
                WHERE (EXISTS (SELECT 1 FROM proposal_memberships m WHERE m.proposal_id=p.proposal_id AND m.user_id=?)
                OR EXISTS (SELECT 1 FROM project_memberships pm WHERE pm.project_id=p.id AND pm.user_id=?)){project_filter} AND r.due_date IS NOT NULL AND (?=1 OR r.review_status!='ACCEPTED')
                ORDER BY due_date""", (*per_source,*per_source,*per_source)).fetchall()
            today = date.today().isoformat()
            return [{**dict(r), "overdue": r["due_date"] < today and r["status"] not in {"COMPLETED", "CANCELLED"}}
                    for r in rows]

    def complete_date(self, principal: Principal, date_id: str) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        now = _now()
        with self.database.transaction() as db:
            row = db.execute("SELECT project_id FROM project_important_dates WHERE id=?", (date_id,)).fetchone()
            if not row:
                raise DomainError("important_date_not_found", "Important date was not found", 404)
            self._member(db, row["project_id"], principal, active=True)
            db.execute("UPDATE project_important_dates SET status='COMPLETED',completed_at=? WHERE id=?", (now, date_id))
            self._event(db, row["project_id"], principal, "important_date.completed", "ImportantDate", date_id, {}, now)
        return {"id": date_id, "status": "COMPLETED"}

    def propose_change(self, principal: Principal, project_id: str, change_type: str,
                       value, requires_rereview: bool = False) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        if change_type not in {"SCOPE", "SCHEDULE", "TEAM", "BUDGET"}:
            raise DomainError("invalid_change_type", "Unsupported project change type", 422)
        if change_type == "BUDGET":
            try:
                value = float(value)
            except (TypeError, ValueError):
                raise DomainError("invalid_budget", "Proposed budget must be numeric", 422)
            if not math.isfinite(value) or value < 0:
                raise DomainError("invalid_budget", "Proposed budget must be finite and non-negative", 422)
        now, change_id = _now(), str(uuid.uuid4())
        with self.database.transaction() as db:
            project = self._member(db, project_id, principal, active=True)
            state = db.execute("SELECT * FROM project_state WHERE project_id=?", (project_id,)).fetchone()
            field = {"SCOPE":"scope_text", "SCHEDULE":"schedule_json", "TEAM":"team_json", "BUDGET":"budget"}[change_type]
            original = state[field]
            if change_type in {"SCHEDULE", "TEAM"}:
                original = json.loads(original or ("{}" if change_type == "SCHEDULE" else "[]"))
            rereview = bool(requires_rereview or change_type in {"SCOPE", "BUDGET"})
            db.execute("""INSERT INTO project_changes
                (id,project_id,change_type,original_json,proposed_json,requires_rereview,submitted_by,submitted_at)
                VALUES (?,?,?,?,?,?,?,?)""", (change_id, project_id, change_type,
                json.dumps(original, sort_keys=True, ensure_ascii=False), json.dumps(value, sort_keys=True, ensure_ascii=False),
                int(rereview), principal.id, now))
            self._event(db, project_id, principal, "project.change_proposed", "ProjectChange", change_id,
                        {"change_type": change_type, "original": original, "proposed": value,
                         "requires_rereview": rereview}, now)
        return {"change_id": change_id, "project_id": project_id, "change_type": change_type,
                "original": original, "proposed": value, "requires_rereview": rereview, "status": "PENDING"}

    def list_changes(self, principal: Principal, project_id: str) -> list[dict]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        with self.database.read() as db:
            self._member(db, project_id, principal)
            rows = db.execute("SELECT * FROM project_changes WHERE project_id=? ORDER BY submitted_at", (project_id,)).fetchall()
            return [{**dict(r), "original": json.loads(r["original_json"]), "proposed": json.loads(r["proposed_json"]),
                     "requires_rereview": bool(r["requires_rereview"])} for r in rows]

    def review_change(self, principal: Principal, change_id: str, decision: str, notes: str = "") -> dict:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        if decision not in {"APPROVED", "REJECTED"}:
            raise DomainError("invalid_change_decision", "Decision must be APPROVED or REJECTED", 422)
        now = _now()
        with self.database.transaction() as db:
            change = db.execute("SELECT * FROM project_changes WHERE id=?", (change_id,)).fetchone()
            if not change:
                raise DomainError("project_change_not_found", "Project change was not found", 404)
            if change["status"] != "PENDING":
                raise DomainError("project_change_decided", "This change has already been reviewed", 409)
            project = db.execute("SELECT status FROM funded_projects WHERE id=?", (change["project_id"],)).fetchone()
            if project["status"] != "ACTIVE":
                raise DomainError("project_not_active", "Changes cannot be reviewed on a closed project", 409)
            assigned = db.execute("""SELECT 1 FROM proposal_memberships WHERE proposal_id=
                (SELECT proposal_id FROM funded_projects WHERE id=?) AND user_id=? AND relationship='ASSIGNED_COORDINATOR'""",
                (change["project_id"], principal.id)).fetchone()
            if assigned is None:
                raise DomainError("forbidden", "Only the assigned coordinator may review project changes", 403)
            if decision == "APPROVED":
                value = json.loads(change["proposed_json"])
                field = {"SCOPE":"scope_text", "SCHEDULE":"schedule_json", "TEAM":"team_json", "BUDGET":"budget"}[change["change_type"]]
                if change["change_type"] in {"SCHEDULE", "TEAM"}:
                    value = json.dumps(value, sort_keys=True, ensure_ascii=False)
                db.execute(f"UPDATE project_state SET {field}=?,updated_by=?,updated_at=? WHERE project_id=?",
                           (value, principal.id, now, change["project_id"]))
            db.execute("UPDATE project_changes SET status=?,reviewed_by=?,reviewed_at=?,review_notes=? WHERE id=?",
                       (decision, principal.id, now, notes.strip(), change_id))
            if decision == "APPROVED" and change["requires_rereview"]:
                db.execute("UPDATE project_state SET review_required=1,updated_by=?,updated_at=? WHERE project_id=?",
                           (principal.id,now,change["project_id"]))
            self._event(db, change["project_id"], principal, "project.change_reviewed", "ProjectChange", change_id,
                        {"decision": decision, "requires_rereview": bool(change["requires_rereview"]), "notes": notes.strip()}, now)
        return {"change_id": change_id, "status": decision, "reviewed_at": now}

    def review_deliverable(self, principal: Principal, deliverable_id: str, decision: str, notes: str = "") -> dict:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        if decision not in {"ACCEPTED", "REJECTED"}:
            raise DomainError("invalid_deliverable_decision", "Decision must be ACCEPTED or REJECTED", 422)
        now = _now()
        with self.database.transaction() as db:
            row = db.execute("SELECT project_id FROM project_deliverable_records WHERE id=?", (deliverable_id,)).fetchone()
            if not row:
                raise DomainError("deliverable_not_found", "Project deliverable was not found", 404)
            project = db.execute("SELECT status FROM funded_projects WHERE id=?", (row["project_id"],)).fetchone()
            if project["status"] != "ACTIVE":
                raise DomainError("project_not_active", "Deliverables cannot be reviewed on a closed project", 409)
            assigned = db.execute("""SELECT 1 FROM proposal_memberships WHERE proposal_id=
                (SELECT proposal_id FROM funded_projects WHERE id=?) AND user_id=? AND relationship='ASSIGNED_COORDINATOR'""",
                (row["project_id"], principal.id)).fetchone()
            if assigned is None:
                raise DomainError("forbidden", "Only the assigned coordinator may review deliverables", 403)
            db.execute("UPDATE project_deliverable_records SET review_status=? WHERE id=?", (decision, deliverable_id))
            self._event(db, row["project_id"], principal, "deliverable.reviewed", "ProjectDeliverable", deliverable_id,
                        {"decision": decision, "notes": notes.strip()}, now)
        return {"deliverable_id": deliverable_id, "review_status": decision}

    def dashboard(self, principal: Principal, project_id: str) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        with self.database.read() as db:
            project = self._member(db, project_id, principal)
            milestones = db.execute("SELECT COUNT(*) AS total,SUM(status='COMPLETED') AS done FROM project_milestones WHERE project_id=?", (project_id,)).fetchone()
            deliverables = db.execute("SELECT COUNT(*) AS total,SUM(review_status='ACCEPTED') AS accepted FROM project_deliverable_records WHERE project_id=?", (project_id,)).fetchone()
            pending = db.execute("SELECT COUNT(*) FROM project_changes WHERE project_id=? AND status='PENDING'", (project_id,)).fetchone()[0]
            rereview = db.execute("SELECT review_required FROM project_state WHERE project_id=?",(project_id,)).fetchone()[0]
            dates = self.list_dates(principal, project_id)
            return {"project_id": project_id, "title": project["title"], "status": project["status"],
                    "milestones_total": milestones["total"], "milestones_completed": milestones["done"] or 0,
                    "deliverables_total": deliverables["total"], "deliverables_accepted": deliverables["accepted"] or 0,
                    "overdue_count": sum(1 for d in dates if d["overdue"]), "pending_changes": pending,
                    "review_required": bool(rereview),
                    "next_dates": dates[:5]}

    def assignable_stakeholders(self, principal: Principal) -> list[dict]:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        with self.database.read() as db:
            return [dict(r) for r in db.execute("""SELECT u.id AS user_id,u.display_name FROM users u
                JOIN institutional_role_assignments a ON a.user_id=u.id
                WHERE a.role='PROJECT_STAKEHOLDER' AND u.active=1 ORDER BY u.display_name""").fetchall()]

    def list_members(self, principal: Principal, project_id: str) -> list[dict]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        with self.database.read() as db:
            project = self._member(db, project_id, principal)
            core = [dict(r) for r in db.execute("""SELECT u.id AS user_id,u.display_name,m.relationship,
                'proposal' AS membership_type FROM proposal_memberships m JOIN users u ON u.id=m.user_id
                WHERE m.proposal_id=?""",(project["proposal_id"],)).fetchall()]
            assigned = [dict(r) for r in db.execute("""SELECT u.id AS user_id,u.display_name,pm.relationship,
                'project' AS membership_type FROM project_memberships pm JOIN users u ON u.id=pm.user_id
                WHERE pm.project_id=?""",(project_id,)).fetchall()]
            return core + assigned

    def assign_stakeholder(self, principal: Principal, project_id: str, user_id: str) -> dict:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        now = _now()
        with self.database.transaction() as db:
            project = db.execute("SELECT proposal_id,status FROM funded_projects WHERE id=?",(project_id,)).fetchone()
            if project is None:
                raise DomainError("project_not_found","Funded project was not found",404)
            assigned = db.execute("SELECT 1 FROM proposal_memberships WHERE proposal_id=? AND user_id=? AND relationship='ASSIGNED_COORDINATOR'",
                                  (project["proposal_id"],principal.id)).fetchone()
            if assigned is None:
                raise DomainError("forbidden","Only the assigned coordinator may manage project membership",403)
            if project["status"]!="ACTIVE":
                raise DomainError("project_not_active","Stakeholders can only be assigned to active projects",409)
            target = db.execute("""SELECT u.id FROM users u JOIN institutional_role_assignments a ON a.user_id=u.id
                WHERE u.id=? AND u.active=1 AND a.role='PROJECT_STAKEHOLDER'""",(user_id,)).fetchone()
            if target is None:
                raise DomainError("stakeholder_not_found","Active project stakeholder was not found",404)
            db.execute("INSERT OR IGNORE INTO project_memberships (project_id,user_id,relationship,assigned_by,assigned_at) VALUES (?,?,'STAKEHOLDER',?,?)",
                       (project_id,user_id,principal.id,now))
            self._event(db,project_id,principal,"project.member_assigned","ProjectMembership",user_id,{"user_id":user_id},now)
        return {"project_id":project_id,"user_id":user_id,"relationship":"STAKEHOLDER","assigned_at":now}

    def remove_stakeholder(self, principal: Principal, project_id: str, user_id: str) -> dict:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        now = _now()
        with self.database.transaction() as db:
            project = db.execute("SELECT proposal_id,status FROM funded_projects WHERE id=?",(project_id,)).fetchone()
            if project is None:
                raise DomainError("project_not_found","Funded project was not found",404)
            if project["status"] != "ACTIVE":
                raise DomainError("project_not_active","Project membership cannot change after closure",409)
            assigned = db.execute("SELECT 1 FROM proposal_memberships WHERE proposal_id=? AND user_id=? AND relationship='ASSIGNED_COORDINATOR'",
                                  (project["proposal_id"],principal.id)).fetchone()
            if assigned is None:
                raise DomainError("forbidden","Only the assigned coordinator may manage project membership",403)
            deleted = db.execute("DELETE FROM project_memberships WHERE project_id=? AND user_id=?",(project_id,user_id)).rowcount
            if deleted:
                self._event(db,project_id,principal,"project.member_removed","ProjectMembership",user_id,{"user_id":user_id},now)
        return {"project_id":project_id,"user_id":user_id,"removed":bool(deleted)}

    def closure_readiness(self, principal: Principal, project_id: str) -> dict:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        with self.database.read() as db:
            project = self._member(db, project_id, principal)
            return self._closure_report(db, project_id, project["status"])

    def close_project(self, principal: Principal, project_id: str, notes: str = "") -> dict:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        now = _now()
        with self.database.transaction() as db:
            project = db.execute("SELECT * FROM funded_projects WHERE id=?", (project_id,)).fetchone()
            if not project:
                raise DomainError("project_not_found", "Funded project was not found", 404)
            assigned = db.execute("""SELECT 1 FROM proposal_memberships WHERE proposal_id=? AND user_id=?
                AND relationship='ASSIGNED_COORDINATOR'""", (project["proposal_id"], principal.id)).fetchone()
            if assigned is None:
                raise DomainError("forbidden", "Only the assigned coordinator may close this project", 403)
            if project["status"] == "CLOSED":
                raise DomainError("project_already_closed", "This project is already closed", 409)
            report = self._closure_report(db, project_id, project["status"])
            if not report["ready"]:
                raise DomainError("project_not_ready_to_close", "Required milestones, deliverables, or dates remain open", 409)
            db.execute("INSERT INTO project_closures (id,project_id,readiness_json,notes,closed_by,closed_at) VALUES (?,?,?,?,?,?)",
                       (str(uuid.uuid4()), project_id, json.dumps(report, sort_keys=True), notes.strip(), principal.id, now))
            db.execute("UPDATE funded_projects SET status='CLOSED' WHERE id=?", (project_id,))
            self._event(db, project_id, principal, "project.closed", "Project", project_id,
                        {"readiness": report, "notes": notes.strip()}, now)
        return {"project_id": project_id, "status": "CLOSED", "closed_at": now, "readiness": report}

    def complete_rereview(self, principal: Principal, project_id: str, notes: str = "") -> dict:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR")
        now = _now()
        with self.database.transaction() as db:
            project = db.execute("SELECT proposal_id,status FROM funded_projects WHERE id=?",(project_id,)).fetchone()
            if project is None:
                raise DomainError("project_not_found","Funded project was not found",404)
            assigned = db.execute("SELECT 1 FROM proposal_memberships WHERE proposal_id=? AND user_id=? AND relationship='ASSIGNED_COORDINATOR'",
                                  (project["proposal_id"],principal.id)).fetchone()
            if assigned is None:
                raise DomainError("forbidden","Only the assigned coordinator may complete renewed review",403)
            if project["status"]!="ACTIVE":
                raise DomainError("project_not_active","Renewed reviews cannot be completed after closure",409)
            state = db.execute("SELECT review_required FROM project_state WHERE project_id=?",(project_id,)).fetchone()
            if not state or not state["review_required"]:
                raise DomainError("rereview_not_required","There is no renewed review pending",409)
            db.execute("UPDATE project_state SET review_required=0,updated_by=?,updated_at=? WHERE project_id=?",
                       (principal.id,now,project_id))
            self._event(db,project_id,principal,"project.rereview_completed","Project",project_id,{"notes":notes.strip()},now)
        return {"project_id":project_id,"review_required":False,"reviewed_at":now}

    def history(self, principal: Principal, project_id: str) -> list[dict]:
        require_role(principal, "PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER")
        with self.database.read() as db:
            self._member(db, project_id, principal)
            rows = db.execute("SELECT * FROM project_audit_events WHERE project_id=? ORDER BY occurred_at,id", (project_id,)).fetchall()
            return [{**dict(r), "details": json.loads(r["details_json"])} for r in rows]

    def report(self, principal: Principal) -> dict:
        require_role(principal, "RESEARCH_OFFICE_COORDINATOR", "SENIOR_MANAGEMENT")
        with self.database.read() as db:
            proposals = [dict(r) for r in db.execute("SELECT status,COUNT(*) AS count FROM proposals GROUP BY status")]
            projects = [dict(r) for r in db.execute("SELECT status,COUNT(*) AS count FROM funded_projects GROUP BY status")]
            today = date.today().isoformat()
            overdue = db.execute("""SELECT
                (SELECT COUNT(*) FROM project_milestones WHERE due_date<? AND status NOT IN ('COMPLETED','CANCELLED')) +
                (SELECT COUNT(*) FROM project_important_dates WHERE due_date<? AND status='OPEN') +
                (SELECT COUNT(*) FROM project_deliverable_records WHERE due_date<? AND review_status!='ACCEPTED')""",
                (today,today,today)).fetchone()[0]
            result = {"proposal_status": proposals, "project_status": projects,
                      "overdue_action_count": overdue,
                      "active_projects": db.execute("SELECT COUNT(*) FROM funded_projects WHERE status='ACTIVE'").fetchone()[0]}
            if principal.role == "RESEARCH_OFFICE_COORDINATOR":
                result["overdue_actions"] = [d for d in self.list_dates(principal) if d["overdue"]]
            return result

    @classmethod
    def _closure_report(cls, db, project_id: str, status: str) -> dict:
        if status == "CLOSED":
            return {"ready": True, "already_closed": True, "blockers": []}
        blockers = []
        checks = [
            ("milestones", "SELECT COUNT(*) FROM project_milestones WHERE project_id=? AND required=1 AND status NOT IN ('COMPLETED','CANCELLED')"),
            ("deliverables", "SELECT COUNT(*) FROM project_deliverable_records WHERE project_id=? AND required=1 AND review_status!='ACCEPTED'"),
            ("important_dates", "SELECT COUNT(*) FROM project_important_dates WHERE project_id=? AND status='OPEN'"),
            ("changes", "SELECT COUNT(*) FROM project_changes WHERE project_id=? AND status='PENDING'"),
        ]
        counts = {}
        for kind, sql in checks:
            count = db.execute(sql, (project_id,)).fetchone()[0]
            counts[kind] = count
            if count:
                blockers.append({"kind": kind, "count": count})
        review_required = db.execute("SELECT review_required FROM project_state WHERE project_id=?",(project_id,)).fetchone()[0]
        if review_required:
            blockers.append({"kind":"renewed_review","count":1})
        counts["renewed_review"] = int(bool(review_required))
        return {"ready": not blockers, "already_closed": False, "blockers": blockers, **counts}
