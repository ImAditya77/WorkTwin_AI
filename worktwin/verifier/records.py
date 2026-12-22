"""Read-only reconciliation. Never navigate or issue a write when a receipt is lost."""

from datetime import UTC, datetime
from uuid import UUID

import httpx

from worktwin.schemas.invoice import LABELS


def reconcile(origin, record_id, expected, timeout=10):
    evidence = {
        "checked_at": datetime.now(UTC).isoformat(),
        "record_id": record_id,
        "method": "GET",
        "status": "unconfirmed",
        "differences": [],
    }
    if not record_id or str(UUID(record_id)) != record_id:
        return evidence
    try:
        result = httpx.get(
            f"{origin}/records/{record_id}",
            timeout=timeout,
            trust_env=False,
            follow_redirects=False,
        )
        evidence["http_status"] = result.status_code
        if result.status_code != 200:
            return evidence
        actual = result.json()
    except (httpx.HTTPError, ValueError):
        return evidence
    if not isinstance(actual, dict) or any(
        not isinstance(v, str) or len(v) > 200 for v in actual.values()
    ):
        return evidence
    # The ledger enforces UNIQUE(normalized vendor, invoice number). A matching
    # record under the dispatched ID with both keys proves exactly one match.
    evidence["actual"] = {k: actual[k] for k in LABELS if k in actual}
    evidence["differences"] = [k for k in LABELS if actual.get(k) != expected[k]]
    evidence["unexpected_fields"] = len(set(actual) - set(LABELS))
    evidence["status"] = "matched" if actual == expected else "mismatch"
    return evidence
