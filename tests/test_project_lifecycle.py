from datetime import date, timedelta
from fastapi.testclient import TestClient

from src.main import DEMO_TOKEN_SUBJECTS, create_app


PDF = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF"


def test_both_browser_workspaces_serve_without_missing_static_assets(client):
    home = client.get("/")
    workspace = client.get("/workspace")
    assert home.status_code == 200 and "Research Project and Grant Tracking System" in home.text
    assert workspace.status_code == 200 and "Project Tracking" in workspace.text
    assert "/assets/fonts/" not in home.text and "/assets/fonts/" not in workspace.text


def _active_project(client, auth):
    proposal = client.post("/proposals", headers=auth(), json={
        "opportunity_id": "opp-horizon-2027", "title": "Lifecycle demo", "abstract": "Synthetic lifecycle test"
    }).json()
    documents = client.get(f"/proposals/{proposal['id']}/documents", headers=auth()).json()
    for doc in documents:
        uploaded = client.post(f"/proposals/{proposal['id']}/documents/{doc['requirement_id']}",
                               headers=auth(), files={"file": ("evidence.pdf", PDF, "application/pdf")})
        assert uploaded.status_code == 201
    submitted = client.post(f"/proposals/{proposal['id']}/submit", headers=auth(), json={"expected_version": 0})
    assert submitted.status_code == 200
    assert client.post(f"/proposals/{proposal['id']}/coordinator-assignment",
                       headers=auth("demo-coordinator")).status_code == 201
    assert client.put(f"/proposals/{proposal['id']}/document-verification", headers=auth("demo-coordinator"),
                      json={"status": "COMPLETE", "notes": "verified"}).status_code == 200
    version = client.get(f"/proposals/{proposal['id']}", headers=auth("demo-coordinator")).json()["submitted_version_id"]
    for token in ("demo-finance-reviewer", "demo-academic-reviewer", "demo-ethics-reviewer"):
        for review in client.get("/my-reviews", headers=auth(token)).json():
            client.post(f"/proposal-reviews/{review['review_id']}/decision", headers=auth(token),
                        json={"decision": "APPROVED", "notes": "synthetic review"})
    assert client.post("/proposals/institutional-authorization", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": version
    }).status_code == 201
    assert client.post("/proposals/sponsor-submission", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": version,
        "external_reference": "SYN-LIFECYCLE-001", "notes": "Synthetic sponsor submission"
    }).status_code == 201
    assert client.post("/proposals/sponsor-decision", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": version, "outcome": "AWARDED", "notes": "synthetic"
    }).status_code == 201
    activated = client.post("/projects/activate", headers=auth("demo-coordinator"), json={"proposal_id": proposal["id"]})
    assert activated.status_code == 201, activated.text
    return activated.json()["project_id"]


