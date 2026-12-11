"""Throwaway signed CAB grants for tests only (skcoord card bada5c86).

Not shipped and never a real approval: the key is generated in memory with a
constant passphrase and pinned only in a file under the system temp directory.
Mirrors skcapstone's ``tests/cab_grants.py``, using skcoord's own signing bytes
so the dashboard tests do not depend on skcapstone's envelope model.
"""

from __future__ import annotations

import functools
import json
import secrets
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

PASSPHRASE = "throwaway-test-key"


@functools.lru_cache(maxsize=None)
def key(name: str = "chef"):
    """An in-memory Ed25519 key for *name*, one per identity and process."""
    from capauth.crypto import get_backend
    from capauth.models import Algorithm

    return get_backend().generate_keypair(
        name, f"{name}@example.invalid", PASSPHRASE, algorithm=Algorithm.ED25519
    )


def pin(monkeypatch, directory: Path, identities=("chef",)) -> Path:
    """Pin the throwaway keys of *identities* and point skcoord at the pin file."""
    import skcoord.cab_authorization as skcoord_pin

    path = Path(directory).resolve() / "cab-approvers.json"
    if Path(tempfile.gettempdir()).resolve() not in path.parents:
        raise RuntimeError("test pin files live under the system temp directory")
    approvers = [
        {
            "identity": name,
            "fingerprint": key(name).fingerprint,
            "roles": ["owner", "approver"],
            "backend": "pgpy",
            "public_key": key(name).public_armor,
        }
        for name in identities
    ]
    path.write_text(json.dumps({"approvers": approvers}), encoding="utf-8")
    monkeypatch.setattr(skcoord_pin, "APPROVERS_FILE", path)
    return path


def envelope(change_id: str, decision: str = "approved", issuer: str = "chef") -> dict:
    """A signed grant for *change_id*, as ``itil cab authorize`` writes one."""
    from capauth.crypto import get_backend
    from skcoord.cab_authorization import SCHEMA_VERSION, content_id, signing_bytes

    bundle = key(issuer)
    now = datetime.now(timezone.utc)
    env = {
        "schema_version": SCHEMA_VERSION,
        "authorization_id": "pending",
        "issuer": issuer,
        "issuer_role": "owner",
        "issuer_fingerprint": bundle.fingerprint,
        "action": f"itil.cab.vote.{decision}",
        "target": "test-target",
        "change_id": change_id,
        "scope": "test-scope",
        "issued_at": now.isoformat(),
        "expires_at": (now + timedelta(minutes=10)).isoformat(),
        "nonce": secrets.token_urlsafe(24),
        "signature": "",
    }
    env["authorization_id"] = content_id(env)
    env["signature"] = get_backend().sign(signing_bytes(env), bundle.private_armor, PASSPHRASE)
    return env


def approve(mgr, change_id: str, issuer: str = "chef") -> None:
    """Record a qualifying signed human approval for *change_id*."""
    env = envelope(change_id, "approved", issuer)
    mgr.submit_cab_vote(
        change_id,
        agent=issuer,
        decision="approved",
        subject=issuer,
        subject_role=env["issuer_role"],
        subject_fingerprint=env["issuer_fingerprint"],
        authorization_id=env["authorization_id"],
        authorization=env,
    )
