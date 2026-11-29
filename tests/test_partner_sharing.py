import sqlite3
from datetime import date, timedelta

from src.main import DEMO_PARTNER_TOKEN_SUBJECTS


PDF_BYTES = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF"
PARTNER_AUTH = {"Authorization": "Bearer demo-partner-north"}


def create_uploaded_proposal(client, auth):
    created = client.post(
        "/proposals",
        headers=auth("demo-pi-alice"),
        json={
            "opportunity_id": "opp-horizon-2027",
            "title": "CR-03 synthetic collaboration proposal",
            "abstract": "Synthetic data for partner-sharing security tests.",
        },
    )
    assert created.status_code == 201, created.text
    proposal = created.json()
    requirements = client.get(
        f"/proposals/{proposal['id']}/documents", headers=auth("demo-pi-alice")
    ).json()
    documents = []
    for requirement in requirements:
        uploaded = client.post(
            f"/proposals/{proposal['id']}/documents/{requirement['requirement_id']}",
            headers=auth("demo-pi-alice"),
            files={"file": (f"deliverable-{len(documents) + 1}.pdf", PDF_BYTES, "application/pdf")},
        )
        assert uploaded.status_code == 201, uploaded.text
        documents.append(uploaded.json())
    return proposal, documents


def share_document(client, auth, document_id):
    response = client.post(
        f"/documents/{document_id}/shares",
        headers=auth("demo-pi-alice"),
        json={"partner_institution_id": "demo-institution-north"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def authorize_submission(client, auth, proposal_id, version_id):
    for token in ("demo-finance-reviewer", "demo-academic-reviewer", "demo-ethics-reviewer"):
        for review in client.get("/my-reviews", headers=auth(token)).json():
            response = client.post(f"/proposal-reviews/{review['review_id']}/decision", headers=auth(token),
                                   json={"decision": "APPROVED", "notes": "Synthetic departmental review"})
            assert response.status_code == 200, response.text
    response = client.post("/proposals/institutional-authorization", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal_id, "proposal_version_id": version_id, "notes": "Authorized for sponsor submission"
    })
    assert response.status_code == 201, response.text


def test_partner_can_list_and_download_deliverable_shared_with_their_institution(
    client, auth, database, monkeypatch
):
    _, documents = create_uploaded_proposal(client, auth)
    shared_document = documents[0]
    shared_document_id = shared_document["id"]
    share_document(client, auth, shared_document_id)

    listed = client.get("/partner/documents", headers=PARTNER_AUTH)
    assert listed.status_code == 200, listed.text
    assert [item["document_id"] for item in listed.json()] == [shared_document_id]
    assert "proposal_id" not in listed.json()[0]
    assert "internal_notes" not in listed.json()[0]

    downloaded = client.get(
        f"/partner/documents/{shared_document_id}/download",
        headers=PARTNER_AUTH,
    )
    assert downloaded.status_code == 200
    assert downloaded.content == PDF_BYTES
    assert downloaded.headers["content-disposition"].startswith("attachment;")
    with database.read() as connection:
        outcomes = {
            row["event_type"]: row["outcome"]
            for row in connection.execute(
                "SELECT event_type, outcome FROM partner_access_events "
                "WHERE partner_account_id = ? AND document_id = ?",
                ("partner-north-demo", shared_document_id),
            )
        }
    assert outcomes == {"document.listed": "SUCCESS", "document.downloaded": "SUCCESS"}

    with database.transaction() as connection:
        connection.execute("""INSERT INTO partner_accounts
            (id, institution_id, identity_subject, display_name, active, created_at)
            VALUES ('partner-north-colleague', 'demo-institution-north',
                    'hu-demo-partner-north-colleague', 'North Partner Colleague', 1, datetime('now'))""")
        connection.execute("INSERT INTO institutions(id, name, active) VALUES ('demo-institution-south', 'South Research Partner', 1)")
        connection.execute("""INSERT INTO partner_accounts
            (id, institution_id, identity_subject, display_name, active, created_at)
            VALUES ('partner-south-demo', 'demo-institution-south',
                    'hu-demo-partner-south', 'South Partner Demo', 1, datetime('now'))""")
    monkeypatch.setitem(DEMO_PARTNER_TOKEN_SUBJECTS, "demo-partner-north-colleague", "hu-demo-partner-north-colleague")
    monkeypatch.setitem(DEMO_PARTNER_TOKEN_SUBJECTS, "demo-partner-south", "hu-demo-partner-south")

    colleague_list = client.get(
        "/partner/documents", headers={"Authorization": "Bearer demo-partner-north-colleague"}
    )
    assert colleague_list.status_code == 200
    assert [item["document_id"] for item in colleague_list.json()] == [shared_document_id]
    other_institution_list = client.get(
        "/partner/documents", headers={"Authorization": "Bearer demo-partner-south"}
    )
    assert other_institution_list.status_code == 200
    assert other_institution_list.json() == []
    wrong_institution_download = client.get(
        f"/partner/documents/{shared_document_id}/download",
        headers={"Authorization": "Bearer demo-partner-south"},
    )
    assert wrong_institution_download.status_code == 404


def test_partner_cannot_view_internal_note_or_download_unshared_deliverable(client, auth, database):
    proposal, documents = create_uploaded_proposal(client, auth)
    submitted = client.post(
        f"/proposals/{proposal['id']}/submit",
        headers=auth("demo-pi-alice"),
        json={"expected_version": 0},
    )
    assert submitted.status_code == 200, submitted.text
    assigned = client.post(
        f"/proposals/{proposal['id']}/coordinator-assignment",
        headers=auth("demo-coordinator"),
    )
    assert assigned.status_code == 201, assigned.text
    verification = client.put(
        f"/proposals/{proposal['id']}/document-verification",
        headers=auth("demo-coordinator"),
        json={
            "status": "PENDING",
            "notes": "INTERNAL HORIZON REVIEW NOTE",
            "due_date": (date.today() + timedelta(days=5)).isoformat(),
        },
    )
    assert verification.status_code == 200, verification.text

    shared_document, unshared_document = documents[:2]
    shared_document_id = shared_document["id"]
    unshared_document_id = unshared_document["id"]
    unauthorized_share = client.post(
        f"/documents/{unshared_document_id}/shares",
        headers=auth("demo-pi-bob"),
        json={"partner_institution_id": "demo-institution-north"},
    )
    assert unauthorized_share.status_code == 403
    share_document(client, auth, shared_document_id)

    note_response = client.get(
        f"/proposals/{proposal['id']}/document-verification", headers=PARTNER_AUTH
    )
    assert note_response.status_code == 401
    assert "INTERNAL HORIZON REVIEW NOTE" not in note_response.text
    assert client.get(f"/proposals/{proposal['id']}", headers=PARTNER_AUTH).status_code == 401

    listed = client.get("/partner/documents", headers=PARTNER_AUTH)
    assert listed.status_code == 200
    assert [item["document_id"] for item in listed.json()] == [shared_document_id]
    denied = client.get(
        f"/partner/documents/{unshared_document_id}/download",
        headers=PARTNER_AUTH,
    )
    assert denied.status_code == 404
    assert denied.json()["error"]["code"] == "document_not_shared"
    with database.read() as connection:
        event = connection.execute(
            "SELECT outcome, event_type FROM partner_access_events "
            "WHERE partner_account_id = ? AND document_id = ? ORDER BY occurred_at DESC LIMIT 1",
            ("partner-north-demo", unshared_document_id),
        ).fetchone()
    assert tuple(event) == ("DENIED", "document.denied")


def test_revoked_share_is_removed_from_partner_list_and_download(client, auth):
    _, documents = create_uploaded_proposal(client, auth)
    document_id = documents[0]["id"]
    grant = share_document(client, auth, document_id)

    revoked = client.delete(f"/shares/{grant['grant_id']}", headers=auth("demo-pi-alice"))
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["revoked"] is True
    with client.app.state.database.read() as connection:
        stored_grant = connection.execute(
            "SELECT revoked_by, revoked_at FROM document_share_grants WHERE id = ?",
            (grant["grant_id"],),
        ).fetchone()
    assert stored_grant["revoked_by"] == "user-alice"
    assert stored_grant["revoked_at"]
    assert client.get("/partner/documents", headers=PARTNER_AUTH).json() == []
    denied = client.get(
        f"/partner/documents/{document_id}/download", headers=PARTNER_AUTH
    )
    assert denied.status_code == 404


def test_e3_submission_and_history_survive_additive_partner_schema_reinitialization(
    client, auth, database
):
    with database.read() as connection:
        original_proposals = connection.execute("SELECT COUNT(*) FROM proposals").fetchone()[0]
        original_events = connection.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0]
        original_memberships = connection.execute(
            "SELECT COUNT(*) FROM proposal_memberships"
        ).fetchone()[0]

    with database.transaction() as connection:
        connection.execute("DROP TABLE partner_access_events")
        connection.execute("DROP TABLE document_share_grants")
        connection.execute("DROP TABLE partner_accounts")
        connection.execute("DROP TABLE institutions")
    database.initialize()

    with database.read() as connection:
        assert connection.execute("SELECT COUNT(*) FROM proposals").fetchone()[0] == original_proposals
        assert connection.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0] == original_events
        assert connection.execute("SELECT COUNT(*) FROM proposal_memberships").fetchone()[0] == original_memberships
        assert connection.execute("SELECT COUNT(*) FROM partner_accounts").fetchone()[0] == 1

    proposal, documents = create_uploaded_proposal(client, auth)
    submission = client.post(
        f"/proposals/{proposal['id']}/submit",
        headers=auth("demo-pi-alice"),
        json={"expected_version": 0},
    )
    assert submission.status_code == 200, submission.text
    assert submission.json()["status"] == "SUBMITTED"
    assert len(documents) >= 3


