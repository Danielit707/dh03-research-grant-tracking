from contextlib import asynccontextmanager
from datetime import date
import os
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, Query, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .database import Database
from .document_store import LocalDocumentStore, MAX_DOCUMENT_BYTES
from .domain import DomainError
from .identity import Principal, authenticate
from .partner_identity import PartnerPrincipal, authenticate_partner
from .partner_sharing import PartnerSharingService
from .project_service import ProjectService
from .project_lifecycle import ProjectLifecycleService
from .service import ProposalService

DEMO_TOKEN_SUBJECTS = {
    "demo-pi-alice": "hu-demo-alice",
    "demo-pi-bob": "hu-demo-bob",
    "demo-coordinator": "hu-demo-coordinator",
    "demo-coordinator-mateo": "hu-demo-coordinator-2",
    "demo-finance-reviewer": "hu-demo-finance",
    "demo-academic-reviewer": "hu-demo-academic",
    "demo-ethics-reviewer": "hu-demo-ethics",
    "demo-senior-management": "hu-demo-senior",
    "demo-it-services": "hu-demo-it",
    "demo-project-stakeholder": "hu-demo-stakeholder",
}
DEMO_PARTNER_TOKEN_SUBJECTS = {
    "demo-partner-north": "hu-demo-partner-north",
}
bearer_scheme = HTTPBearer(auto_error=False)
MAX_UPLOAD_REQUEST_BYTES = MAX_DOCUMENT_BYTES + 256 * 1024

class _RequestBodyTooLarge(Exception):
    pass

class UploadSizeLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        request_path = scope.get("path", "")
        is_document_upload = (scope["type"] == "http" and scope.get("method") == "POST"
                              and ("/documents/" in request_path
                                   or request_path.endswith("/deliverable-files")
                                   or ("/project-deliverables/" in request_path and request_path.endswith("/versions"))))
        if not is_document_upload:
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        content_length = headers.get(b"content-length")
        if content_length is not None:
            try:
                declared_length = int(content_length)
            except ValueError:
                await self._reject(send, 400, "invalid_content_length")
                return
            if declared_length > MAX_UPLOAD_REQUEST_BYTES:
                await self._reject(send, 413, "upload_request_too_large")
                return
        received = 0
        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > MAX_UPLOAD_REQUEST_BYTES:
                    raise _RequestBodyTooLarge
            return message
        try:
            await self.app(scope, limited_receive, send)
        except _RequestBodyTooLarge:
            await self._reject(send, 413, "upload_request_too_large")

    @staticmethod
    async def _reject(send, status_code: int, code: str):
        body = (f'{{"error":{{"code":"{code}","message":"Upload request is too large"}}}}').encode()
        await send({"type": "http.response.start", "status": status_code,
                    "headers": [(b"content-type", b"application/json"),
                                (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})

class SecurityHeadersMiddleware:
    """Add baseline browser protections to every response in the local demo."""
    HEADERS = {
        b"x-content-type-options": b"nosniff",
        b"x-frame-options": b"DENY",
        b"referrer-policy": b"no-referrer",
        b"permissions-policy": b"camera=(), microphone=(), geolocation=()",
    }

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def add_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                headers.extend((name, value) for name, value in self.HEADERS.items() if name not in present)
                message["headers"] = headers
            await send(message)
        await self.app(scope, receive, add_headers)

class ProposalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    opportunity_id: str = Field(min_length=1)
    title: str | None = None
    abstract: str | None = None
    requested_amount: float | None = Field(default=None, ge=0, allow_inf_nan=False)

class OpportunityCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    sponsor: str = Field(min_length=1, max_length=200)
    deadline: date
    requires_academic_review: bool = False
    requires_ethics_review: bool = False

class OpportunityUpdateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    sponsor: str | None = Field(default=None, min_length=1, max_length=200)
    deadline: date | None = None
    status: str | None = None

class ProposalReviewDecisionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str
    notes: str = Field(default="", max_length=2000)

class SubmitProposalInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=0)

class ProposalUpdateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=0)
    title: str | None = None
    sponsor: str | None = None
    abstract: str | None = None
    requested_amount: float | None = Field(default=None, ge=0, allow_inf_nan=False)

class VerificationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str
    notes: str = Field(default="", max_length=2000)
    due_date: date | None = None

class ShareDocumentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    partner_institution_id: str = Field(min_length=1)

class ActivateProjectInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposal_id: str = Field(min_length=1)

class SponsorDecisionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposal_id: str = Field(min_length=1)
    proposal_version_id: str = Field(min_length=1)
    outcome: str
    notes: str = Field(default="", max_length=2000)

class SponsorSubmissionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposal_id: str = Field(min_length=1)
    proposal_version_id: str = Field(min_length=1)
    external_reference: str = Field(default="", max_length=200)
    notes: str = Field(default="", max_length=2000)

class InstitutionalAuthorizationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposal_id: str = Field(min_length=1)
    proposal_version_id: str = Field(min_length=1)
    notes: str = Field(default="", max_length=2000)

class SponsorClarificationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposal_version_id: str = Field(min_length=1)
    question: str = Field(min_length=1, max_length=4000)
    due_date: date | None = None

class SponsorClarificationResponseInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    response: str = Field(min_length=1, max_length=4000)

class ProjectDeliverableInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str = Field(min_length=1)
    title: str = Field(min_length=1, max_length=200)
    due_date: date | None = None

class MilestoneInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    due_date: date
    description: str = Field(default="", max_length=2000)
    required: bool = True

class MilestoneStatusInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str

class ImportantDateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    category: str = "OTHER"
    due_date: date

class ProjectChangeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    change_type: str
    value: str | float | list | dict
    requires_rereview: bool = False

class ProjectChangeReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str
    notes: str = Field(default="", max_length=2000)

class DeliverableReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str
    notes: str = Field(default="", max_length=2000)

class ProjectCloseInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    notes: str = Field(default="", max_length=4000)

class ProjectMemberInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str = Field(min_length=1)


