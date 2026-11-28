"""Resolve external partner principals from server-side bearer token mappings."""
from dataclasses import dataclass
import sqlite3
from .domain import DomainError

@dataclass(frozen=True)
class PartnerPrincipal:
    id: str
    institution_id: str
    display_name: str
    role: str = "PARTNER"

def authenticate_partner(connection: sqlite3.Connection, token: str | None,
                         token_subjects: dict[str, str]) -> PartnerPrincipal:
    if not token or token not in token_subjects:
        raise DomainError("unauthenticated", "A valid partner bearer token is required", 401)
    row = connection.execute("""SELECT p.id, p.institution_id, p.display_name
        FROM partner_accounts p JOIN institutions i ON i.id = p.institution_id
        WHERE p.identity_subject = ? AND p.active = 1 AND i.active = 1""",
        (token_subjects[token],)).fetchone()
    if row is None:
        raise DomainError("unauthenticated", "The partner account is not active", 401)
    return PartnerPrincipal(row["id"], row["institution_id"], row["display_name"])