def test_legacy_account_grants_migrate_without_widening_to_the_whole_institution(
    client, auth, database, monkeypatch
):
    _, documents = create_uploaded_proposal(client, auth)
    document_id = documents[0]["id"]
    grant = share_document(client, auth, document_id)

    # Recreate the earlier CR-03 grant schema to verify the additive migration path.
    connection = sqlite3.connect(database.path)
    try:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute("DROP TABLE partner_access_events")
        connection.execute("ALTER TABLE document_share_grants RENAME TO document_share_grants_new")
        connection.execute("""CREATE TABLE document_share_grants (
            id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL REFERENCES proposal_documents(id),
            proposal_id TEXT NOT NULL REFERENCES proposals(id),
            partner_account_id TEXT NOT NULL REFERENCES partner_accounts(id),
            granted_by TEXT NOT NULL REFERENCES users(id),
            granted_at TEXT NOT NULL,
            revoked_by TEXT REFERENCES users(id),
            revoked_at TEXT,
            CHECK ((revoked_at IS NULL AND revoked_by IS NULL) OR
                   (revoked_at IS NOT NULL AND revoked_by IS NOT NULL)))""")
        connection.execute("""INSERT INTO document_share_grants
            (id, document_id, proposal_id, partner_account_id, granted_by, granted_at, revoked_by, revoked_at)
            SELECT id, document_id, proposal_id, partner_account_id, granted_by, granted_at, revoked_by, revoked_at
            FROM document_share_grants_new""")
        connection.execute("DROP TABLE document_share_grants_new")
        connection.execute("""CREATE TABLE partner_access_events (
            id TEXT PRIMARY KEY,
            partner_account_id TEXT NOT NULL REFERENCES partner_accounts(id),
            document_id TEXT REFERENCES proposal_documents(id),
            grant_id TEXT REFERENCES document_share_grants(id),
            event_type TEXT NOT NULL CHECK (event_type IN ('document.listed', 'document.downloaded', 'document.denied')),
            outcome TEXT NOT NULL CHECK (outcome IN ('SUCCESS', 'DENIED')),
            occurred_at TEXT NOT NULL)""")
        connection.commit()
    finally:
        connection.close()

    database.initialize()
    with database.read() as connection:
        migrated = connection.execute(
            "SELECT institution_id, share_scope FROM document_share_grants WHERE id = ?",
            (grant["grant_id"],),
        ).fetchone()
    assert tuple(migrated) == ("demo-institution-north", "ACCOUNT")

    with database.transaction() as connection:
        connection.execute("""INSERT INTO partner_accounts
            (id, institution_id, identity_subject, display_name, active, created_at)
            VALUES ('partner-north-colleague', 'demo-institution-north',
                    'hu-demo-partner-north-colleague', 'North Partner Colleague', 1, datetime('now'))""")
    monkeypatch.setitem(DEMO_PARTNER_TOKEN_SUBJECTS, "demo-partner-north-colleague", "hu-demo-partner-north-colleague")

    original_account_download = client.get(
        f"/partner/documents/{document_id}/download", headers=PARTNER_AUTH
    )
    assert original_account_download.status_code == 200
    colleague_listing = client.get(
        "/partner/documents", headers={"Authorization": "Bearer demo-partner-north-colleague"}
    )
    assert colleague_listing.status_code == 200
    assert colleague_listing.json() == []