def test_project_monitoring_change_control_and_closure(client, auth):
    project_id = _active_project(client, auth)
    future = (date.today() + timedelta(days=5)).isoformat()

    malformed_budget = client.post(f"/projects/{project_id}/changes", headers=auth(), json={
        "change_type": "BUDGET", "value": "Infinity"
    })
    assert malformed_budget.status_code == 422

    milestone = client.post(f"/projects/{project_id}/milestones", headers=auth(), json={
        "title": "Interim report", "description": "Submit the first report", "due_date": future, "required": True
    })
    assert milestone.status_code == 201, milestone.text
    date_record = client.post(f"/projects/{project_id}/important-dates", headers=auth(), json={
        "title": "Sponsor report deadline", "category": "REPORTING", "due_date": future
    })
    assert date_record.status_code == 201, date_record.text
    past = (date.today() - timedelta(days=1)).isoformat()
    overdue = client.post(f"/projects/{project_id}/important-dates", headers=auth(), json={
        "title": "Past reporting deadline", "category": "REPORTING", "due_date": past
    })
    assert overdue.status_code == 201, overdue.text
    overdue_dates = client.get(f"/project-dates?project_id={project_id}", headers=auth()).json()
    assert any(item["item_id"] == overdue.json()["id"] and item["overdue"] for item in overdue_dates)
    assert client.get("/projects/report", headers=auth("demo-coordinator")).json()["overdue_action_count"] >= 1
    assert any("overdue" in item["message"] for item in client.get("/notifications", headers=auth()).json())

    change = client.post(f"/projects/{project_id}/changes", headers=auth(), json={
        "change_type": "BUDGET", "value": 65000, "requires_rereview": True
    })
    assert change.status_code == 201, change.text
    row = change.json()
    assert row["original"] is None and row["proposed"] == 65000
    decision = client.post(f"/project-changes/{row['change_id']}/review", headers=auth("demo-coordinator"),
                           json={"decision": "APPROVED", "notes": "Approved in test"})
    assert decision.status_code == 200, decision.text
    state = client.get(f"/projects/{project_id}/changes", headers=auth()).json()[0]
    assert state["original"] is None and state["proposed"] == 65000 and state["status"] == "APPROVED"
    assert client.get(f"/projects/{project_id}/dashboard", headers=auth()).json()["review_required"] is True

    upload = client.post(f"/projects/{project_id}/deliverable-files", headers=auth(), data={"title": "Final report", "due_date": future},
                         files={"file": ("final.pdf", PDF, "application/pdf")})
    assert upload.status_code == 201, upload.text
    deliverable_id = upload.json()["deliverable_id"]
    blocked = client.get(f"/projects/{project_id}/closure-readiness", headers=auth())
    assert blocked.status_code == 200 and blocked.json()["ready"] is False
    accepted = client.post(f"/project-deliverables/{deliverable_id}/review", headers=auth("demo-coordinator"),
                           json={"decision": "ACCEPTED", "notes": "Complete"})
    assert accepted.status_code == 200, accepted.text
    completed_milestone = client.patch(f"/project-milestones/{milestone.json()['id']}", headers=auth(),
                                       json={"status": "COMPLETED"})
    assert completed_milestone.status_code == 200
    completed_date = client.post(f"/project-dates/{date_record.json()['id']}/complete", headers=auth())
    assert completed_date.status_code == 200
    assert client.post(f"/project-dates/{overdue.json()['id']}/complete", headers=auth()).status_code == 200
    rereview = client.post(f"/projects/{project_id}/rereview", headers=auth("demo-coordinator"), json={"notes": "Renewed review complete"})
    assert rereview.status_code == 200
    ready = client.get(f"/projects/{project_id}/closure-readiness", headers=auth()).json()
    assert ready["ready"] is True
    assigned_stakeholder = client.post(f"/projects/{project_id}/members", headers=auth("demo-coordinator"),
                                       json={"user_id": "user-project-stakeholder"})
    assert assigned_stakeholder.status_code == 201
    closed = client.post(f"/projects/{project_id}/close", headers=auth("demo-coordinator"), json={"notes": "All outputs accepted"})
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "CLOSED"
    assert client.patch(f"/project-milestones/{milestone.json()['id']}", headers=auth(),
                        json={"status": "PLANNED"}).status_code == 409
    assert client.delete(f"/projects/{project_id}/members/user-project-stakeholder",
                         headers=auth("demo-coordinator")).status_code == 409
    history = client.get(f"/projects/{project_id}/history", headers=auth()).json()
    assert any(item["event_type"] == "project.closed" for item in history)
    report = client.get("/projects/report", headers=auth("demo-coordinator"))
    assert report.status_code == 200 and any(item["status"] == "CLOSED" for item in report.json()["project_status"])


def test_project_collaborator_sees_status_next_deadline_and_in_app_notice(client, auth):
    project_id = _active_project(client, auth)
    future = (date.today() + timedelta(days=4)).isoformat()
    assigned = client.post(f"/projects/{project_id}/members", headers=auth("demo-coordinator"),
                           json={"user_id": "user-project-stakeholder"})
    assert assigned.status_code == 201, assigned.text
    milestone = client.post(f"/projects/{project_id}/milestones", headers=auth(), json={
        "title": "Informe de avance para el equipo", "due_date": future, "required": True
    })
    assert milestone.status_code == 201, milestone.text

    collaborator = auth("demo-project-stakeholder")
    projects = client.get("/projects", headers=collaborator)
    assert projects.status_code == 200
    assert any(project["project_id"] == project_id for project in projects.json())
    dashboard = client.get(f"/projects/{project_id}/dashboard", headers=collaborator)
    assert dashboard.status_code == 200 and dashboard.json()["status"] == "ACTIVE"
    dates = client.get(f"/project-dates?project_id={project_id}", headers=collaborator)
    assert dates.status_code == 200 and any(item["title"] == "Informe de avance para el equipo" for item in dates.json())
    notifications = client.get("/notifications", headers=collaborator)
    assert notifications.status_code == 200
    assert any(item["kind"] == "PROJECT_DEADLINE" and item["title"] == "Informe de avance para el equipo"
               for item in notifications.json())

    other_pi = client.get(f"/projects/{project_id}/dashboard", headers=auth("demo-pi-bob"))
    assert other_pi.status_code == 403


