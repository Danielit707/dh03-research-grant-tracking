"""Create persistent, clearly synthetic lifecycle examples for the local demo."""
from datetime import date, timedelta
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from src.main import create_app


DEMO_PREFIX = "DEMO · Ciclo"
PDF = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF"
TOKENS = {
    "pi": "demo-pi-alice",
    "coordinator": "demo-coordinator",
    "finance": "demo-finance-reviewer",
    "academic": "demo-academic-reviewer",
    "ethics": "demo-ethics-reviewer",
}


def check(response, statuses=(200, 201)):
    if response.status_code not in statuses:
        raise RuntimeError(f"{response.request.method} {response.request.url} failed "
                           f"({response.status_code}): {response.text}")
    return response.json()


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def create_proposal(client, opportunity_id, title):
    proposal = check(client.post("/proposals", headers=headers(TOKENS["pi"]), json={
        "opportunity_id": opportunity_id, "title": title,
        "abstract": "Registro sintético para demostrar el flujo de coordinación institucional.",
        "requested_amount": 48000,
    }))
    documents = check(client.get(f"/proposals/{proposal['id']}/documents", headers=headers(TOKENS["pi"])))
    for item in documents:
        if item.get("required"):
            check(client.post(f"/proposals/{proposal['id']}/documents/{item['requirement_id']}",
                headers=headers(TOKENS["pi"]),
                files={"file": ("DEMO-support.pdf", PDF, "application/pdf")}))
    check(client.post(f"/proposals/{proposal['id']}/submit", headers=headers(TOKENS["pi"]),
        json={"expected_version": proposal["version"]}))
    check(client.post(f"/proposals/{proposal['id']}/coordinator-assignment",
        headers=headers(TOKENS["coordinator"])))
    return proposal


def main():
    with TestClient(create_app()) as client:
        with client.app.state.database.read() as connection:
            existing = {row["title"]: dict(row) for row in connection.execute(
                "SELECT id,title FROM proposals WHERE title LIKE ?", (f"{DEMO_PREFIX}%",)).fetchall()}

        funded_title = f"{DEMO_PREFIX} financiado · Resiliencia hídrica"
        funded = existing.get(funded_title)
        if funded is None:
            funded = create_proposal(client, "opp-water-resilience", funded_title)
            check(client.put(f"/proposals/{funded['id']}/document-verification",
                headers=headers(TOKENS["coordinator"]), json={
                    "status": "COMPLETE", "notes": "Demo: documentos completos y verificados.",
                }))
            version_id = check(client.get(f"/proposals/{funded['id']}",
                headers=headers(TOKENS["coordinator"])))['submitted_version_id']
            finance_reviews = check(client.get("/my-reviews", headers=headers(TOKENS["finance"])))
            academic_reviews = check(client.get("/my-reviews", headers=headers(TOKENS["academic"])))
            for role, reviews in (("finance", finance_reviews), ("academic", academic_reviews)):
                for review in reviews:
                    if review["proposal_id"] == funded["id"]:
                        check(client.post(f"/proposal-reviews/{review['review_id']}/decision",
                            headers=headers(TOKENS[role]), json={
                                "decision": "APPROVED", "notes": "Aprobación sintética para demostración.",
                            }))
            check(client.post("/proposals/institutional-authorization",
                headers=headers(TOKENS["coordinator"]), json={
                    "proposal_id": funded["id"], "proposal_version_id": version_id,
                    "notes": "Autorización sintética para la demostración académica.",
                }))
            check(client.post("/proposals/sponsor-submission", headers=headers(TOKENS["coordinator"]), json={
                "proposal_id": funded["id"], "proposal_version_id": version_id,
                "external_reference": "DEMO-HU-2026-01", "notes": "Envío sintético al sponsor.",
            }))
            check(client.post("/proposals/sponsor-decision", headers=headers(TOKENS["coordinator"]), json={
                "proposal_id": funded["id"], "proposal_version_id": version_id,
                "outcome": "AWARDED", "notes": "Adjudicación sintética para probar el proyecto financiado.",
            }))
            project = check(client.post("/projects/activate", headers=headers(TOKENS["coordinator"]),
                json={"proposal_id": funded["id"]}))
            check(client.post(f"/projects/{project['project_id']}/members",
                headers=headers(TOKENS["coordinator"]), json={"user_id": "user-project-stakeholder"}))
            deadline = (date.today() + timedelta(days=6)).isoformat()
            check(client.post(f"/projects/{project['project_id']}/milestones",
                headers=headers(TOKENS["pi"]), json={
                    "title": "DEMO · Entregar primer informe técnico", "description": "Hito visible para PI y equipo.",
                    "due_date": deadline, "required": True,
                }))
            check(client.post(f"/projects/{project['project_id']}/important-dates",
                headers=headers(TOKENS["pi"]), json={
                    "title": "DEMO · Fecha de reporte al sponsor", "category": "SPONSOR", "due_date": deadline,
                }))

        pending_title = f"{DEMO_PREFIX} pendiente de revisión · Salud pública"
        if pending_title not in existing:
            pending = create_proposal(client, "opp-public-health", pending_title)
            deadline = (date.today() + timedelta(days=4)).isoformat()
            check(client.put(f"/proposals/{pending['id']}/document-verification",
                headers=headers(TOKENS["coordinator"]), json={
                    "status": "PENDING", "due_date": deadline,
                    "notes": "DEMO: coordinación debe completar la revisión documental.",
                }))
        print("Escenarios DEMO listos: propuesta enviada para revisión de coordinación y proyecto financiado con fechas visibles.")


if __name__ == "__main__":
    main()