def test_verified_award_becomes_project_deliverable_shared_only_with_partner(client, auth, database):
    proposal, documents = create_uploaded_proposal(client, auth)
    submitted = client.post(f"/proposals/{proposal['id']}/submit", headers=auth(), json={"expected_version": 0})
    assert submitted.status_code == 200, submitted.text
    assigned = client.post(f"/proposals/{proposal['id']}/coordinator-assignment", headers=auth("demo-coordinator"))
    assert assigned.status_code == 201, assigned.text
    verified = client.put(f"/proposals/{proposal['id']}/document-verification",
                          headers=auth("demo-coordinator"), json={"status": "COMPLETE", "notes": "Synthetic review complete"})
    assert verified.status_code == 200, verified.text

    no_award = client.post("/projects/activate", headers=auth("demo-coordinator"), json={"proposal_id": proposal["id"]})
    assert no_award.status_code == 409
    verified_proposal = client.get(f"/proposals/{proposal['id']}", headers=auth("demo-coordinator")).json()
    authorize_submission(client, auth, proposal["id"], verified_proposal["submitted_version_id"])
    sponsor_submission = client.post("/proposals/sponsor-submission", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": verified_proposal["submitted_version_id"],
        "external_reference": "SYN-CR03-001", "notes": "Synthetic sponsor submission",
    })
    assert sponsor_submission.status_code == 201, sponsor_submission.text
    wrong_version = client.post("/proposals/sponsor-decision", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": "not-the-submitted-version",
        "outcome": "AWARDED", "notes": "Must be rejected",
    })
    assert wrong_version.status_code == 409
    decision = client.post("/proposals/sponsor-decision", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": verified_proposal["submitted_version_id"],
        "outcome": "AWARDED", "notes": "Synthetic sponsor award for integration testing",
    })
    assert decision.status_code == 201, decision.text
    later_decision = client.post("/proposals/sponsor-decision", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": verified_proposal["submitted_version_id"],
        "outcome": "DECLINED", "notes": "A later decision supersedes the earlier award",
    })
    assert later_decision.status_code == 201, later_decision.text
    superseded_award = client.post("/projects/activate", headers=auth("demo-coordinator"), json={"proposal_id": proposal["id"]})
    assert superseded_award.status_code == 409
    current_award = client.post("/proposals/sponsor-decision", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": verified_proposal["submitted_version_id"],
        "outcome": "AWARDED", "notes": "Final synthetic award",
    })
    assert current_award.status_code == 201, current_award.text

    activated = client.post("/projects/activate", headers=auth("demo-coordinator"), json={"proposal_id": proposal["id"]})
    assert activated.status_code == 201, activated.text
    project = activated.json()
    assert project["status"] == "ACTIVE"
    with database.read() as connection:
        stored_project = connection.execute("SELECT accepted_version_id FROM funded_projects WHERE id=?",
                                            (project["project_id"],)).fetchone()
        activation_event = connection.execute("SELECT event_type FROM audit_events WHERE entity_id=?",
                                              (project["project_id"],)).fetchone()
    assert stored_project["accepted_version_id"] == verified_proposal["submitted_version_id"]
    assert activation_event["event_type"] == "project.activated"
    listed_projects = client.get("/projects", headers=auth())
    assert any(row["project_id"] == project["project_id"] for row in listed_projects.json())

    deliverable = client.post(f"/projects/{project['project_id']}/deliverables", headers=auth(), json={
        "document_id": documents[0]["id"], "title": "Quarterly research report",
        "due_date": (date.today() + timedelta(days=30)).isoformat(),
    })
    assert deliverable.status_code == 201, deliverable.text
    grant = share_document(client, auth, documents[0]["id"])
    partner_list = client.get("/partner/documents", headers=PARTNER_AUTH)
    assert partner_list.status_code == 200
    item = next(row for row in partner_list.json() if row["document_id"] == documents[0]["id"])
    assert item["deliverable_id"] == deliverable.json()["deliverable_id"]
    assert item["deliverable_title"] == "Quarterly research report"
    assert item["project_id"] == project["project_id"]
    assert "proposal_id" not in item
    assert client.get(f"/partner/documents/{documents[0]['id']}/download", headers=PARTNER_AUTH).status_code == 200
    assert client.delete(f"/shares/{grant['grant_id']}", headers=auth()).status_code == 200
    assert client.get("/partner/documents", headers=PARTNER_AUTH).json() == []