def test_project_workspace_denies_unrelated_pi_and_persists_existing_state(client, auth):
    project_id = _active_project(client, auth)
    denied = client.post(f"/projects/{project_id}/milestones", headers=auth("demo-pi-bob"), json={
        "title": "Unauthorized milestone", "due_date": (date.today() + timedelta(days=3)).isoformat()
    })
    assert denied.status_code == 403
    dashboard = client.get(f"/projects/{project_id}/dashboard", headers=auth())
    assert dashboard.status_code == 200, dashboard.text
    assert dashboard.json()["milestones_total"] == 0


def test_finance_review_is_version_scoped_and_gates_sponsor_decision(client, auth):
    proposal = client.post("/proposals", headers=auth(), json={
        "opportunity_id": "opp-horizon-2027", "title": "Finance review", "abstract": "Budget review",
        "requested_amount": 12000,
    }).json()
    for doc in client.get(f"/proposals/{proposal['id']}/documents", headers=auth()).json():
        response = client.post(f"/proposals/{proposal['id']}/documents/{doc['requirement_id']}", headers=auth(),
                               files={"file": ("budget.pdf", PDF, "application/pdf")})
        assert response.status_code == 201
    submitted = client.post(f"/proposals/{proposal['id']}/submit", headers=auth(), json={"expected_version": 0})
    assert submitted.status_code == 200
    assigned = client.post(f"/proposals/{proposal['id']}/coordinator-assignment", headers=auth("demo-coordinator"))
    assert assigned.status_code == 201
    verified = client.put(f"/proposals/{proposal['id']}/document-verification", headers=auth("demo-coordinator"),
                          json={"status": "COMPLETE", "notes": "Documents checked"})
    assert verified.status_code == 200
    version_id = client.get(f"/proposals/{proposal['id']}", headers=auth("demo-coordinator")).json()["submitted_version_id"]
    before = client.post("/proposals/sponsor-submission", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": version_id
    })
    assert before.status_code == 409 and before.json()["error"]["code"] == "proposal_reviews_pending"
    finance_queue = client.get("/my-reviews", headers=auth("demo-finance-reviewer"))
    assert finance_queue.status_code == 200 and len(finance_queue.json()) == 1
    finance_notices = client.get("/notifications", headers=auth("demo-finance-reviewer"))
    assert finance_notices.status_code == 200
    assert any(item["kind"] == "PENDING_REVIEW" and item["proposal_id"] == proposal["id"]
               for item in finance_notices.json())
    review_id = finance_queue.json()[0]["review_id"]
    assert finance_queue.json()[0]["document"]["requirement_name"] == "Budget"
    review_document = client.get(f"/proposal-reviews/{review_id}/document", headers=auth("demo-finance-reviewer"))
    assert review_document.status_code == 200
    wrong_role_document = client.get(f"/proposal-reviews/{review_id}/document", headers=auth("demo-academic-reviewer"))
    assert wrong_role_document.status_code == 404
    forbidden = client.post(f"/proposal-reviews/{review_id}/decision", headers=auth("demo-academic-reviewer"),
                            json={"decision": "APPROVED"})
    assert forbidden.status_code == 403
    approved = client.post(f"/proposal-reviews/{review_id}/decision", headers=auth("demo-finance-reviewer"),
                           json={"decision": "APPROVED", "notes": "Budget totals verified"})
    assert approved.status_code == 200
    reviewer_history = client.get("/my-reviews/history", headers=auth("demo-finance-reviewer"))
    assert reviewer_history.status_code == 200
    assert any(item["proposal_id"] == proposal["id"] and item["review_type"] == "FINANCE"
               and item["status"] == "APPROVED" and item["reviewed_by"] == "user-finance-reviewer"
               and item["notes"] == "Budget totals verified" for item in reviewer_history.json())
    other_history = client.get("/my-reviews/history", headers=auth("demo-academic-reviewer"))
    assert other_history.status_code == 200
    assert all(item["proposal_id"] != proposal["id"] for item in other_history.json())
    missing_authorization = client.post("/proposals/sponsor-submission", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": version_id
    })
    assert missing_authorization.status_code == 409
    assert missing_authorization.json()["error"]["code"] == "institutional_authorization_required"
    authorization_methods = client.get("/openapi.json").json()["paths"]["/proposals/institutional-authorization"]
    assert "post" in authorization_methods
    forbidden_authorization = client.post("/proposals/institutional-authorization", headers=auth(), json={
        "proposal_id": proposal["id"], "proposal_version_id": version_id
    })
    assert forbidden_authorization.status_code == 403
    authz = client.post("/proposals/institutional-authorization", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": version_id
    })
    assert authz.status_code == 201
    sponsor_submission = client.post("/proposals/sponsor-submission", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": version_id
    })
    assert sponsor_submission.status_code == 201
    duplicate_submission = client.post("/proposals/sponsor-submission", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": version_id
    })
    assert duplicate_submission.status_code == 409
    assert duplicate_submission.json()["error"]["code"] == "sponsor_submission_already_recorded"
    sponsor_decision = client.post("/proposals/sponsor-decision", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": version_id, "outcome": "AWARDED", "notes": "Approved"
    })
    assert sponsor_decision.status_code == 201
    duplicate_decision = client.post("/proposals/sponsor-decision", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": version_id, "outcome": "AWARDED", "notes": "Approved"
    })
    assert duplicate_decision.status_code == 409
    assert duplicate_decision.json()["error"]["code"] == "sponsor_decision_already_recorded"