def create_app(database_path: str | Path | None = None,
               token_subjects: dict[str, str] | None = None,
               partner_token_subjects: dict[str, str] | None = None) -> FastAPI:
    resolved_path = database_path or os.environ.get(
        "DH03_DB_PATH", str(Path(__file__).resolve().parents[1] / "data" / "dh03.sqlite3"))
    database = Database(resolved_path)
    upload_root = os.environ.get("DH03_UPLOAD_DIR", str(Path(resolved_path).resolve().parent / "private-documents"))
    document_store = LocalDocumentStore(upload_root)
    service = ProposalService(database, document_store)
    sharing_service = PartnerSharingService(database, document_store)
    project_service = ProjectService(database, document_store)
    lifecycle_service = ProjectLifecycleService(database)
    identity_tokens = token_subjects if token_subjects is not None else DEMO_TOKEN_SUBJECTS
    partner_identity_tokens = partner_token_subjects if partner_token_subjects is not None else DEMO_PARTNER_TOKEN_SUBJECTS

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        database.initialize()
        yield

    app = FastAPI(title="DH-03 Research Grant Tracking - Partner Sharing",
                  version="1.1.0", lifespan=lifespan)
    app.state.database = database
    app.add_middleware(UploadSizeLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)

    @app.get("/", include_in_schema=False)
    def home() -> FileResponse:
        return FileResponse(Path(__file__).with_name("static") / "index.html")

    @app.get("/workspace", include_in_schema=False)
    def project_workspace() -> FileResponse:
        return FileResponse(Path(__file__).with_name("static") / "workspace.html")

    @app.exception_handler(DomainError)
    async def domain_error_handler(_, error: DomainError) -> JSONResponse:
        return JSONResponse(status_code=error.status_code,
                            content={"error": {"code": error.code, "message": error.message}})

    @app.exception_handler(RequestValidationError)
    async def request_validation_error_handler(_, error: RequestValidationError) -> JSONResponse:
        # Do not echo rejected values: inputs may contain credentials, binary data,
        # or non-finite floats that make a JSON error response itself fail.
        details = [{
            "location": [part for part in item.get("loc", ()) if isinstance(part, (str, int))],
            "code": str(item.get("type", "validation_error")),
            "message": str(item.get("msg", "Invalid request data")),
        } for item in error.errors()]
        return JSONResponse(status_code=422, content={"error": {
            "code": "invalid_request", "message": "Request data is invalid", "details": details,
        }})

    def current_principal(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> Principal:
        token = credentials.credentials if credentials is not None else ""
        with database.read() as connection:
            return authenticate(connection, token, identity_tokens)

    def current_partner(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> PartnerPrincipal:
        token = credentials.credentials if credentials is not None else ""
        with database.read() as connection:
            return authenticate_partner(connection, token, partner_identity_tokens)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "submission_contract": "requested_amount_optional-v2"}

    @app.get("/opportunities")
    def list_opportunities(page: int = Query(default=1, ge=1), page_size: int = Query(default=6, ge=1, le=50)) -> dict:
        with database.read() as connection:
            total = connection.execute("SELECT COUNT(*) FROM opportunities WHERE status = 'OPEN' AND deadline >= ?", (date.today().isoformat(),)).fetchone()[0]
            rows = connection.execute("""SELECT id, title, description, sponsor, deadline, status FROM opportunities
                WHERE status = 'OPEN' AND deadline >= ? ORDER BY deadline, id LIMIT ? OFFSET ?""",
                (date.today().isoformat(), page_size, (page - 1) * page_size)).fetchall()
            results = []
            for row in rows:
                item = dict(row)
                requirements = connection.execute("""SELECT id, name, description, required, max_size_bytes
                    FROM opportunity_document_requirements WHERE opportunity_id = ? AND active = 1 AND required = 1 ORDER BY name""", (row["id"],)).fetchall()
                item["documents"] = [{**dict(r), "required": bool(r["required"])} for r in requirements]
                item["required_documents"] = [r["name"] for r in requirements if r["required"]]
                item["required_document_count"] = len(item["required_documents"])
                results.append(item)
            return {"items": results, "page": page, "page_size": page_size, "total": total,
                    "total_pages": (total + page_size - 1) // page_size}

    @app.post("/opportunities", status_code=201)
    def create_opportunity(request: OpportunityCreateInput, principal: Principal = Depends(current_principal)) -> dict:
        return service.create_opportunity(principal, request.title, request.description, request.sponsor, request.deadline,
            request.requires_academic_review, request.requires_ethics_review)

    @app.patch("/opportunities/{opportunity_id}")
    def update_opportunity(opportunity_id: str, request: OpportunityUpdateInput,
                           principal: Principal = Depends(current_principal)) -> dict:
        return service.update_opportunity(principal, opportunity_id, request.model_dump(exclude_unset=True))

    @app.get("/coordinator-assignments")
    def list_coordinator_assignments(principal: Principal = Depends(current_principal)) -> list[dict]:
        return service.list_unassigned_proposals(principal)

    @app.post("/proposals/{proposal_id}/coordinator-assignment", status_code=201)
    def assign_coordinator_to_self(proposal_id: str, principal: Principal = Depends(current_principal)) -> dict:
        return service.assign_proposal_to_self(principal, proposal_id)

    @app.get("/proposals")
    def list_proposals(q: str | None = Query(default=None, max_length=200),
                       status: str | None = Query(default=None), sponsor: str | None = Query(default=None, max_length=200),
                       principal: Principal = Depends(current_principal)) -> list[dict]:
        return service.list_proposals(principal, q, status, sponsor)

    @app.get("/notifications")
    def list_notifications(principal: Principal = Depends(current_principal)) -> list[dict]:
        notices = []
        if principal.role in {"PI", "RESEARCH_OFFICE_COORDINATOR"}:
            notices.extend(service.list_notifications(principal))
            notices.extend(service.list_workflow_notifications(principal))
            notices.extend(service.list_recent_proposal_activity(principal))
            if principal.role == "RESEARCH_OFFICE_COORDINATOR":
                notices.extend({"kind": "PROPOSAL_ACTION", "proposal_id": item["id"],
                                "title": item["title"] or "Proposal", "action_required": True,
                                "message": "Assign a coordinator and review the submitted proposal."}
                               for item in service.list_unassigned_proposals(principal))
        elif principal.role in {"FINANCE_REPRESENTATIVE", "DEPARTMENT_APPROVER", "COMPLIANCE_REPRESENTATIVE"}:
            notices.extend([{**item, "kind": "PENDING_REVIEW"} for item in service.list_my_reviews(principal)])
        if principal.role in {"PI", "RESEARCH_OFFICE_COORDINATOR", "PROJECT_STAKEHOLDER"}:
            for item in lifecycle_service.list_dates(principal):
                days = (date.fromisoformat(item["due_date"]) - date.today()).days
                if item["overdue"] or days <= 7:
                    notices.append({**item, "kind": "PROJECT_DEADLINE", "days_remaining": days,
                                    "message": "Project action overdue" if item["overdue"] else
                                               "Project action due today" if days == 0 else
                                               f"Project action due in {days} days"})
        def notice_order(item: dict) -> tuple:
            days = item.get("days_remaining", 9999)
            if item.get("overdue") or days < 0:
                priority = 0
            elif item.get("action_required"):
                priority = 1
            elif item.get("kind") == "PENDING_REVIEW":
                priority = 2
            elif item.get("due_date"):
                priority = 3
            elif item.get("kind") == "PROPOSAL_STATUS":
                priority = 4
            else:
                priority = 5
            return (priority, days, item.get("occurred_at", ""))
        return sorted(notices, key=notice_order)[:30]

    @app.get("/proposals/{proposal_id}/document-verification")
    def get_document_verification(proposal_id: str, principal: Principal = Depends(current_principal)) -> dict:
        return service.get_document_verification(principal, proposal_id)

    @app.get("/proposals/{proposal_id}/reviews")
    def get_proposal_reviews(proposal_id: str, principal: Principal = Depends(current_principal)) -> list[dict]:
        return service.get_proposal_reviews(principal, proposal_id)

    @app.get("/my-reviews")
    def list_my_reviews(principal: Principal = Depends(current_principal)) -> list[dict]:
        return service.list_my_reviews(principal)

    @app.get("/my-reviews/history")
    def list_my_review_history(principal: Principal = Depends(current_principal)) -> list[dict]:
        return service.list_my_review_history(principal)

    @app.post("/proposal-reviews/{review_id}/decision")
    def decide_proposal_review(review_id: str, request: ProposalReviewDecisionInput,
                               principal: Principal = Depends(current_principal)) -> dict:
        return service.decide_review(principal, review_id, request.decision, request.notes)

    @app.get("/proposal-reviews/{review_id}/document")
    def download_review_document(review_id: str, principal: Principal = Depends(current_principal)) -> FileResponse:
        path, filename = service.get_review_document_download(principal, review_id)
        return FileResponse(path, media_type="application/octet-stream", filename=filename,
                            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})

    @app.put("/proposals/{proposal_id}/document-verification")
    def update_document_verification(proposal_id: str, request: VerificationInput,
                                     principal: Principal = Depends(current_principal)) -> dict:
        return service.update_document_verification(principal, proposal_id, request.status, request.notes, request.due_date)

    @app.get("/proposals/{proposal_id}/documents")
    def list_proposal_documents(proposal_id: str, principal: Principal = Depends(current_principal)) -> list[dict]:
        return service.list_proposal_documents(principal, proposal_id)

    @app.get("/proposals/{proposal_id}/document-versions")
    def list_proposal_document_versions(proposal_id: str, requirement_id: str | None = None,
            principal: Principal = Depends(current_principal)) -> list[dict]:
        return service.list_document_versions(principal, proposal_id, requirement_id)

    @app.post("/proposals/{proposal_id}/documents/{requirement_id}", status_code=201)
    def upload_proposal_document(proposal_id: str, requirement_id: str, file: UploadFile = File(...),
                                 principal: Principal = Depends(current_principal)) -> dict:
        return service.upload_proposal_document(principal, proposal_id, requirement_id, file.file, file.filename)

    @app.get("/proposals/{proposal_id}/documents/{document_id}/download")
    def download_proposal_document(proposal_id: str, document_id: str,
                                   principal: Principal = Depends(current_principal)) -> FileResponse:
        path, filename = service.get_document_download(principal, proposal_id, document_id)
        return FileResponse(path, media_type="application/octet-stream", filename=filename,
                            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})

    # CR-03: only an authenticated institutional PI/coordinator can grant/revoke access.
    @app.post("/documents/{document_id}/shares", status_code=201)
    def share_document(document_id: str, request: ShareDocumentInput,
                       principal: Principal = Depends(current_principal)) -> dict:
        return sharing_service.share_document(principal, document_id, request.partner_institution_id)

    @app.delete("/shares/{grant_id}")
    def revoke_document_share(grant_id: str, principal: Principal = Depends(current_principal)) -> dict:
        return sharing_service.revoke_share(principal, grant_id)

    @app.post("/projects/activate", status_code=201)
    def activate_project(request: ActivateProjectInput, principal: Principal = Depends(current_principal)) -> dict:
        return project_service.activate(principal, request.proposal_id)

    @app.post("/proposals/sponsor-decision", status_code=201)
    def record_sponsor_decision(request: SponsorDecisionInput,
                                principal: Principal = Depends(current_principal)) -> dict:
        return project_service.record_sponsor_decision(principal, request.proposal_id,
            request.proposal_version_id, request.outcome, request.notes)

    @app.post("/proposals/institutional-authorization", status_code=201)
    def authorize_institutional_submission(request: InstitutionalAuthorizationInput,
                                           principal: Principal = Depends(current_principal)) -> dict:
        return project_service.authorize_institutional_submission(principal, request.proposal_id,
            request.proposal_version_id, request.notes)

    @app.get("/proposals/{proposal_id}/institutional-authorization")
    def get_institutional_authorization(proposal_id: str,
                                        principal: Principal = Depends(current_principal)) -> dict | None:
        return project_service.get_institutional_authorization(principal, proposal_id)

    @app.post("/proposals/sponsor-submission", status_code=201)
    def record_sponsor_submission(request: SponsorSubmissionInput,
                                  principal: Principal = Depends(current_principal)) -> dict:
        return project_service.record_sponsor_submission(principal, request.proposal_id,
            request.proposal_version_id, request.external_reference, request.notes)

    @app.get("/proposals/{proposal_id}/sponsor-events")
    def get_sponsor_events(proposal_id: str, principal: Principal = Depends(current_principal)) -> list[dict]:
        return project_service.list_sponsor_events(principal, proposal_id)

    @app.get("/proposals/{proposal_id}/sponsor-decisions")
    def get_sponsor_decisions(proposal_id: str, principal: Principal = Depends(current_principal)) -> list[dict]:
        return project_service.list_sponsor_decisions(principal, proposal_id)

    @app.post("/proposals/{proposal_id}/clarifications", status_code=201)
    def record_sponsor_clarification(proposal_id: str, request: SponsorClarificationInput,
                                     principal: Principal = Depends(current_principal)) -> dict:
        return project_service.record_clarification(principal, proposal_id, request.proposal_version_id,
            request.question, request.due_date)

    @app.get("/proposals/{proposal_id}/clarifications")
    def get_sponsor_clarifications(proposal_id: str, principal: Principal = Depends(current_principal)) -> list[dict]:
        return project_service.list_clarifications(principal, proposal_id)

    @app.post("/sponsor-clarifications/{clarification_id}/response")
    def respond_to_sponsor_clarification(clarification_id: str, request: SponsorClarificationResponseInput,
                                         principal: Principal = Depends(current_principal)) -> dict:
        return project_service.respond_to_clarification(principal, clarification_id, request.response)

    @app.get("/projects")
    def list_projects(q: str | None = Query(default=None, max_length=200), status: str | None = Query(default=None),
                      principal: Principal = Depends(current_principal)) -> list[dict]:
        return project_service.list_projects(principal, q, status)

    @app.get("/projects/report")
    def project_portfolio_report(principal: Principal = Depends(current_principal)) -> dict:
        return lifecycle_service.report(principal)

    @app.get("/projects/{project_id}/dashboard")
    def project_dashboard(project_id: str, principal: Principal = Depends(current_principal)) -> dict:
        return lifecycle_service.dashboard(principal, project_id)

    @app.get("/project-stakeholders/available")
    def list_available_project_stakeholders(principal: Principal = Depends(current_principal)) -> list[dict]:
        return lifecycle_service.assignable_stakeholders(principal)

    @app.get("/projects/{project_id}/members")
    def list_project_members(project_id: str, principal: Principal = Depends(current_principal)) -> list[dict]:
        return lifecycle_service.list_members(principal, project_id)

    @app.post("/projects/{project_id}/members", status_code=201)
    def assign_project_member(project_id: str, request: ProjectMemberInput,
                              principal: Principal = Depends(current_principal)) -> dict:
        return lifecycle_service.assign_stakeholder(principal, project_id, request.user_id)

    @app.delete("/projects/{project_id}/members/{user_id}")
    def remove_project_member(project_id: str, user_id: str,
                              principal: Principal = Depends(current_principal)) -> dict:
        return lifecycle_service.remove_stakeholder(principal, project_id, user_id)

    @app.post("/projects/{project_id}/milestones", status_code=201)
    def create_project_milestone(project_id: str, request: MilestoneInput,
                                 principal: Principal = Depends(current_principal)) -> dict:
        return lifecycle_service.create_milestone(principal, project_id, request.title, request.due_date,
                                                   request.description, request.required)

    @app.get("/projects/{project_id}/milestones")
    def list_project_milestones(project_id: str, principal: Principal = Depends(current_principal)) -> list[dict]:
        return lifecycle_service.list_milestones(principal, project_id)

    @app.patch("/project-milestones/{milestone_id}")
    def update_project_milestone(milestone_id: str, request: MilestoneStatusInput,
                                 principal: Principal = Depends(current_principal)) -> dict:
        return lifecycle_service.set_milestone_status(principal, milestone_id, request.status)

    @app.post("/projects/{project_id}/important-dates", status_code=201)
    def create_project_date(project_id: str, request: ImportantDateInput,
                            principal: Principal = Depends(current_principal)) -> dict:
        return lifecycle_service.create_date(principal, project_id, request.title, request.category, request.due_date)

    @app.get("/project-dates")
    def list_project_dates(project_id: str | None = None, include_completed: bool = False,
                          principal: Principal = Depends(current_principal)) -> list[dict]:
        return lifecycle_service.list_dates(principal, project_id, include_completed)

    @app.post("/project-dates/{date_id}/complete")
    def complete_project_date(date_id: str, principal: Principal = Depends(current_principal)) -> dict:
        return lifecycle_service.complete_date(principal, date_id)

    @app.post("/projects/{project_id}/changes", status_code=201)
    def propose_project_change(project_id: str, request: ProjectChangeInput,
                               principal: Principal = Depends(current_principal)) -> dict:
        return lifecycle_service.propose_change(principal, project_id, request.change_type, request.value,
                                                request.requires_rereview)

    @app.get("/projects/{project_id}/changes")
    def list_project_changes(project_id: str, principal: Principal = Depends(current_principal)) -> list[dict]:
        return lifecycle_service.list_changes(principal, project_id)

    @app.post("/project-changes/{change_id}/review")
    def review_project_change(change_id: str, request: ProjectChangeReviewInput,
                              principal: Principal = Depends(current_principal)) -> dict:
        return lifecycle_service.review_change(principal, change_id, request.decision, request.notes)

    @app.post("/project-deliverables/{deliverable_id}/review")
    def review_project_deliverable(deliverable_id: str, request: DeliverableReviewInput,
                                   principal: Principal = Depends(current_principal)) -> dict:
        return lifecycle_service.review_deliverable(principal, deliverable_id, request.decision, request.notes)

    @app.get("/projects/{project_id}/closure-readiness")
    def project_closure_readiness(project_id: str, principal: Principal = Depends(current_principal)) -> dict:
        return lifecycle_service.closure_readiness(principal, project_id)

    @app.post("/projects/{project_id}/close")
    def close_project(project_id: str, request: ProjectCloseInput,
                      principal: Principal = Depends(current_principal)) -> dict:
        return lifecycle_service.close_project(principal, project_id, request.notes)

    @app.post("/projects/{project_id}/rereview")
    def complete_project_rereview(project_id: str, request: ProjectCloseInput,
                                  principal: Principal = Depends(current_principal)) -> dict:
        return lifecycle_service.complete_rereview(principal, project_id, request.notes)

    @app.get("/projects/{project_id}/history")
    def project_history(project_id: str, principal: Principal = Depends(current_principal)) -> list[dict]:
        return lifecycle_service.history(principal, project_id)

    @app.post("/projects/{project_id}/deliverables", status_code=201)
    def add_project_deliverable(project_id: str, request: ProjectDeliverableInput,
                                principal: Principal = Depends(current_principal)) -> dict:
        return project_service.add_deliverable(principal, project_id, request.document_id,
                                               request.title, request.due_date)

    @app.get("/projects/{project_id}/deliverables")
    def list_project_deliverables(project_id: str, principal: Principal = Depends(current_principal)) -> list[dict]:
        return project_service.list_deliverables(principal, project_id)

    @app.post("/projects/{project_id}/deliverable-files", status_code=201)
    def create_project_deliverable_file(project_id: str, title: str = Form(..., min_length=1, max_length=200),
            due_date: date | None = Form(default=None), file: UploadFile = File(...),
            category: str = Form(default="TECHNICAL"), required: bool = Form(default=True),
            principal: Principal = Depends(current_principal)) -> dict:
        return project_service.create_deliverable_file(principal, project_id, title, due_date,
                                                       file.file, file.filename, category, required)

    @app.post("/project-deliverables/{deliverable_id}/versions", status_code=201)
    def upload_project_deliverable_version(deliverable_id: str, file: UploadFile = File(...),
            principal: Principal = Depends(current_principal)) -> dict:
        return project_service.upload_deliverable_version(principal, deliverable_id, file.file, file.filename)

    @app.get("/project-deliverable-versions/{version_id}/download")
    def download_project_deliverable_for_member(version_id: str,
            principal: Principal = Depends(current_principal)) -> FileResponse:
        path, filename = project_service.get_deliverable_download(principal, version_id)
        return FileResponse(path, media_type="application/octet-stream", filename=filename,
                            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})

    @app.post("/project-deliverable-versions/{version_id}/shares", status_code=201)
    def share_project_deliverable(version_id: str, request: ShareDocumentInput,
            principal: Principal = Depends(current_principal)) -> dict:
        return sharing_service.share_project_deliverable(principal, version_id,
                                                         request.partner_institution_id)

    @app.delete("/project-deliverable-shares/{grant_id}")
    def revoke_project_deliverable_share(grant_id: str,
            principal: Principal = Depends(current_principal)) -> dict:
        return sharing_service.revoke_project_deliverable_share(principal, grant_id)

    # External partner routes use a separate token map and never accept proposal IDs or internal notes.
    @app.get("/partner/documents")
    def list_partner_documents(partner: PartnerPrincipal = Depends(current_partner)) -> list[dict]:
        return sharing_service.list_partner_documents(partner)

    @app.get("/partner/deliverables")
    def list_partner_project_deliverables(partner: PartnerPrincipal = Depends(current_partner)) -> list[dict]:
        return sharing_service.list_partner_project_deliverables(partner)

    @app.get("/partner/deliverables/{version_id}/download")
    def download_shared_project_deliverable(version_id: str,
            partner: PartnerPrincipal = Depends(current_partner)) -> FileResponse:
        path, filename = sharing_service.get_partner_project_deliverable_download(partner, version_id)
        return FileResponse(path, media_type="application/octet-stream", filename=filename,
                            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})

    @app.get("/partner/documents/{document_id}/download")
    def download_shared_document(document_id: str, partner: PartnerPrincipal = Depends(current_partner)) -> FileResponse:
        path, filename = sharing_service.get_partner_download(partner, document_id)
        return FileResponse(path, media_type="application/octet-stream", filename=filename,
                            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})

    @app.post("/proposals", status_code=201)
    def create_proposal(request: ProposalInput, principal: Principal = Depends(current_principal)) -> dict:
        return service.create_proposal(principal, request.model_dump())

    @app.get("/proposals/{proposal_id}")
    def get_proposal(proposal_id: str, principal: Principal = Depends(current_principal)) -> dict:
        return service.get_proposal(principal, proposal_id)

    @app.delete("/proposals/{proposal_id}")
    def delete_proposal(proposal_id: str, principal: Principal = Depends(current_principal)) -> dict:
        return service.delete_proposal(principal, proposal_id)

    @app.patch("/proposals/{proposal_id}")
    def update_proposal(proposal_id: str, request: ProposalUpdateInput,
                        principal: Principal = Depends(current_principal)) -> dict:
        updates = request.model_dump(exclude_unset=True)
        expected_version = updates.pop("expected_version")
        return service.update_draft(principal, proposal_id, updates, expected_version)

    @app.post("/proposals/{proposal_id}/submit")
    def submit_proposal(proposal_id: str, request: SubmitProposalInput,
                        principal: Principal = Depends(current_principal)) -> dict:
        return service.submit_proposal(principal, proposal_id, request.expected_version)

    @app.get("/proposals/{proposal_id}/versions/{version_id}")
    def get_version(proposal_id: str, version_id: str, principal: Principal = Depends(current_principal)) -> dict:
        return service.get_submitted_version(principal, proposal_id, version_id)

    @app.get("/proposals/{proposal_id}/audit")
    def get_audit(proposal_id: str, principal: Principal = Depends(current_principal)) -> list[dict]:
        return service.get_audit_events(principal, proposal_id)

    return app

app = create_app()