def test_project_deliverable_has_independent_versions_and_explicit_partner_grant(client, auth, database):
    proposal, documents = create_uploaded_proposal(client, auth)
    submitted = client.post(f"/proposals/{proposal['id']}/submit", headers=auth(), json={"expected_version": 0})
    assert submitted.status_code == 200, submitted.text
    assigned = client.post(f"/proposals/{proposal['id']}/coordinator-assignment", headers=auth("demo-coordinator"))
    assert assigned.status_code == 201, assigned.text
    verified = client.put(f"/proposals/{proposal['id']}/document-verification",
                          headers=auth("demo-coordinator"), json={"status": "COMPLETE", "notes": "Synthetic review complete"})
    assert verified.status_code == 200, verified.text
    version_id = client.get(f"/proposals/{proposal['id']}", headers=auth("demo-coordinator")).json()["submitted_version_id"]
    authorize_submission(client, auth, proposal["id"], version_id)
    sponsor_submission = client.post("/proposals/sponsor-submission", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": version_id,
        "external_reference": "SYN-CR03-002", "notes": "Synthetic sponsor submission",
    })
    assert sponsor_submission.status_code == 201, sponsor_submission.text
    award = client.post("/proposals/sponsor-decision", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": version_id,
        "outcome": "AWARDED", "notes": "Synthetic award",
    })
    assert award.status_code == 201, award.text
    project = client.post("/projects/activate", headers=auth("demo-coordinator"), json={"proposal_id": proposal["id"]})
    assert project.status_code == 201, project.text
    project_id = project.json()["project_id"]

    decision = client.post("/proposals/sponsor-decision", headers=auth("demo-coordinator"), json={
        "proposal_id": proposal["id"], "proposal_version_id": version_id, "outcome": "AWARDED", "notes": "Synthetic award"})
    assert decision.status_code == 409

    first = client.post(f"/projects/{project_id}/deliverable-files", headers=auth(),
        data={"title": "Annual findings report", "due_date": (date.today() + timedelta(days=60)).isoformat()},
        files={"file": ("report-v1.pdf", PDF_BYTES, "application/pdf")})
    assert first.status_code == 201, first.text
    deliverable_id = first.json()["deliverable_id"]
    second = client.post(f"/project-deliverables/{deliverable_id}/versions", headers=auth(),
        files={"file": ("report-v2.pdf", PDF_BYTES + b"%rev2", "application/pdf")})
    assert second.status_code == 201, second.text
    assert second.json()["version"] == 2
    assert len(client.get(f"/projects/{project_id}/deliverables", headers=auth()).json()) == 2
    own_download = client.get(f"/project-deliverable-versions/{first.json()['version_id']}/download", headers=auth())
    assert own_download.status_code == 200 and own_download.content == PDF_BYTES
    other_pi_download = client.get(f"/project-deliverable-versions/{first.json()['version_id']}/download",
                                   headers=auth("demo-pi-bob"))
    assert other_pi_download.status_code == 403

    share = client.post(f"/project-deliverable-versions/{first.json()['version_id']}/shares",
        headers=auth(), json={"partner_institution_id": "demo-institution-north"})
    assert share.status_code == 201, share.text
    partner_list = client.get("/partner/deliverables", headers=PARTNER_AUTH)
    assert partner_list.status_code == 200
    assert len(partner_list.json()) == 1
    item = partner_list.json()[0]
    assert item["deliverable_id"] == deliverable_id
    assert item["version"] == 1
    assert "proposal_id" not in item and "internal_notes" not in item
    download = client.get(f"/partner/deliverables/{item['version_id']}/download", headers=PARTNER_AUTH)
    assert download.status_code == 200
    assert download.content == PDF_BYTES
    denied = client.get(f"/partner/deliverables/{second.json()['version_id']}/download", headers=PARTNER_AUTH)
    assert denied.status_code == 404
    assert client.delete(f"/project-deliverable-shares/{share.json()['grant_id']}", headers=auth()).status_code == 200
    assert client.get("/partner/deliverables", headers=PARTNER_AUTH).json() == []
    with database.read() as connection:
        events = [row[0] for row in connection.execute("SELECT event_type FROM project_deliverable_access_events")]
    assert "deliverable.downloaded" in events
    assert "deliverable.denied" in events