def test_departmental_reviews_are_not_available_until_office_verifies_documents(client, auth):
    proposal = client.post("/proposals", headers=auth(), json={
        "opportunity_id": "opp-water-resilience", "title": "Review sequence", "abstract": "Sequence check",
        "requested_amount": 9000,
    }).json()
    for doc in client.get(f"/proposals/{proposal['id']}/documents", headers=auth()).json():
        uploaded = client.post(f"/proposals/{proposal['id']}/documents/{doc['requirement_id']}",
            headers=auth(), files={"file": ("support.pdf", PDF, "application/pdf")})
        assert uploaded.status_code == 201
    assert client.post(f"/proposals/{proposal['id']}/submit", headers=auth(),
        json={"expected_version": 0}).status_code == 200
    assert client.post(f"/proposals/{proposal['id']}/coordinator-assignment",
        headers=auth("demo-coordinator")).status_code == 201

    for reviewer in ("demo-finance-reviewer", "demo-academic-reviewer", "demo-ethics-reviewer"):
        queue = client.get("/my-reviews", headers=auth(reviewer))
        assert queue.status_code == 200
        assert all(item["proposal_id"] != proposal["id"] for item in queue.json())
    assert client.put(f"/proposals/{proposal['id']}/document-verification", headers=auth("demo-coordinator"),
        json={"status": "COMPLETE", "notes": "Completeness checked"}).status_code == 200

    applicable = {"demo-finance-reviewer": "FINANCE", "demo-academic-reviewer": "ACADEMIC"}
    for reviewer, review_type in applicable.items():
        queue = client.get("/my-reviews", headers=auth(reviewer))
        assigned = [item for item in queue.json() if item["proposal_id"] == proposal["id"]]
        assert len(assigned) == 1 and assigned[0]["review_type"] == review_type


