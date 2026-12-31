"""Who may use the web service. A token opens one namespace as one agent; only its hash is stored."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from .engine import Smriti
from .store import stamp


class Role(StrEnum):
    READER = "reader"  # search and read
    WRITER = "writer"  # also store, change, verify and forget
    OWNER = "owner"  # also see the audit log and erase the namespace


@dataclass(frozen=True)
class Access:
    namespace: str
    agent: str
    role: Role

    def allows(self, needed: Role) -> bool:
        order = list(Role)
        return order.index(self.role) >= order.index(needed)


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()  # a random 256-bit token needs no slow password hash


def create(smriti: Smriti, namespace: str, agent: str, role: Role | str) -> str:
    """Make the token for this agent. One that it had before stops working. The token is shown only now."""
    smriti.space(namespace, agent)  # checks the names
    token = "smriti_" + secrets.token_urlsafe(32)
    with smriti.store.writing():
        smriti.store.db.execute(
            "INSERT INTO tokens VALUES(?,?,?,?,?) ON CONFLICT(namespace, agent) DO UPDATE"
            " SET sha256=excluded.sha256, role=excluded.role, created_at=excluded.created_at",
            (_digest(token), namespace, agent, Role(role), stamp(datetime.now(UTC))),
        )
    return token


def check(smriti: Smriti, token: str) -> Access | None:
    found = smriti.store.rows("SELECT * FROM tokens WHERE sha256=?", (_digest(token),))
    return Access(found[0]["namespace"], found[0]["agent"], Role(found[0]["role"])) if found else None


def revoke(smriti: Smriti, namespace: str, agent: str) -> bool:
    with smriti.store.writing():
        return smriti.store.db.execute("DELETE FROM tokens WHERE namespace=? AND agent=?", (namespace, agent)).rowcount > 0


def listing(smriti: Smriti) -> list[Access]:
    return [
        Access(r["namespace"], r["agent"], Role(r["role"])) for r in smriti.store.rows("SELECT * FROM tokens ORDER BY namespace, agent")
    ]