def test_review_is_assigned_to_one_user_not_everyone_with_the_role(database):
    with database.transaction() as connection:
        connection.execute("""INSERT INTO users (id,identity_subject,display_name,role)
            VALUES ('user-finance-reviewer-2','hu-demo-finance-2','Second finance reviewer','RESEARCH_OFFICE_COORDINATOR')""")
        connection.execute("""INSERT INTO institutional_role_assignments
            (user_id,role,is_primary,assigned_at)
            VALUES ('user-finance-reviewer-2','FINANCE_REPRESENTATIVE',0,'2026-01-01T00:00:00+00:00')""")

    subjects = {**DEMO_TOKEN_SUBJECTS, "demo-finance-reviewer-2": "hu-demo-finance-2"}
    with TestClient(create_app(database.path, token_subjects=subjects)) as client:
        pi_auth = {"Authorization": "Bearer demo-pi-alice"}
        reviewer_auth = {"Authorization": "Bearer demo-finance-reviewer"}
        other_auth = {"Authorization": "Bearer demo-finance-reviewer-2"}
        proposal = client.post("/proposals", headers=pi_auth, json={
            "opportunity_id": "opp-horizon-2027", "title": "Private budget", "abstract": "Budget review",
            "requested_amount": 12000,
        }).json()
        for doc in client.get(f"/proposals/{proposal['id']}/documents", headers=pi_auth).json():
            uploaded = client.post(f"/proposals/{proposal['id']}/documents/{doc['requirement_id']}",
                                   headers=pi_auth, files={"file": ("budget.pdf", PDF, "application/pdf")})
            assert uploaded.status_code == 201
        submitted = client.post(f"/proposals/{proposal['id']}/submit", headers=pi_auth, json={"expected_version": 0})
        assert submitted.status_code == 200
        assert client.post(f"/proposals/{proposal['id']}/coordinator-assignment",
                           headers={"Authorization": "Bearer demo-coordinator"}).status_code == 201
        verified = client.put(f"/proposals/{proposal['id']}/document-verification",
            headers={"Authorization": "Bearer demo-coordinator"},
            json={"status": "COMPLETE", "notes": "Completeness checked"})
        assert verified.status_code == 200

        assigned_queue = client.get("/my-reviews", headers=reviewer_auth)
        assert assigned_queue.status_code == 200 and len(assigned_queue.json()) == 1
        review_id = assigned_queue.json()[0]["review_id"]
        other_queue = client.get("/my-reviews", headers=other_auth)
        assert other_queue.status_code == 200 and other_queue.json() == []
        stolen_decision = client.post(f"/proposal-reviews/{review_id}/decision", headers=other_auth,
                                      json={"decision": "APPROVED", "notes": "attempted cross-account review"})
        assert stolen_decision.status_code == 403
        allowed_decision = client.post(f"/proposal-reviews/{review_id}/decision", headers=reviewer_auth,
                                       json={"decision": "APPROVED", "notes": "assigned reviewer"})
        assert allowed_decision.status_code == 200


def test_existing_database_migrates_role_only_reviews_to_individual_assignees(database):
    with database.connect() as connection:
        connection.execute("DROP INDEX IF EXISTS idx_review_assignee_queue")
        connection.execute("ALTER TABLE proposal_review_steps DROP COLUMN assigned_to")

    database.initialize()
    with database.read() as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(proposal_review_steps)")}
        assert "assigned_to" in columns


def test_review_submission_fails_closed_without_effective_reviewer(database):
    with database.transaction() as connection:
        connection.execute("UPDATE users SET active=0 WHERE id='user-finance-reviewer'")
        connection.execute("""INSERT INTO users (id,identity_subject,display_name,role)
            VALUES ('user-multi-role','hu-demo-multi-role','Multi-role reviewer','RESEARCH_OFFICE_COORDINATOR')""")
        connection.executemany("""INSERT INTO institutional_role_assignments
            (user_id,role,is_primary,assigned_at) VALUES (?,?,?,?)""", [
            ('user-multi-role','SENIOR_MANAGEMENT',1,'2026-01-01T00:00:00+00:00'),
            ('user-multi-role','FINANCE_REPRESENTATIVE',0,'2026-01-01T00:00:00+00:00'),
        ])

    with TestClient(create_app(database.path)) as client:
        pi_auth = {"Authorization": "Bearer demo-pi-alice"}
        proposal = client.post("/proposals", headers=pi_auth, json={
            "opportunity_id": "opp-horizon-2027", "title": "Finance routing", "abstract": "Missing reviewer",
            "requested_amount": 5000,
        }).json()
        for doc in client.get(f"/proposals/{proposal['id']}/documents", headers=pi_auth).json():
            response = client.post(f"/proposals/{proposal['id']}/documents/{doc['requirement_id']}",
                                   headers=pi_auth, files={"file": ("evidence.pdf", PDF, "application/pdf")})
            assert response.status_code == 201
        submitted = client.post(f"/proposals/{proposal['id']}/submit", headers=pi_auth,
                                json={"expected_version": 0})
        assert submitted.status_code == 200
        assigned = client.post(f"/proposals/{proposal['id']}/coordinator-assignment",
                               headers={"Authorization": "Bearer demo-coordinator"})
        assert assigned.status_code == 201
        failed = client.put(f"/proposals/{proposal['id']}/document-verification",
            headers={"Authorization": "Bearer demo-coordinator"},
            json={"status": "COMPLETE", "notes": "All docs present"})
        assert failed.status_code == 409
        assert failed.json()["error"]["code"] == "reviewer_not_configured"
        current = client.get(f"/proposals/{proposal['id']}", headers=pi_auth)
        assert current.status_code == 200 and current.json()["status"] == "SUBMITTED"


def test_baseline_security_headers_are_present_on_ui_and_api(client):
    for path in ("/", "/health"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert response.headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"


def test_non_finite_requested_amount_is_rejected(client, auth):
    response = client.post("/proposals", headers={**auth(), "Content-Type": "application/json"}, content=(
        b'{"opportunity_id":"opp-horizon-2027","title":"Invalid amount",'
        b'"abstract":"NaN test","requested_amount":NaN}'
    ))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert "input" not in str(response.json())


def test_opportunity_registration_search_and_document_version_history(client, auth):
    forbidden = client.post("/opportunities", headers=auth("demo-finance-reviewer"), json={
        "title": "Unauthorized call", "description": "Not permitted", "sponsor": "Test",
        "deadline": (date.today() + timedelta(days=30)).isoformat()
    })
    assert forbidden.status_code == 403
    opportunity = client.post("/opportunities", headers=auth(), json={
        "title": "Community Science Pilot", "description": "Local synthetic call",
        "sponsor": "Community Research Fund", "deadline": (date.today() + timedelta(days=30)).isoformat()
    })
    assert opportunity.status_code == 201, opportunity.text
    assert opportunity.json()["created_by"] == "user-alice"
    coordinator_call = client.post("/opportunities", headers=auth("demo-coordinator"), json={
        "title": "Coordinator Research Call", "description": "Local synthetic call",
        "sponsor": "Community Research Fund", "deadline": (date.today() + timedelta(days=30)).isoformat()
    })
    assert coordinator_call.status_code == 201
    proposal = client.post("/proposals", headers=auth(), json={
        "opportunity_id": opportunity.json()["id"], "title": "Community Water Study", "abstract": "Research"
    }).json()
    filtered = client.get("/proposals?q=Community&status=DRAFT", headers=auth())
    assert filtered.status_code == 200 and any(p["id"] == proposal["id"] for p in filtered.json())
    documents = client.get(f"/proposals/{proposal['id']}/documents", headers=auth()).json()
    requirement = documents[0]["requirement_id"]
    first = client.post(f"/proposals/{proposal['id']}/documents/{requirement}", headers=auth(),
                        files={"file": ("first.pdf", PDF, "application/pdf")})
    second = client.post(f"/proposals/{proposal['id']}/documents/{requirement}", headers=auth(),
                         files={"file": ("second.pdf", PDF + b" ", "application/pdf")})
    assert first.status_code == 201 and second.status_code == 201
    versions = client.get(f"/proposals/{proposal['id']}/document-versions?requirement_id={requirement}", headers=auth())
    assert versions.status_code == 200 and [v["version"] for v in versions.json()] == [1, 2]


def test_coordinator_can_scope_project_workspace_to_an_assigned_stakeholder(client, auth):
    project_id = _active_project(client, auth)
    roster = client.get("/project-stakeholders/available", headers=auth("demo-coordinator"))
    assert roster.status_code == 200 and roster.json()
    stakeholder_id = roster.json()[0]["user_id"]
    assigned = client.post(f"/projects/{project_id}/members", headers=auth("demo-coordinator"),
                           json={"user_id": stakeholder_id})
    assert assigned.status_code == 201, assigned.text
    visible_projects = client.get("/projects", headers=auth("demo-project-stakeholder"))
    assert visible_projects.status_code == 200 and any(p["project_id"] == project_id for p in visible_projects.json())
    milestone = client.post(f"/projects/{project_id}/milestones", headers=auth("demo-project-stakeholder"), json={
        "title": "Stakeholder milestone", "due_date": (date.today() + timedelta(days=8)).isoformat()
    })
    assert milestone.status_code == 201, milestone.text
    bob_denied = client.get(f"/projects/{project_id}/dashboard", headers=auth("demo-pi-bob"))
    assert bob_denied.status_code == 403
    removed = client.delete(f"/projects/{project_id}/members/{stakeholder_id}", headers=auth("demo-coordinator"))
    assert removed.status_code == 200
    revoked = client.get(f"/projects/{project_id}/dashboard", headers=auth("demo-project-stakeholder"))
    assert revoked.status_code == 403


def test_reviewer_changes_required_returns_proposal_for_revision_and_new_version_review(client, auth):
    proposal = client.post("/proposals", headers=auth(), json={
        "opportunity_id": "opp-horizon-2027", "title": "Reviewer revision loop", "abstract": "Initial abstract",
    }).json()
    docs = client.get(f"/proposals/{proposal['id']}/documents", headers=auth()).json()
    for doc in docs:
        assert client.post(
            f"/proposals/{proposal['id']}/documents/{doc['requirement_id']}",
            headers=auth(),
            files={"file": ("initial.pdf", PDF, "application/pdf")},
        ).status_code == 201
    assert client.post(f"/proposals/{proposal['id']}/submit", headers=auth(), json={"expected_version": 0}).status_code == 200
    assert client.post(f"/proposals/{proposal['id']}/coordinator-assignment", headers=auth("demo-coordinator")).status_code == 201
    assert client.put(
        f"/proposals/{proposal['id']}/document-verification",
        headers=auth("demo-coordinator"),
        json={"status": "COMPLETE", "notes": "Documents complete"},
    ).status_code == 200

    first_queue = client.get("/my-reviews", headers=auth("demo-finance-reviewer")).json()
    first_review = next(item for item in first_queue if item["proposal_id"] == proposal["id"])
    first_version_id = first_review["proposal_version_id"]

    returned = client.post(
        f"/proposal-reviews/{first_review['review_id']}/decision",
        headers=auth("demo-finance-reviewer"),
        json={"decision": "CHANGES_REQUIRED", "notes": "Fix budget table"},
    )
    assert returned.status_code == 200, returned.text

    updated = client.get(f"/proposals/{proposal['id']}", headers=auth()).json()
    assert updated["status"] == "DRAFT"
    assert updated["submitted_version_id"] is None
    verification = client.get(f"/proposals/{proposal['id']}/document-verification", headers=auth()).json()
    assert verification["status"] == "CHANGES_REQUIRED"
    assert verification["notes"] == "Fix budget table"

    budget_req = next(item for item in docs if item["name"] == "Budget")
    revised = client.post(
        f"/proposals/{proposal['id']}/documents/{budget_req['requirement_id']}",
        headers=auth(),
        files={"file": ("revised-budget.pdf", PDF + b" ", "application/pdf")},
    )
    assert revised.status_code == 201 and revised.json()["version"] == 2
    assert client.post(
        f"/proposals/{proposal['id']}/submit",
        headers=auth(),
        json={"expected_version": updated["version"]},
    ).status_code == 200
    assert client.put(
        f"/proposals/{proposal['id']}/document-verification",
        headers=auth("demo-coordinator"),
        json={"status": "COMPLETE", "notes": "Revised documents verified"},
    ).status_code == 200

    second_queue = client.get("/my-reviews", headers=auth("demo-finance-reviewer")).json()
    second_review = next(item for item in second_queue if item["proposal_id"] == proposal["id"])
    assert second_review["review_id"] != first_review["review_id"]
    assert second_review["proposal_version_id"] != first_version_id

    approved = client.post(
        f"/proposal-reviews/{second_review['review_id']}/decision",
        headers=auth("demo-finance-reviewer"),
        json={"decision": "APPROVED", "notes": "Revised budget approved"},
    )
    assert approved.status_code == 200, approved.text
    history = client.get("/my-reviews/history", headers=auth("demo-finance-reviewer")).json()
    statuses = {(item["proposal_version_id"], item["status"]) for item in history if item["proposal_id"] == proposal["id"]}
    assert (first_version_id, "CHANGES_REQUIRED") in statuses
    assert (second_review["proposal_version_id"], "APPROVED") in statuses
